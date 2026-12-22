import * as path from 'node:path';
import * as vscode from 'vscode';
import { ApiClientError, SocraCodeApiClient, type TokenStore } from './apiClient';
import { runCodeLocally } from './localRunner';
import { EXTENSION_PRIVACY_SUMMARY, mapVsCodeLanguageId } from './privacy';
import { SocraCodeSidebarProvider } from './sidebarProvider';
import type { ExtensionConfigSnapshot, SupportedLanguage, WebviewState } from './types';

const TOKEN_SECRET_KEY = 'socracode.authToken';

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

export function activate(context: vscode.ExtensionContext): void {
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
        statusMessage: 'Sign in to get hints. Your code still runs without an account.',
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

    await revealSidebarView();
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
    });

    const diagText = collectEditorDiagnosticsText(editor.document);

    if (runResult.phase === 'spawn_error' && !diagText) {
      sidebar?.setState(
        buildBaseState({
          status: 'error',
          lastRun: runResult,
          errorMessage: runResult.stderr,
        })
      );
      return;
    }

    if (runResult.exit_code === 0 && !runResult.timed_out && !diagText) {
      const prevAttempt = sidebar?.getState().attempt ?? null;
      const isActiveAttempt = prevAttempt && sidebar?.getState().status !== 'resolved';
      sidebar?.setState(
        buildBaseState({
          status: 'clean_run',
          lastRun: runResult,
          statusMessage: isActiveAttempt
            ? 'Program ran with no errors. Click "Mark as fixed" to save your progress.'
            : `Program ran cleanly in ${runResult.duration_ms} ms. No bug detected.`,
        })
      );
      return;
    }

    const errorText =
      runResult.phase === 'spawn_error'
        ? diagText
        : runResult.stderr.trim() || diagText || `Process exited with code ${runResult.exit_code}.`;

    sidebar?.setState(
      buildBaseState({
        status: 'loading',
        lastRun: runResult,
        statusMessage: runResult.timed_out
          ? 'Your program ran longer than the timeout and was stopped. Analyzing...'
          : 'Analyzing error and unlocking Level 1 hint...',
      })
    );

    try {
      const file = editor.document.uri.toString();
      const before = sidebar?.getState();
      const previous =
        before?.attempt && before.status !== 'resolved' && analysed?.file === file && analysed.attemptId === before.attempt.id
          ? before.attempt
          : undefined;
      const attempt = await apiClient.createAttempt({
        language,
        code,
        errorText,
        timedOut: runResult.timed_out,
        previousAttemptId: previous?.id,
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
        return;
      }
      const firstHint = await apiClient.requestNextHint(attempt.id);
      attempt.current_level = firstHint.level;
      sidebar?.setState(
        buildBaseState({
          status: 'active',
          statusMessage: runResult.timed_out
            ? 'Your program ran longer than 5 seconds and was stopped. Check for a loop that never ends.'
            : `Diagnosed ${attempt.category.replace(/_/g, ' ')}. Level 1 hint is ready.`,
          lastRun: runResult,
          attempt,
          hints: [firstHint],
          feedbackSent: {},
        })
      );
    } catch (err) {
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
          statusMessage: 'Confirm before viewing the Level 5 full solution.',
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
          statusMessage: `Signed in as ${auth.user.name}. Your extension attempts will sync to your progress dashboard.`,
          errorMessage: undefined,
        })
      );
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
  };

  const sidebar = new SocraCodeSidebarProvider(context.extensionUri, initialState, {
    onReady: async () => {
      const user = await apiClient.getCurrentUser();
      sidebar.setState(buildBaseState({ user }));
    },
    onHelpMe: handleHelpMe,
    onNextHint: advanceHint,
    onConfirmLevel5: advanceHint,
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
      const target = pickTargetEditor();
      if (!target) {
        return;
      }
      const doc = target.editor.document;
      const clampedLine = Math.max(0, Math.min(lineNumber - 1, doc.lineCount - 1));
      const range = doc.lineAt(clampedLine).range;
      target.editor.selection = new vscode.Selection(range.start, range.start);
      target.editor.revealRange(range, vscode.TextEditorRevealType.InCenterIfOutsideViewport);
      await vscode.window.showTextDocument(doc, { preserveFocus: false });
    },
  });

  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(SocraCodeSidebarProvider.viewType, sidebar, {
      webviewOptions: { retainContextWhenHidden: true },
    }),
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      if (editor && mapVsCodeLanguageId(editor.document.languageId)) {
        lastSupportedEditor = editor;
      }
      sidebar.setState(buildBaseState({ status: sidebar.getState().status }));
    }),
    vscode.commands.registerCommand('socracode.helpMe', () => handleHelpMe()),
    vscode.commands.registerCommand('socracode.nextHint', async () => {
      await revealSidebarView();
      await advanceHint();
    }),
    vscode.commands.registerCommand('socracode.signIn', () => handleSignIn()),
    vscode.commands.registerCommand('socracode.signOut', () => handleSignOut())
  );
}

export function deactivate(): void {
  // No lingering background processes; local runs terminate on completion/timeout.
}
