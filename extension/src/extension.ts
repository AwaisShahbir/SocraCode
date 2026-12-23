import * as os from 'node:os';
import * as path from 'node:path';
import * as vscode from 'vscode';
import { ApiClientError, SocraCodeApiClient, type TokenStore } from './apiClient';
import { AssignmentLinks } from './assignmentLinks';
import { extractJavaClassName, runCodeLocally } from './localRunner';
import { EXTENSION_PRIVACY_SUMMARY, mapVsCodeLanguageId } from './privacy';
import { judgeRun, readsInput } from './runCheck';
import { SocraCodeSidebarProvider } from './sidebarProvider';
import type { Assignment, ExtensionConfigSnapshot, LocalRunResult, RunInput, SupportedLanguage, UnlockedHint, WebviewState } from './types';

const TOKEN_SECRET_KEY = 'socracode.authToken';
const EXTENSIONS: Record<SupportedLanguage, string> = { python: 'py', java: 'java', cpp: 'cpp' };
const NO_INPUT: RunInput = { stdin: '', expected: '' };

function readConfig(): ExtensionConfigSnapshot {
  const cfg = vscode.workspace.getConfiguration('socracode');
  return {
    backendUrl: cfg.get<string>('backendUrl', 'http://127.0.0.1:8000'),
    timeoutSeconds: cfg.get<number>('timeoutSeconds', 5),
    pythonPath: cfg.get<string>('pythonPath', 'python'),
    javacPath: cfg.get<string>('javacPath', 'javac'),
    javaPath: cfg.get<string>('javaPath', 'java'),
    gppPath: cfg.get<string>('gppPath', 'g++'),
  };
}

function collectEditorDiagnosticsText(document: vscode.TextDocument): string {
  const diags = vscode.languages
    .getDiagnostics(document.uri)
    .filter((d) => d.severity === vscode.DiagnosticSeverity.Error);
  if (diags.length === 0) {
    return '';
  }
  return diags
    .map((d) => `Line ${d.range.start.line + 1}: ${d.message}`)
    .join('\n');
}

/** What other code, such as the end-to-end test, can read from the extension. */
export interface SocraCodeExtensionApi {
  getState: () => WebviewState;
  setRunInput: (input: RunInput) => void;
}

export function activate(context: vscode.ExtensionContext): SocraCodeExtensionApi {
  const tokenStore: TokenStore = {
    getToken: async () => await context.secrets.get(TOKEN_SECRET_KEY),
    setToken: async (token: string | undefined) => {
      if (token) {
        await context.secrets.store(TOKEN_SECRET_KEY, token);
      } else {
        await context.secrets.delete(TOKEN_SECRET_KEY);
      }
    },
  };

  const apiClient = new SocraCodeApiClient({
    getBaseUrl: () => readConfig().backendUrl,
    tokenStore,
  });

  const links = new AssignmentLinks(context.globalState);
  const runInputs = new Map<string, RunInput>();
  const hintLine = vscode.window.createTextEditorDecorationType({
    isWholeLine: true,
    backgroundColor: new vscode.ThemeColor('editor.wordHighlightBackground'),
    overviewRulerColor: new vscode.ThemeColor('editorWarning.foreground'),
  });

  // Which program the current attempt was analysed for, so an edited file is analysed again.
  let analysed: { attemptId: string; file: string; code: string } | undefined;
  let lastSupportedEditor: vscode.TextEditor | undefined = vscode.window.activeTextEditor;
  const pickTargetEditor = (): { editor: vscode.TextEditor; language: SupportedLanguage } | null => {
    const candidates = [vscode.window.activeTextEditor, lastSupportedEditor];
    for (const candidate of candidates) {
      if (!candidate || candidate.document.isClosed) {
        continue;
      }
      const mapped = mapVsCodeLanguageId(candidate.document.languageId);
      if (mapped) {
        return { editor: candidate, language: mapped };
      }
    }
    return null;
  };

  const buildBaseState = (overrides: Partial<WebviewState>): WebviewState => {
    const prev = sidebar?.getState();
    const target = pickTargetEditor();
    const cfg = readConfig();
    const fileKey = target?.editor.document.uri.toString() ?? '';
    return {
      status: prev?.status ?? 'idle',
      statusMessage:
        prev?.statusMessage ??
        'Open a Python, Java, or C++ file and run "SocraCode: Help me" to start.',
      errorMessage: undefined,
      activeLanguage: target?.language,
      activeFileName: target ? path.basename(target.editor.document.fileName) : undefined,
      backendUrl: cfg.backendUrl,
      privacySummary: EXTENSION_PRIVACY_SUMMARY,
      user: prev?.user ?? null,
      lastRun: prev?.lastRun ?? null,
      attempt: prev?.attempt ?? null,
      hints: prev?.hints ?? [],
      feedbackSent: prev?.feedbackSent ?? {},
      showLevel5Confirm: false,
      showReflectionBox: false,
      assignment: links.get(fileKey),
      fileKey,
      runInput: runInputs.get(fileKey) ?? NO_INPUT,
      askForInput: false,
      ...overrides,
    };
  };

  const revealSidebarView = async (): Promise<void> => {
    await vscode.commands.executeCommand('socracode.hintView.focus');
    sidebar?.reveal();
  };

  /** Hints need an account. Offers sign in and returns true once the student is signed in. */
  const ensureSignedIn = async (): Promise<boolean> => {
    if (await apiClient.isSignedIn()) {
      return true;
    }
    await revealSidebarView();
    sidebar?.setState(
      buildBaseState({
        user: null,
        status: 'idle',
        attempt: null,
        hints: [],
        statusMessage: 'Sign in to get hints.',
      })
    );
    const choice = await vscode.window.showInformationMessage('Sign in to SocraCode to get hints.', 'Sign in');
    if (choice === 'Sign in') {
      await handleSignIn();
    }
    return apiClient.isSignedIn();
  };

  /** The saved session ended: forget the student and explain what to do. */
  const describeApiError = (err: unknown, fallback: string): string => {
    if (!(err instanceof ApiClientError)) {
      return fallback;
    }
    if (err.statusCode === 401) {
      sidebar?.setState(buildBaseState({ user: null }));
      return 'Your session has ended. Sign in again to get hints.';
    }
    return err.message;
  };

  /** Point out a line of the analysed file, without moving the student's cursor. */
  const markLine = (line: number | null): void => {
    for (const editor of vscode.window.visibleTextEditors) {
      const isFile = line !== null && editor.document.uri.toString() === analysed?.file && line <= editor.document.lineCount;
      editor.setDecorations(hintLine, isFile ? [editor.document.lineAt(line - 1).range] : []);
    }
  };

  const lineOf = (hint: UnlockedHint): number | null => {
    const found = hint.level === 3 ? hint.text.match(/line\s+(\d+)/i)?.[1] : undefined;
    return found ? Number(found) : null;
  };

  const askForAnswers = (statusMessage: string, lastRun?: LocalRunResult): void => {
    sidebar?.setState(buildBaseState({ status: 'idle', statusMessage, lastRun: lastRun ?? null, askForInput: true }));
  };

  const handleHelpMe = async (): Promise<void> => {
    const target = pickTargetEditor();
    if (!target) {
      await revealSidebarView();
      sidebar?.setState(
        buildBaseState({
          status: 'error',
          errorMessage: 'Open a Python (.py), Java (.java), or C++ (.cpp) file before asking for a hint.',
        })
      );
      return;
    }

    if (!(await ensureSignedIn())) {
      return;
    }

    const { editor, language } = target;
    lastSupportedEditor = editor;
    const code = editor.document.getText();
    const cfg = readConfig();
    const file = editor.document.uri.toString();
    const input = runInputs.get(file) ?? NO_INPUT;
    const assignment = links.get(file);

    await revealSidebarView();
    if (readsInput(code, language) && !input.stdin.trim()) {
      askForAnswers('This program asks for input. Type the answers under "Input and correct output", one per line, then choose "Help me" again.');
      return;
    }
    markLine(null);
    sidebar?.setState(
      buildBaseState({
        status: 'loading',
        statusMessage: 'Running your code locally on this machine...',
        errorMessage: undefined,
        showLevel5Confirm: false,
        showReflectionBox: false,
      })
    );

    const runResult = await runCodeLocally(language, code, {
      timeoutMs: Math.max(1, cfg.timeoutSeconds) * 1000,
      pythonPath: cfg.pythonPath,
      javacPath: cfg.javacPath,
      javaPath: cfg.javaPath,
      gppPath: cfg.gppPath,
      stdin: input.stdin,
      workingDir: editor.document.uri.scheme === 'file' ? path.dirname(editor.document.uri.fsPath) : undefined,
    });

    const verdict = judgeRun(runResult, input.expected);
    // Without a compiler, the errors that VS Code itself shows are still worth explaining.
    const diagText = runResult.phase === 'spawn_error' ? collectEditorDiagnosticsText(editor.document) : '';
    if (verdict === 'not_started' && !diagText) {
      sidebar?.setState(buildBaseState({ status: 'error', lastRun: runResult, errorMessage: runResult.stderr }));
      return;
    }
    if (verdict === 'needs_input') {
      askForAnswers('The program asked for more answers than it got. Add them, one per line, then choose "Help me" again.', runResult);
      return;
    }

    const before = sidebar?.getState();
    const previous =
      before?.attempt && before.status !== 'resolved' && analysed?.file === file && analysed.attemptId === before.attempt.id
        ? before.attempt
        : undefined;
    const ranCleanly = verdict === 'clean' || verdict === 'as_expected' || verdict === 'wrong_output';
    const showCleanRun = (): void => {
      sidebar?.setState(
        buildBaseState({
          status: 'clean_run',
          lastRun: runResult,
          attempt: previous ?? null,
          hints: previous ? before?.hints ?? [] : [],
          statusMessage: previous
            ? 'Your program works. Choose "Mark as fixed" to save it to your progress.'
            : verdict === 'as_expected'
              ? 'Your program prints what you expected.'
              : 'Your program ran without errors. If the result is wrong, type the correct output below and choose "Help me" again.',
        })
      );
    };
    if (verdict === 'as_expected') {
      showCleanRun();
      return;
    }

    const errorText = ranCleanly
      ? runResult.stdout
      : diagText || runResult.stderr.trim() || `Process exited with code ${runResult.exit_code}.`;

    sidebar?.setState(
      buildBaseState({
        status: 'loading',
        lastRun: runResult,
        statusMessage: runResult.timed_out
          ? 'Your program ran longer than the timeout and was stopped. Analyzing...'
          : 'Looking for the problem...',
      })
    );

    try {
      const attempt = await apiClient.createAttempt({
        language,
        code,
        errorText,
        timedOut: runResult.timed_out,
        previousAttemptId: previous?.id,
        assignmentId: assignment?.id,
        stdin: input.stdin,
        expectedOutput: verdict === 'wrong_output' ? input.expected : undefined,
        // Only the server can tell whether a calculation contradicts its label, such as "Sum: 2" for 5 - 3.
        contradictsLabel: verdict === 'clean',
      });
      analysed = { attemptId: attempt.id, file, code };
      if (previous && attempt.id === previous.id) {
        // Same mistake after an edit: keep the hints. Level 5 still needs its own confirmation.
        const mayAdvance = attempt.current_level < Math.min(4, attempt.max_level_allowed);
        const next = mayAdvance ? await apiClient.requestNextHint(attempt.id) : undefined;
        sidebar?.setState(
          buildBaseState({
            status: 'active',
            statusMessage: next
              ? `Same mistake, analysed again with your current code. Unlocked Level ${next.level}: ${next.level_name}.`
              : 'Same mistake, analysed again with your current code.',
            lastRun: runResult,
            attempt: next ? { ...attempt, current_level: next.level } : attempt,
            hints: next ? [...(before?.hints ?? []), next] : before?.hints ?? [],
          })
        );
        markLine(next ? lineOf(next) : null);
        return;
      }
      const firstHint = await apiClient.requestNextHint(attempt.id);
      attempt.current_level = firstHint.level;
      sidebar?.setState(
        buildBaseState({
          status: 'active',
          statusMessage: runResult.timed_out
            ? `Your program ran longer than ${cfg.timeoutSeconds} seconds and was stopped. A hint is ready.`
            : verdict === 'wrong_output'
              ? 'The output is not what you expected. A hint is ready.'
              : verdict === 'clean'
                ? 'Your program runs, but a result does not match its label. A hint is ready.'
                : 'Your program has a problem. A hint is ready.',
          lastRun: runResult,
          attempt,
          hints: [firstHint],
          feedbackSent: {},
        })
      );
    } catch (err) {
      const statusCode = err instanceof ApiClientError ? err.statusCode : undefined;
      if (verdict === 'clean' && statusCode !== 401) {
        // 400 means that every result matches its label. Without an answer, a clean run is still a clean run.
        showCleanRun();
        return;
      }
      if (assignment && (statusCode === 403 || statusCode === 404)) {
        await links.remove(file);
        sidebar?.setState(
          buildBaseState({
            status: 'error',
            lastRun: runResult,
            attempt: null,
            hints: [],
            errorMessage: `The assignment "${assignment.title}" is no longer available to you. Your file stays, as free practice. Choose "Help me" again.`,
          })
        );
        return;
      }
      const message = describeApiError(
        err,
        'The server did not respond. Your code stays on your machine. Try again.'
      );
      sidebar?.setState(
        buildBaseState({
          status: 'error',
          lastRun: runResult,
          errorMessage: message,
        })
      );
    }
  };

  const advanceHint = async (): Promise<void> => {
    const current = sidebar?.getState();
    const attempt = current?.attempt;
    if (!attempt || current?.status === 'resolved') {
      await handleHelpMe();
      return;
    }

    const target = pickTargetEditor();
    if (
      target &&
      analysed?.attemptId === attempt.id &&
      analysed.file === target.editor.document.uri.toString() &&
      analysed.code !== target.editor.document.getText()
    ) {
      await handleHelpMe();
      return;
    }

    if (attempt.current_level >= attempt.max_level_allowed) {
      sidebar?.setState(
        buildBaseState({
          status: 'active',
          statusMessage: `Level ${attempt.max_level_allowed} is the highest level allowed here.`,
        })
      );
      return;
    }

    // Section 9.4: Level 5 always requires deliberate confirmation first
    if (attempt.current_level === 4 && !current.showLevel5Confirm) {
      sidebar?.setState(
        buildBaseState({
          status: 'active',
          showLevel5Confirm: true,
          statusMessage: 'Confirm before you see the full solution.',
        })
      );
      return;
    }

    sidebar?.setState(
      buildBaseState({
        status: 'loading',
        statusMessage: `Unlocking Level ${attempt.current_level + 1} hint...`,
        showLevel5Confirm: false,
      })
    );

    try {
      const nextHint = await apiClient.requestNextHint(attempt.id);
      const updatedAttempt = { ...attempt, current_level: nextHint.level };
      const existingHints = current?.hints ?? [];
      sidebar?.setState(
        buildBaseState({
          status: 'active',
          attempt: updatedAttempt,
          hints: [...existingHints, nextHint],
          statusMessage:
            nextHint.level === 5 && !nextHint.solution_code
              ? 'Reached Level 5 fallback notice.'
              : `Unlocked Level ${nextHint.level}: ${nextHint.level_name}.`,
        })
      );
      const line = lineOf(nextHint);
      if (line) {
        markLine(line);
      }
    } catch (err) {
      const message = describeApiError(err, 'Could not fetch the next hint. Try again.');
      sidebar?.setState(
        buildBaseState({
          status: 'error',
          errorMessage: message,
        })
      );
    }
  };

  /** Refresh what is known about linked assignments. Hints work without this, so errors do not matter. */
  const refreshAssignments = async (): Promise<void> => {
    if (await apiClient.isSignedIn()) {
      await apiClient.listAssignments().then((list) => links.refresh(list)).catch(() => undefined);
    }
  };

  const forgetAttempt = (): Partial<WebviewState> => {
    markLine(null);
    analysed = undefined;
    return { status: 'idle', attempt: null, hints: [], lastRun: null, feedbackSent: {} };
  };

  const pickAssignment = async (): Promise<Assignment | undefined> => {
    let list = await apiClient.listAssignments();
    if (list.length === 0) {
      const choice = await vscode.window.showInformationMessage(
        'You have no assignments yet. Join a class with the code from your instructor.',
        'Join a class'
      );
      const joinCode = choice && (await vscode.window.showInputBox({ title: 'Join a class', prompt: 'Code from your instructor' }));
      if (!joinCode?.trim()) {
        return undefined;
      }
      const preview = await apiClient.lookUpClass(joinCode.trim());
      const answer = await vscode.window.showInformationMessage(
        `Join "${preview.name}"?`,
        {
          modal: true,
          detail: `Instructor: ${preview.instructor_name} (${preview.instructor_email})\n\nThis instructor will see your name, email and all your attempts with their code, including free practice and attempts from before you joined. Join only if this is your instructor. You can leave the class on the website.`,
        },
        'Join'
      );
      if (answer !== 'Join') {
        return undefined;
      }
      const joined = await apiClient.joinClass(joinCode.trim());
      list = await apiClient.listAssignments();
      if (list.length === 0) {
        void vscode.window.showInformationMessage(`You joined ${joined.name}. It has no assignments yet.`);
        return undefined;
      }
    }
    await links.refresh(list);
    const picked = await vscode.window.showQuickPick(
      list.map((assignment) => ({
        label: assignment.title,
        description: [assignment.class_name, assignment.language === 'cpp' ? 'C++' : assignment.language === 'java' ? 'Java' : 'Python'].filter(Boolean).join(', '),
        detail: assignment.description,
        assignment,
      })),
      { title: 'Open an assignment', placeHolder: 'Choose an assignment' }
    );
    return picked?.assignment;
  };

  /** Ask where the assignment's file goes. A file that already has text is opened as it is. */
  const createAssignmentFile = async (assignment: Assignment): Promise<vscode.TextDocument | undefined> => {
    const name =
      assignment.language === 'java'
        ? extractJavaClassName(assignment.starter_code)
        : assignment.title.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'assignment';
    const folder = vscode.workspace.workspaceFolders?.[0]?.uri ?? vscode.Uri.file(os.homedir());
    const uri = await vscode.window.showSaveDialog({
      title: `Save "${assignment.title}" as`,
      defaultUri: vscode.Uri.joinPath(folder, `${name}.${EXTENSIONS[assignment.language]}`),
      saveLabel: 'Create file',
    });
    if (!uri) {
      return undefined;
    }
    const existing = await vscode.workspace.fs.readFile(uri).then((bytes) => bytes.length, () => 0);
    if (existing > 0) {
      void vscode.window.showInformationMessage('This file already has text, so it was opened without changing it.');
    } else {
      await vscode.workspace.fs.writeFile(uri, new TextEncoder().encode(assignment.starter_code));
    }
    return vscode.workspace.openTextDocument(uri);
  };

  const handleOpenAssignment = async (): Promise<void> => {
    if (!(await ensureSignedIn())) {
      return;
    }
    try {
      const assignment = await pickAssignment();
      if (!assignment) {
        return;
      }
      const target = pickTargetEditor();
      let document: vscode.TextDocument | undefined;
      // An unsaved file has no lasting name, so it cannot be remembered.
      if (target?.language === assignment.language && target.editor.document.uri.scheme === 'file') {
        const useOpenFile = `Use ${path.basename(target.editor.document.fileName)}`;
        const choice = await vscode.window.showQuickPick(['Create a new file with the starter code', useOpenFile], {
          title: assignment.title,
          placeHolder: 'Where do you want to work?',
        });
        if (!choice) {
          return;
        }
        document = choice === useOpenFile ? target.editor.document : await createAssignmentFile(assignment);
      } else {
        document = await createAssignmentFile(assignment);
      }
      if (!document) {
        return;
      }
      await links.set(document.uri.toString(), assignment);
      lastSupportedEditor = await vscode.window.showTextDocument(document);
      await revealSidebarView();
      sidebar?.setState(
        buildBaseState({ ...forgetAttempt(), statusMessage: `Opened "${assignment.title}". Write your program, then choose "Help me" when you are stuck.` })
      );
    } catch (err) {
      await revealSidebarView();
      sidebar?.setState(
        buildBaseState({ status: 'error', errorMessage: describeApiError(err, 'The assignment could not be opened. Try again.') })
      );
    }
  };

  const handleCloseAssignment = async (): Promise<void> => {
    await links.remove(sidebar?.getState().fileKey ?? '');
    sidebar?.setState(buildBaseState({ ...forgetAttempt(), statusMessage: 'Assignment closed. This file is free practice now.' }));
  };

  /** Put a level 5 program in the student's file. Undo (Ctrl+Z) brings their own code back. */
  const handleApplySolution = async (hintId: string, teacher: boolean): Promise<void> => {
    const hint = sidebar?.getState().hints.find((item) => item.hint_id === hintId);
    const program = teacher ? hint?.teacher_solution_code : hint?.solution_code;
    if (!program || !analysed) {
      return;
    }
    const document = await vscode.workspace.openTextDocument(vscode.Uri.parse(analysed.file));
    const edit = new vscode.WorkspaceEdit();
    edit.replace(document.uri, new vscode.Range(0, 0, document.lineCount, 0), program);
    await vscode.workspace.applyEdit(edit);
    await vscode.window.showTextDocument(document);
    markLine(null);
    sidebar?.setState(buildBaseState({ statusMessage: 'The solution is in your file. Choose "Run again" to check it. Undo brings your code back.' }));
  };

  /** One thing at a time: a second click while the program runs must not start it again. */
  let isBusy = false;
  const oneAtATime = (action: () => Promise<void>) => async (): Promise<void> => {
    if (isBusy) {
      return;
    }
    isBusy = true;
    try {
      await action();
    } finally {
      isBusy = false;
    }
  };
  const helpMe = oneAtATime(handleHelpMe);
  const nextHint = oneAtATime(advanceHint);

  const setRunInput = (fileKey: string, input: RunInput): void => {
    runInputs.set(fileKey, input);
  };

  const handleSignIn = async (): Promise<void> => {
    const email = await vscode.window.showInputBox({
      title: 'SocraCode Sign In (1/2)',
      prompt: 'Enter your SocraCode account email',
      placeHolder: 'student@example.edu',
      ignoreFocusOut: true,
    });
    if (!email) {
      return;
    }
    const password = await vscode.window.showInputBox({
      title: 'SocraCode Sign In (2/2)',
      prompt: 'Enter your SocraCode password',
      password: true,
      ignoreFocusOut: true,
    });
    if (!password) {
      return;
    }

    try {
      const auth = await apiClient.login(email.trim(), password);
      sidebar?.setState(
        buildBaseState({
          user: auth.user,
          statusMessage: `Signed in as ${auth.user.name}. Your attempts here also appear on your progress page.`,
          errorMessage: undefined,
        })
      );
      void refreshAssignments();
      void vscode.window.showInformationMessage(`SocraCode: Signed in as ${auth.user.name}.`);
    } catch (err) {
      const message = err instanceof ApiClientError ? err.message : 'Sign in failed.';
      sidebar?.setState(
        buildBaseState({
          status: 'error',
          errorMessage: message,
        })
      );
    }
  };

  const handleSignOut = async (): Promise<void> => {
    await apiClient.logout();
    forgetAttempt();
    sidebar?.setState(
      buildBaseState({
        user: null,
        status: 'idle',
        attempt: null,
        hints: [],
        feedbackSent: {},
        statusMessage: 'Signed out. Sign in to get hints.',
        errorMessage: undefined,
      })
    );
  };

  const initialState: WebviewState = {
    status: 'idle',
    statusMessage: 'Open a Python, Java, or C++ file and run "SocraCode: Help me" to start.',
    activeLanguage: mapVsCodeLanguageId(vscode.window.activeTextEditor?.document.languageId ?? '') ?? undefined,
    activeFileName: vscode.window.activeTextEditor
      ? path.basename(vscode.window.activeTextEditor.document.fileName)
      : undefined,
    backendUrl: readConfig().backendUrl,
    privacySummary: EXTENSION_PRIVACY_SUMMARY,
    user: null,
    lastRun: null,
    attempt: null,
    hints: [],
    feedbackSent: {},
    showLevel5Confirm: false,
    showReflectionBox: false,
    assignment: null,
    fileKey: '',
    runInput: NO_INPUT,
    askForInput: false,
  };

  const sidebar = new SocraCodeSidebarProvider(context.extensionUri, initialState, {
    onReady: async () => {
      const user = await apiClient.getCurrentUser();
      await refreshAssignments();
      sidebar.setState(buildBaseState({ user }));
    },
    onHelpMe: helpMe,
    onNextHint: nextHint,
    onConfirmLevel5: nextHint,
    onSetRunInput: setRunInput,
    onOpenAssignment: handleOpenAssignment,
    onCloseAssignment: handleCloseAssignment,
    onApplySolution: handleApplySolution,
    onCancelLevel5: () => {
      sidebar.setState(
        buildBaseState({
          status: 'active',
          showLevel5Confirm: false,
          statusMessage: 'Keep working from the Level 4 example. Ask for Level 5 again whenever ready.',
        })
      );
    },
    onOpenResolvePrompt: () => {
      sidebar.setState(
        buildBaseState({
          status: sidebar.getState().status,
          showReflectionBox: true,
          showLevel5Confirm: false,
        })
      );
    },
    onCancelResolvePrompt: () => {
      sidebar.setState(
        buildBaseState({
          status: sidebar.getState().status,
          showReflectionBox: false,
        })
      );
    },
    onSubmitResolve: async (reflection?: string) => {
      const attempt = sidebar.getState().attempt;
      if (!attempt) {
        return;
      }
      try {
        await apiClient.resolveAttempt(attempt.id, reflection);
        markLine(null);
        sidebar.setState(
          buildBaseState({
            status: 'resolved',
            showReflectionBox: false,
            statusMessage: 'Fixed. Added to your history.',
          })
        );
      } catch (err) {
        const message = err instanceof ApiClientError ? err.message : 'Could not mark attempt fixed.';
        sidebar.setState(
          buildBaseState({
            status: 'error',
            showReflectionBox: false,
            errorMessage: message,
          })
        );
      }
    },
    onSendFeedback: async (hintId: string, helpful: boolean) => {
      try {
        await apiClient.sendHintFeedback(hintId, helpful);
        const sent = { ...(sidebar.getState().feedbackSent ?? {}), [hintId]: true };
        sidebar.setState(
          buildBaseState({
            status: sidebar.getState().status,
            feedbackSent: sent,
          })
        );
      } catch {
        // Ignore transient feedback errors
      }
    },
    onSignIn: handleSignIn,
    onSignOut: handleSignOut,
    onGoToLine: async (lineNumber: number) => {
      if (!analysed) {
        return;
      }
      // The analysed file, which is not always the one in front.
      const document = await vscode.workspace.openTextDocument(vscode.Uri.parse(analysed.file));
      const line = Math.max(0, Math.min(lineNumber - 1, document.lineCount - 1));
      const start = new vscode.Position(line, 0);
      await vscode.window.showTextDocument(document, { selection: new vscode.Range(start, start) });
      markLine(line + 1);
    },
  });

  context.subscriptions.push(
    hintLine,
    // The mark belongs to the line as it was analysed.
    vscode.workspace.onDidChangeTextDocument((event) => {
      if (event.contentChanges.length > 0 && event.document.uri.toString() === analysed?.file) {
        markLine(null);
      }
    }),
    vscode.window.registerWebviewViewProvider(SocraCodeSidebarProvider.viewType, sidebar, {
      webviewOptions: { retainContextWhenHidden: true },
    }),
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      if (editor && mapVsCodeLanguageId(editor.document.languageId)) {
        lastSupportedEditor = editor;
      }
      sidebar.setState(buildBaseState({ status: sidebar.getState().status }));
    }),
    vscode.commands.registerCommand('socracode.helpMe', helpMe),
    vscode.commands.registerCommand('socracode.openAssignment', handleOpenAssignment),
    vscode.commands.registerCommand('socracode.nextHint', async () => {
      await revealSidebarView();
      await nextHint();
    }),
    vscode.commands.registerCommand('socracode.signIn', () => handleSignIn()),
    vscode.commands.registerCommand('socracode.signOut', () => handleSignOut())
  );

  return {
    getState: () => sidebar.getState(),
    setRunInput: (input) => setRunInput(pickTargetEditor()?.editor.document.uri.toString() ?? '', input),
  };
}

export function deactivate(): void {
  // No lingering background processes; local runs terminate on completion/timeout.
}
