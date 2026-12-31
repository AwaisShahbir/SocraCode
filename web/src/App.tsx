import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AArrowDown, AArrowUp, BookOpen, Check, CircleAlert, CircleCheck, Code2, Copy, Download, FileCode2, FolderOpen, LoaderCircle, Play, RotateCcw } from 'lucide-react';
import { LANGUAGE_IDS, LANGUAGES } from './lib/languages';
import { useLadderWidth } from './lib/ladderWidth';
import { useTheme } from './lib/theme';
import { keysOf, useShortcuts } from './lib/shortcuts';
import { useCopy } from './lib/useCopy';
import { useLiveRun } from './lib/useLiveRun';
import { detectLanguageMismatch } from './lib/languageDetect';
import { describeEnvironmentProblem, needsMoreInput, preventsStart, readsInput, sameOutput } from './lib/runChecks';
import { Dialog } from './components/Dialog';
import { PanelDivider } from './components/PanelDivider';
import { Header, type AppView } from './components/Header';
import { CodeEditor, type LineHighlight } from './features/editor/CodeEditor';
import { EXAMPLES, type PracticeExample } from './features/practice/examples';
import { PracticeGuide } from './features/practice/PracticeGuide';
import { OutputConsole } from './features/output/OutputConsole';
import { HintLadderPanel } from './features/ladder/HintLadderPanel';
import { AuthModal } from './features/auth/AuthModal';
import { OnboardingTour } from './features/auth/OnboardingTour';
import { SignInGate } from './features/auth/SignInGate';
import { StudentDashboard } from './features/dashboard/StudentDashboard';
import { SettingsPage } from './features/settings/SettingsPage';
import { InstructorDashboard } from './features/instructor/InstructorDashboard';
import {
  createAttempt,
  executeRun,
  fetchCurrentUser,
  isSignedIn,
  logoutUser,
  requestNextHint,
  requestWholeProgram,
  resolveAttempt,
  saveFile,
  sendHintFeedback,
  SESSION_ENDED_EVENT,
  updateAttemptCode,
  type FailedRun,
} from './lib/api';
import type { Assignment, Attempt, RunResult, SupportedLanguage, UnlockedHint, User } from './types/runner';

interface Status {
  text: string;
  kind: 'info' | 'busy' | 'success' | 'error';
}

interface EditorContent {
  language: SupportedLanguage;
  code: string;
  fileName: string | null;
  /** Correct output that belongs to this program. */
  expected?: string;
}

/** A run that went wrong, kept so it can be analysed (also later, once the student signs in). */
interface FailedProgram {
  request: FailedRun;
  key: string;
}

const FONT_SIZES = [12, 14, 16, 18, 20, 24];

const START: Status = { text: 'Write, paste or open a program, then run it.', kind: 'info' };

export const App: React.FC = () => {
  const { mode, setMode, resolvedTheme } = useTheme();
  const [activeView, setActiveView] = useState<AppView>('practice');
  const [user, setUser] = useState<User | null>(null);
  // While a saved session is being checked, do not show "Sign in" to someone who is signed in.
  const [isCheckingUser, setIsCheckingUser] = useState(true);
  const [auth, setAuth] = useState<{ mode: 'login' | 'register'; reason: string | null } | null>(null);
  const [tourOpen, setTourOpen] = useState(() => {
    try {
      return localStorage.getItem('socracode_tour_seen') !== '1';
    } catch {
      return false;
    }
  });

  const [language, setLanguage] = useState<SupportedLanguage>('python');
  const [code, setCode] = useState('');
  const [fileName, setFileName] = useState<string | null>(null);
  const [activeAssignment, setActiveAssignment] = useState<Assignment | null>(null);
  const [stdinText, setStdinText] = useState('');
  const [expectedText, setExpectedText] = useState('');
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [isEditorReady, setIsEditorReady] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [status, setStatus] = useState<Status>(START);
  const [undo, setUndo] = useState<EditorContent | null>(null);
  const drafts = useRef<Partial<Record<SupportedLanguage, EditorContent>>>({});
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [activeAttempt, setActiveAttempt] = useState<Attempt | null>(null);
  const [failedProgram, setFailedProgram] = useState<FailedProgram | null>(null);
  // The exact program (code, input, expected output) that the current attempt was analysed for.
  const [analysedKey, setAnalysedKey] = useState('');
  const [hints, setHints] = useState<UnlockedHint[]>([]);
  const [isLoadingHint, setIsLoadingHint] = useState(false);
  const [highlight, setHighlight] = useState<LineHighlight | null>(null);
  const [showReflection, setShowReflection] = useState(false);
  const [reflection, setReflection] = useState('');
  const { screen: liveScreen, run: runLive, answer: answerLive, endInput: endLiveInput, stop: stopLive } = useLiveRun();
  // The answers of the last run, so that a hint for edited code does not ask for all of them again.
  const lastAnswers = useRef('');
  // The attempt whose mistake was seen to be corrected while the program was still running.
  const solvedWhileRunning = useRef<string | null>(null);
  const ladder = useLadderWidth();
  const { copied, copy } = useCopy();
  const shortcuts = useShortcuts();
  const [fontSize, setFontSize] = useState(() => {
    try {
      const saved = Number(localStorage.getItem('socracode_font_size'));
      return FONT_SIZES.includes(saved) ? saved : 14;
    } catch {
      return 14;
    }
  });

  const clearAttempt = useCallback(() => {
    setActiveAttempt(null);
    setAnalysedKey('');
    setHints([]);
    setHighlight(null);
    setShowReflection(false);
  }, []);

  useEffect(() => {
    void fetchCurrentUser()
      .then((found) => {
        if (found) setUser(found);
      })
      .finally(() => setIsCheckingUser(false));

    const onSessionEnded = () => {
      setUser(null);
      clearAttempt();
      setStatus({ text: 'Your session has ended. Sign in again to get hints.', kind: 'info' });
    };
    window.addEventListener(SESSION_ENDED_EVENT, onSessionEnded);
    return () => window.removeEventListener(SESSION_ENDED_EVENT, onSessionEnded);
  }, [clearAttempt]);

  // Every page starts at its top.
  useEffect(() => {
    // In braces: newer browsers return a promise here, which React would take for a clean-up function.
    window.scrollTo(0, 0);
  }, [activeView]);

  const openAuth = (authMode: 'login' | 'register', reason: string | null = null) => setAuth({ mode: authMode, reason });

  const closeTour = () => {
    setTourOpen(false);
    try {
      localStorage.setItem('socracode_tour_seen', '1');
    } catch {
      // Private browsing: the tour shows again next time.
    }
  };

  const changeFontSize = (next: number) => {
    setFontSize(next);
    try {
      localStorage.setItem('socracode_font_size', String(next));
    } catch {
      // Private browsing: the size is not remembered.
    }
  };

  const current = (): EditorContent => ({ language, code, fileName, expected: expectedText });

  const showProgram = (next: EditorContent, message: string) => {
    stopLive();
    lastAnswers.current = '';
    setLanguage(next.language);
    setCode(next.code);
    setFileName(next.fileName);
    // An expected output belongs to one program, so it never carries over to the next.
    setExpectedText(next.expected ?? '');
    setRunResult(null);
    setFailedProgram(null);
    clearAttempt();
    setStatus({ text: message, kind: 'info' });
  };

  /** Replace the editor content, but let the student take it back. */
  const replaceProgram = (next: EditorContent, message: string) => {
    setUndo(code.trim() && code !== next.code ? current() : null);
    showProgram(next, message);
  };

  const handleLanguageChange = (next: SupportedLanguage) => {
    // Each language keeps its own draft, so switching never loses work.
    if (!activeAssignment) drafts.current[language] = current();
    setActiveAssignment(null);
    setUndo(null);
    showProgram(drafts.current[next] ?? { language: next, code: '', fileName: null }, `Language set to ${LANGUAGES[next].label}.`);
  };

  const handleOpenFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const ending = file.name.toLowerCase().split('.').pop() ?? '';
    const fileLanguage: SupportedLanguage =
      ending === 'py' ? 'python' : ending === 'java' ? 'java' : ['cpp', 'cc', 'cxx'].includes(ending) ? 'cpp' : language;
    const text = await file.text();
    setActiveAssignment(null);
    replaceProgram({ language: fileLanguage, code: text, fileName: file.name }, `Opened ${file.name}.`);
  };

  const handleOpenAssignment = (assignment: Assignment) => {
    setActiveView('practice');
    setActiveAssignment(assignment);
    replaceProgram(
      { language: assignment.language, code: assignment.starter_code || '', fileName: null },
      `Opened the assignment "${assignment.title}".`
    );
  };

  const handleOpenExample = (example: PracticeExample) => {
    setActiveAssignment(null);
    replaceProgram(
      { language: example.language, code: example.code, fileName: null, expected: example.expected },
      `Opened "${example.title}". Run it to see what happens.`
    );
    window.scrollTo({ top: 0 });
    document.getElementById('run-code-button')?.focus({ preventScroll: true });
  };

  const showExamples = () => {
    const section = document.getElementById('examples');
    section?.scrollIntoView();
    section?.focus({ preventScroll: true });
  };

  const handleSaveFile = () => {
    saveFile(new Blob([code], { type: 'text/plain' }), shownFile);
    setStatus({ text: `Saved a copy as ${shownFile}.`, kind: 'info' });
  };

  const handlePracticeCategory = (category: string) => {
    setActiveView('practice');
    const example =
      EXAMPLES.find((e) => e.category === category && e.language === language) ?? EXAMPLES.find((e) => e.category === category);
    if (example) handleOpenExample(example);
    else setStatus({ text: `Write or open a program to practise: ${category.replace(/_/g, ' ')}.`, kind: 'info' });
  };

  const handleClear = () => {
    const starter = activeAssignment?.starter_code || '';
    replaceProgram({ language, code: starter, fileName: null }, activeAssignment ? 'Starter code restored.' : 'Editor cleared.');
  };

  const handleUndo = () => {
    if (!undo) return;
    showProgram(undo, 'Your previous code is back.');
    setUndo(null);
  };

  /** Ask the server what is wrong with a failed program. Needs a signed-in student. */
  const analyse = useCallback(
    async (failed: FailedProgram, previous: Attempt | null): Promise<Attempt | null> => {
      setStatus({ text: 'Looking for the problem', kind: 'busy' });
      // Editing the code keeps the hint level as long as it is still the same mistake.
      const attempt = previous
        ? ((await updateAttemptCode(previous.id, failed.request)) ?? (isSignedIn() ? await createAttempt(failed.request) : null))
        : await createAttempt(failed.request);
      if (!attempt) {
        // When the session ended, that message is already shown.
        if (isSignedIn()) {
          setStatus({ text: 'The server could not analyse your code. Your code is still here. Run it again.', kind: 'error' });
        }
        return null;
      }
      const isSame = attempt.id === previous?.id;
      setActiveAttempt(attempt);
      setAnalysedKey(failed.key);
      if (!isSame) setHints([]);
      setStatus({
        text: isSame
          ? 'Same problem as before. The next hint uses your new code.'
          : previous
            ? 'This is a different problem, so its hints start at level 1.'
            : failed.request.contradicts_label
              ? 'Your program runs, but a result does not match its label. A hint is ready.'
              : 'Your program has a problem. A hint is ready.',
        kind: 'error',
      });
      return attempt;
    },
    []
  );

  /**
   * Run the program that is in the editor right now, and analyse it when it goes wrong.
   * Returns the attempt to give hints for, or null when there is nothing to hint at.
   */
  const handleRun = useCallback(async (repeatAnswers = false): Promise<Attempt | null> => {
    if (isRunning) return null;
    if (!code.trim()) {
      setStatus({ text: 'The editor is empty. Write or open a program first.', kind: 'info' });
      return null;
    }

    const detected = activeAssignment ? null : detectLanguageMismatch(code, language);
    const runLanguage = detected ?? language;
    if (detected) {
      setLanguage(detected);
      setFileName(null);
      clearAttempt();
    }
    setIsRunning(true);
    setUndo(null);
    setHighlight(null);
    setStatus({
      text: detected ? `This looks like ${LANGUAGES[detected].label}. Running it as ${LANGUAGES[detected].label}` : 'Running your code',
      kind: 'busy',
    });

    try {
      let typed = stdinText;
      let result: RunResult;
      const talk = async (stdin: string) => {
        setRunResult(null);
        setStatus({ text: 'Your program is running. Answer its questions in the Output tab.', kind: 'busy' });
        const live = await runLive({ language: runLanguage, code, stdin: stdin || null }, () => {
          // A program with a menu can run for minutes. The student must not wait for its end to hear that the mistake is gone.
          if (detected || !activeAttempt || !failedProgram || !preventsStart(failedProgram.request.error_text)) return;
          solvedWhileRunning.current = activeAttempt.id;
          void resolveAttempt(activeAttempt.id, '');
          clearAttempt();
          setFailedProgram(null);
          setStatus({ text: 'That mistake is corrected. Your program runs now and waits for your answer in the Output tab.', kind: 'success' });
        });
        typed = live.typed;
        lastAnswers.current = typed;
        return live.result;
      };
      const answers = repeatAnswers ? lastAnswers.current : '';
      if (readsInput(code, runLanguage) && !stdinText.trim()) {
        result = await talk(answers);
      } else {
        result = await executeRun({ language: runLanguage, code, stdin: stdinText || null });
        // The Input tab holds too few answers: type those, and let the student give the rest.
        if (needsMoreInput(result)) result = await talk(stdinText);
      }
      setRunResult(result);
      if (result.stopped) {
        setFailedProgram(null);
        setStatus({ text: 'The program was stopped before it finished.', kind: 'info' });
        return null;
      }

      const environmentProblem = describeEnvironmentProblem(result);
      if (environmentProblem) {
        setFailedProgram(null);
        setStatus({ text: environmentProblem, kind: 'error' });
        return null;
      }

      if (needsMoreInput(result)) {
        setFailedProgram(null);
        setStatus({ text: 'The program asked for another answer after the input ended. Run it again to answer.', kind: 'info' });
        return null;
      }

      const ranCleanly = result.exit_code === 0 && !result.timed_out;
      const wantsCheck = Boolean(expectedText.trim());
      const wrongOutput = ranCleanly && wantsCheck && !sameOutput(result.stdout, expectedText);
      const wrongLabel = ranCleanly && !wantsCheck && Boolean(result.contradicts_label);
      if (ranCleanly && !wrongOutput && !wrongLabel) {
        setFailedProgram(null);
        setStatus({ text: wantsCheck ? 'Run finished. The output is what you expected.' : 'Run finished without errors.', kind: 'success' });
        if (activeAttempt && !detected && solvedWhileRunning.current !== activeAttempt.id) setShowReflection(true);
        return null;
      }

      const failed: FailedProgram = {
        key: JSON.stringify([code, stdinText, expectedText]),
        request: {
          language: runLanguage,
          source: 'web',
          code,
          error_text: wrongOutput || wrongLabel ? result.stdout : result.stderr || 'Execution failed',
          timed_out: result.timed_out,
          assignment_id: activeAssignment?.id ?? null,
          stdin: typed || null,
          expected_output: wrongOutput ? expectedText : null,
          contradicts_label: wrongLabel,
        },
      };
      setFailedProgram(failed);
      if (!user) {
        setStatus({
          text: `${wrongOutput ? 'The output is not what you expected.' : wrongLabel ? 'Your program runs, but a result does not match its label.' : 'Run finished with an error.'} Sign in to get hints.`,
          kind: 'error',
        });
        return null;
      }
      return await analyse(failed, detected ? null : activeAttempt);
    } finally {
      setIsRunning(false);
    }
  }, [isRunning, code, language, stdinText, expectedText, activeAssignment, activeAttempt, failedProgram, user, analyse, clearAttempt, runLive]);

  const handleGetNextHint = useCallback(async () => {
    if (!user || !activeAttempt || isLoadingHint || isRunning) return;
    setIsLoadingHint(true);
    try {
      let attempt = activeAttempt;
      if (JSON.stringify([code, stdinText, expectedText]) !== analysedKey) {
        // The editor changed since the last analysis: look at the current code before hinting.
        const refreshed = await handleRun(true);
        if (!refreshed) return;
        // After an edit, never open the full solution without the student confirming it again.
        if (refreshed.id !== attempt.id && attempt.current_level >= 4) return;
        attempt = refreshed;
      }
      if (attempt.current_level >= attempt.max_level_allowed) return;
      const hint = await requestNextHint(attempt.id);
      if (!hint) {
        if (isSignedIn()) {
          setStatus({ text: 'The server did not send a hint. Your code is still here. Try again.', kind: 'error' });
        }
        return;
      }
      setHints((prev) => [...prev, hint]);
      setActiveAttempt((prev) => (prev ? { ...prev, current_level: hint.level } : null));
      const line = hint.level === 3 ? hint.text.match(/line\s+(\d+)/i)?.[1] : undefined;
      if (line) setHighlight({ line: Number(line), focus: false });
    } finally {
      setIsLoadingHint(false);
    }
  }, [user, activeAttempt, isLoadingHint, isRunning, code, stdinText, expectedText, analysedKey, handleRun]);

  const handleGetWholeProgram = async () => {
    if (!activeAttempt || isLoadingHint) return;
    setIsLoadingHint(true);
    try {
      const whole = await requestWholeProgram(activeAttempt.id);
      if (whole) setHints((prev) => prev.map((hint) => (hint.level === 5 ? { ...hint, whole_program: whole } : hint)));
      else if (isSignedIn()) {
        setStatus({ text: 'SocraCode could not correct the whole program. Correct this mistake and run your code to go on.', kind: 'error' });
      }
    } finally {
      setIsLoadingHint(false);
    }
  };

  const handleAuthenticated = (signedIn: User) => {
    setUser(signedIn);
    // Continue where the student was: help with the run that made them sign in.
    if (failedProgram) void analyse(failedProgram, null);
    else if (activeView === 'practice' && signedIn.role === 'instructor') setActiveView('instructor');
    else setStatus({ text: `Signed in as ${signedIn.name}.`, kind: 'success' });
  };

  const leaveAccount = (message: string) => {
    setUser(null);
    clearAttempt();
    setFailedProgram(null);
    setActiveAssignment(null);
    setActiveView('practice');
    setStatus({ text: message, kind: 'info' });
  };

  const handleSignOut = async () => {
    await logoutUser().catch(() => undefined);
    leaveAccount('Signed out. You can still write and run code.');
  };

  const finishAttempt = async (note: string) => {
    const saved = activeAttempt ? await resolveAttempt(activeAttempt.id, note) : false;
    clearAttempt();
    setReflection('');
    setStatus(
      saved
        ? { text: 'Fixed. Added to your progress.', kind: 'success' }
        : { text: 'Your program works, but the server did not save it to your progress.', kind: 'error' }
    );
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const keys = keysOf(e);
      if (activeView !== 'practice' || (keys !== shortcuts.run && keys !== shortcuts.hint)) return;
      if (document.querySelector('[role="dialog"]')) return;
      e.preventDefault();
      e.stopPropagation();
      if (e.repeat) return;
      if (keys === shortcuts.run) void handleRun();
      // The same rule as the button: level 5 needs its confirmation dialog.
      else if (activeAttempt?.current_level !== 4) void handleGetNextHint();
    };
    // Before the editor sees the keys, because it has its own use for some of them.
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [activeView, activeAttempt, handleGetNextHint, handleRun, shortcuts]);

  const shownFile =
    fileName ??
    (activeAssignment
      ? `${activeAssignment.title.toLowerCase().replace(/[^a-z0-9]+/g, '_')}.${LANGUAGES[language].extension}`
      : LANGUAGES[language].fileName);

  return (
    <>
      <a href="#main-content" className="skip-to-content">Skip to main content</a>
      <Header
        themeMode={mode}
        onThemeChange={setMode}
        activeView={activeView}
        onNavigate={setActiveView}
        user={user}
        onOpenAuth={openAuth}
        onLogout={handleSignOut}
        onOpenTour={() => setTourOpen(true)}
      />

      {activeView === 'dashboard' && (
        <main id="main-content">
          {user ? (
            <StudentDashboard
              user={user}
              onPracticeCategory={handlePracticeCategory}
              onOpenAssignment={handleOpenAssignment}
              onGoToPractice={() => setActiveView('practice')}
            />
          ) : (
            !isCheckingUser && (
              <SignInGate
                title="See your progress"
                text="Sign in to see the bugs you fixed and the concepts to practise next."
                onOpenAuth={openAuth}
              />
            )
          )}
        </main>
      )}

      {activeView === 'instructor' && (
        <main id="main-content">
          {user?.role === 'instructor' ? (
            <InstructorDashboard />
          ) : (
            !isCheckingUser && (
              <SignInGate title="Instructor dashboard" text="Sign in with an instructor account to manage your classes." onOpenAuth={openAuth} />
            )
          )}
        </main>
      )}

      {activeView === 'settings' && (
        <main id="main-content">
          <SettingsPage
            user={user}
            themeMode={mode}
            onThemeChange={setMode}
            fontSize={fontSize}
            fontSizes={FONT_SIZES}
            onFontSizeChange={changeFontSize}
            onOpenAuth={openAuth}
            onHistoryDeleted={() => {
              // The open hints belonged to a deleted attempt.
              clearAttempt();
              setFailedProgram(null);
              setStatus(START);
            }}
            onAccountDeleted={() => leaveAccount('Your account is deleted. You can still write and run code.')}
          />
        </main>
      )}

      {/* Hidden instead of removed, so the program is still there when the student comes back. */}
      <main id={activeView === 'practice' ? 'main-content' : undefined} hidden={activeView !== 'practice'}>
        <h1 className="visually-hidden">Practice</h1>
        <div className="workspace" style={{ '--ladder-width': `${ladder.width}%` } as React.CSSProperties}>
          <section className="workspace-editor" aria-label="Code">
            <div className="editor-card">
            {activeAssignment && (
              <div className="brief">
                <div className="brief-head">
                  <strong>{activeAssignment.title}</strong>
                  <button type="button" className="btn btn-small" onClick={() => handleLanguageChange(language)}>
                    Close assignment
                  </button>
                </div>
                <p>{activeAssignment.description}</p>
                {activeAssignment.constraints && <p>Rules: {activeAssignment.constraints}</p>}
              </div>
            )}
            <div className="toolbar">
              <label>
                <span className="visually-hidden">Programming language</span>
                <select
                  className="select"
                  value={language}
                  disabled={Boolean(activeAssignment)}
                  onChange={(e) => handleLanguageChange(e.target.value as SupportedLanguage)}
                >
                  {LANGUAGE_IDS.map((id) => (
                    <option key={id} value={id}>{LANGUAGES[id].label}</option>
                  ))}
                </select>
              </label>
              <span className="file-name" data-language={language}><FileCode2 size={16} aria-hidden="true" /> {shownFile}</span>
              <div className="toolbar-end">
                <button type="button" className="btn btn-quiet btn-small" title="Examples" onClick={showExamples}>
                  <BookOpen size={16} /> <span className="tool-label">Examples</span>
                </button>
                <button type="button" className="btn btn-quiet btn-small" title="Open file" onClick={() => fileInputRef.current?.click()}>
                  <FolderOpen size={16} /> <span className="tool-label">Open file</span>
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".py,.java,.cpp,.cc,.cxx,.txt"
                  onChange={handleOpenFile}
                  hidden
                  aria-label="Open a program file"
                />
                <button type="button" className="btn btn-quiet btn-small" title="Save a copy" onClick={handleSaveFile} disabled={!code}>
                  <Download size={16} /> <span className="tool-label">Save</span>
                </button>
                <button type="button" className="btn btn-quiet btn-small" title="Copy the code" onClick={() => void copy(code)} disabled={!code}>
                  {copied ? <Check size={16} /> : <Copy size={16} />} <span className="tool-label">{copied ? 'Copied' : 'Copy'}</span>
                </button>
                <button type="button" className="btn btn-quiet btn-small" title={activeAssignment ? 'Reset' : 'Clear'} onClick={handleClear}>
                  <RotateCcw size={16} /> <span className="tool-label">{activeAssignment ? 'Reset' : 'Clear'}</span>
                </button>
                <div className="text-size" role="group" aria-label="Text size in the editor">
                  <button
                    type="button"
                    className="btn btn-quiet btn-small"
                    aria-label="Smaller text"
                    title="Smaller text"
                    disabled={fontSize === FONT_SIZES[0]}
                    onClick={() => changeFontSize(FONT_SIZES[FONT_SIZES.indexOf(fontSize) - 1])}
                  >
                    <AArrowDown size={18} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-quiet btn-small"
                    aria-label="Larger text"
                    title="Larger text"
                    disabled={fontSize === FONT_SIZES[FONT_SIZES.length - 1]}
                    onClick={() => changeFontSize(FONT_SIZES[FONT_SIZES.indexOf(fontSize) + 1])}
                  >
                    <AArrowUp size={18} />
                  </button>
                </div>
                <button
                  id="run-code-button"
                  type="button"
                  className="btn btn-primary btn-run"
                  onClick={() => void handleRun()}
                  disabled={isRunning}
                  title={shortcuts.run}
                >
                  <Play size={16} fill="currentColor" /> {isRunning ? 'Running' : 'Run'}
                </button>
              </div>
            </div>

            <div className="editor-area">
              <CodeEditor
                code={code}
                onChange={setCode}
                resolvedTheme={resolvedTheme}
                language={language}
                highlight={highlight}
                fontSize={fontSize}
                onReady={() => setIsEditorReady(true)}
              />
              {!code && (
                <div className="editor-empty">
                  <Code2 size={28} aria-hidden="true" />
                  <strong>{isEditorReady ? 'Write or paste your code here' : 'Loading the editor...'}</strong>
                  <p>Or start with a program that has a mistake to find.</p>
                  <div className="row">
                    <button type="button" className="btn btn-small" onClick={showExamples}><BookOpen size={16} /> Choose an example</button>
                    <button type="button" className="btn btn-small" onClick={() => fileInputRef.current?.click()}><FolderOpen size={16} /> Open a file</button>
                  </div>
                </div>
              )}
              </div>
              <div className="status-bar">
                <div className="status" data-kind={status.kind} role="status">
                  {status.kind === 'busy' && <LoaderCircle size={14} className="spin" />}
                  {status.kind === 'success' && <CircleCheck size={14} />}
                  {status.kind === 'error' && <CircleAlert size={14} />}
                  <span>{status.text}</span>
                  {undo && <button type="button" className="link-btn" onClick={handleUndo}>Undo</button>}
                </div>
                <span className="status-tip"><kbd>{shortcuts.run}</kbd> to run</span>
              </div>
            </div>
            <OutputConsole
              result={runResult}
              onClear={() => setRunResult(null)}
              isRunning={isRunning}
              stdinValue={stdinText}
              onStdinChange={setStdinText}
              live={liveScreen && { ...liveScreen, onAnswer: answerLive, onEndInput: endLiveInput, onStop: stopLive }}
              expectedValue={expectedText}
              onExpectedChange={setExpectedText}
            />
          </section>

          <PanelDivider width={ladder.width} onResize={ladder.resize} />

          <div className="workspace-side">
            <HintLadderPanel
              isExpanded={ladder.isExpanded}
              onToggleExpanded={ladder.toggleExpanded}
              isSignedIn={Boolean(user) || isCheckingUser}
              hasProblem={Boolean(failedProgram)}
              unlockedHints={hints}
              currentLevel={activeAttempt?.current_level ?? 0}
              maxLevelAllowed={activeAttempt?.max_level_allowed ?? activeAssignment?.max_level_allowed ?? 5}
              hasActiveAttempt={Boolean(activeAttempt)}
              isLoadingHint={isLoadingHint}
              waitsForAnswer={Boolean(liveScreen?.waiting)}
              onStopProgram={stopLive}
              onGetNextHint={() => void handleGetNextHint()}
              onGetWholeProgram={() => void handleGetWholeProgram()}
              onOpenAuth={(authMode) => openAuth(authMode, failedProgram ? 'Your code stays in the editor while you sign in.' : null)}
              onSelectLine={(line) => setHighlight({ line, focus: true })}
              onApplySolution={(fixed) => {
                setUndo(current());
                setCode(fixed);
                setHighlight(null);
                setStatus({ text: 'The solution is in the editor. Run it to check.', kind: 'info' });
              }}
              onFeedback={(hintId, helpful) => void sendHintFeedback(hintId, helpful)}
            />
          </div>
        </div>
        <PracticeGuide language={language} onOpenExample={handleOpenExample} onOpenTour={() => setTourOpen(true)} />
      </main>

      {auth && (
        <AuthModal
          initialMode={auth.mode}
          reason={auth.reason}
          onClose={() => setAuth(null)}
          onAuthenticated={handleAuthenticated}
        />
      )}

      {tourOpen && <OnboardingTour onClose={closeTour} />}

      {showReflection && (
        <Dialog title={expectedText.trim() ? 'Your program works' : 'Your program runs without errors'} onClose={() => setShowReflection(false)}>
          <p>Writing down what went wrong helps you spot it next time. This is optional.</p>
          <div className="field" style={{ marginTop: 'var(--space-4)' }}>
            <label htmlFor="reflection">What was the bug, and why did it happen?</label>
            <textarea id="reflection" rows={3} data-autofocus value={reflection} onChange={(e) => setReflection(e.target.value)} />
          </div>
          <div className="dialog-actions">
            <button type="button" className="btn" onClick={() => void finishAttempt('')}>Skip</button>
            <button type="button" className="btn btn-primary" onClick={() => void finishAttempt(reflection)}>Save</button>
          </div>
        </Dialog>
      )}
    </>
  );
};

export default App;
