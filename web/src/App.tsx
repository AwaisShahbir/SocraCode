import React, { useState, useCallback, useEffect, useRef } from 'react';
import { Play, RotateCcw, AlertTriangle, CheckCircle2, Send, Upload, Terminal, BookOpen, ShieldCheck, X } from 'lucide-react';
import { useTheme } from './lib/theme';
import { detectLanguageMismatch } from './lib/languageDetect';
import { describeEnvironmentProblem, sameOutput } from './lib/runChecks';
import { Header, type AppView } from './components/Header';
import { CodeEditor } from './features/editor/CodeEditor';
import { OutputConsole } from './features/output/OutputConsole';
import { HintLadderPanel } from './features/ladder/HintLadderPanel';
import { AuthModal } from './features/auth/AuthModal';
import { OnboardingTour } from './features/auth/OnboardingTour';
import { StudentDashboard } from './features/dashboard/StudentDashboard';
import { InstructorDashboard } from './features/instructor/InstructorDashboard';
import {
  executeRun,
  createAttempt,
  updateAttemptCode,
  requestNextHint,
  resolveAttempt,
  sendHintFeedback,
  fetchCurrentUser,
  logoutUser,
} from './lib/api';
import type {
  Assignment,
  Attempt,
  RunResult,
  UnlockedHint,
  SupportedLanguage,
  User,
} from './types/runner';

const DEFAULT_FILENAMES: Record<SupportedLanguage, string> = {
  python: 'main.py',
  java: 'Solution.java',
  cpp: 'main.cpp',
};

interface SessionLogEntry {
  id: string;
  language: SupportedLanguage;
  fileName: string;
  outcome: 'passed' | 'error';
  category?: string;
  timestamp: string;
}

export const App: React.FC = () => {
  const { mode, setMode, resolvedTheme } = useTheme();
  const [activeView, setActiveView] = useState<AppView>('practice');
  const [user, setUser] = useState<User | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<'login' | 'register'>('login');
  const [tourOpen, setTourOpen] = useState<boolean>(() => {
    try {
      return localStorage.getItem('socracode_tour_seen') !== '1';
    } catch {
      return false;
    }
  });

  const [language, setLanguage] = useState<SupportedLanguage>('python');
  const [activeAssignment, setActiveAssignment] = useState<Assignment | null>(null);
  const [openedFileName, setOpenedFileName] = useState<string | null>(null);
  const [code, setCode] = useState<string>('');
  const [stdinText, setStdinText] = useState<string>('');
  const [expectedText, setExpectedText] = useState<string>('');
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string>('Write, paste, or open a file, then click Run.');
  const [sessionHistory, setSessionHistory] = useState<SessionLogEntry[]>([]);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Attempt & Hint State
  const [activeAttempt, setActiveAttempt] = useState<Attempt | null>(null);
  // The exact program (code, input, expected output) that the current attempt was analysed for.
  const [analysedProgram, setAnalysedProgram] = useState<string>('');
  const [unlockedHints, setUnlockedHints] = useState<UnlockedHint[]>([]);
  const [isLoadingHint, setIsLoadingHint] = useState<boolean>(false);
  const [highlightedLine, setHighlightedLine] = useState<number | null>(null);

  // Reflection Dialog State
  const [showReflectionBox, setShowReflectionBox] = useState<boolean>(false);
  const [reflectionText, setReflectionText] = useState<string>('');
  const [isResolved, setIsResolved] = useState<boolean>(false);

  useEffect(() => {
    void fetchCurrentUser()
      .then((u) => {
        if (u) setUser(u);
      })
      .catch(() => undefined);
  }, []);

  const closeTour = () => {
    setTourOpen(false);
    try {
      localStorage.setItem('socracode_tour_seen', '1');
    } catch {
      // ignore
    }
  };

  const resetAttemptState = () => {
    setRunResult(null);
    setActiveAttempt(null);
    setAnalysedProgram('');
    setUnlockedHints([]);
    setHighlightedLine(null);
    setShowReflectionBox(false);
    setIsResolved(false);
  };

  const handleLanguageChange = (newLang: SupportedLanguage) => {
    setActiveAssignment(null);
    setOpenedFileName(null);
    setLanguage(newLang);
    setCode('');
    resetAttemptState();
    setStatusMessage(`Switched to ${newLang.toUpperCase()}. Write, paste, or open a file, then click Run.`);
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    const lowerName = file.name.toLowerCase();
    let detectedLang: SupportedLanguage = language;
    if (lowerName.endsWith('.py')) detectedLang = 'python';
    else if (lowerName.endsWith('.java')) detectedLang = 'java';
    else if (lowerName.endsWith('.cpp') || lowerName.endsWith('.cc') || lowerName.endsWith('.cxx')) {
      detectedLang = 'cpp';
    }
    setActiveAssignment(null);
    setLanguage(detectedLang);
    setOpenedFileName(file.name);
    setCode(text);
    resetAttemptState();
    setStatusMessage(`Loaded ${file.name}. Click Run Code to test it in the sandbox.`);
    event.target.value = '';
  };

  const handlePracticeCategory = (category: string) => {
    const label = category.replace(/_/g, ' ');
    setActiveAssignment(null);
    setOpenedFileName(null);
    resetAttemptState();
    setActiveView('practice');
    setStatusMessage(`Free practice (${language.toUpperCase()}): write or open code related to ${label}.`);
  };

  const handleOpenAssignment = (assignment: Assignment) => {
    setActiveAssignment(assignment);
    setOpenedFileName(null);
    setLanguage(assignment.language);
    setCode(assignment.starter_code || '');
    resetAttemptState();
    setActiveView('practice');
    setStatusMessage(`Opened assignment: ${assignment.title}`);
  };

  const currentFileName = activeAssignment
    ? `${activeAssignment.title.toLowerCase().replace(/[^a-z0-9]+/g, '_')}.${language === 'cpp' ? 'cpp' : language === 'java' ? 'java' : 'py'}`
    : openedFileName || DEFAULT_FILENAMES[language];

  /**
   * Run the program that is in the editor right now and analyse it when it fails.
   * Returns the attempt to give hints for, or null when there is nothing to hint at.
   */
  const handleRun = useCallback(async (): Promise<Attempt | null> => {
    if (isRunning) return null;
    if (!code.trim()) {
      setStatusMessage('Write, paste, or open a file before running.');
      return null;
    }

    const detectedMismatch = !activeAssignment ? detectLanguageMismatch(code, language) : null;
    const effectiveLanguage: SupportedLanguage = detectedMismatch ?? language;
    const effectiveFileName = detectedMismatch
      ? DEFAULT_FILENAMES[detectedMismatch]
      : currentFileName;

    if (detectedMismatch) {
      setLanguage(detectedMismatch);
      setOpenedFileName(null);
      resetAttemptState();
    }

    setIsRunning(true);
    setStatusMessage(
      detectedMismatch
        ? `Detected ${detectedMismatch.toUpperCase()} code — switched from ${language.toUpperCase()} and running...`
        : 'Running in isolated sandbox...'
    );
    setHighlightedLine(null);

    try {
      const result = await executeRun({
        language: effectiveLanguage,
        code,
        stdin: stdinText ? stdinText : null,
      });
      setRunResult(result);

      const environmentProblem = describeEnvironmentProblem(result, stdinText);
      if (environmentProblem) {
        setStatusMessage(environmentProblem);
        return null;
      }

      const ranCleanly = result.exit_code === 0 && !result.timed_out;
      const wantsCheck = effectiveLanguage === 'python' && Boolean(expectedText.trim());
      const wrongOutput = ranCleanly && wantsCheck && !sameOutput(result.stdout, expectedText);
      const hasError = !ranCleanly || wrongOutput;
      const timeLabel = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

      if (hasError) {
        setStatusMessage(
          wrongOutput ? 'The output is not what you expected. Analysing your code...' : 'Bug encountered. Analysing your code...'
        );
        const program = {
          language: effectiveLanguage,
          source: 'web',
          code,
          error_text: wrongOutput ? result.stdout : result.stderr || 'Execution failed',
          timed_out: result.timed_out,
          assignment_id: activeAssignment?.id ?? null,
          stdin: stdinText || null,
          expected_output: wrongOutput ? expectedText : null,
        };
        // Editing the code keeps the hint level as long as it is still the same mistake.
        const previous = activeAttempt && !isResolved && !detectedMismatch ? activeAttempt : null;
        const attempt = previous
          ? (await updateAttemptCode(previous.id, program)) ?? (await createAttempt(program))
          : await createAttempt(program);

        setSessionHistory((prev) => [
          {
            id: attempt?.id || `run-${Date.now()}`,
            language: effectiveLanguage,
            fileName: effectiveFileName,
            outcome: 'error',
            category: attempt?.category,
            timestamp: timeLabel,
          },
          ...prev.slice(0, 7),
        ]);

        if (attempt) {
          const sameMistake = attempt.id === previous?.id;
          setActiveAttempt(attempt);
          setAnalysedProgram(JSON.stringify([code, stdinText, expectedText]));
          setIsResolved(false);
          setShowReflectionBox(false);
          if (!sameMistake) setUnlockedHints([]);
          setStatusMessage(
            sameMistake
              ? 'Same mistake as before. Your next hint uses your current code.'
              : detectedMismatch
              ? `Switched to ${effectiveLanguage.toUpperCase()}. Diagnostic complete — Hint Ladder unlocked (Click "Get Hint").`
              : 'Diagnostic complete. Hint Ladder unlocked (Click "Get Hint")'
          );
          return attempt;
        }
        setStatusMessage('Run completed with error.');
      } else {
        setSessionHistory((prev) => [
          {
            id: `run-${Date.now()}`,
            language: effectiveLanguage,
            fileName: effectiveFileName,
            outcome: 'passed',
            timestamp: timeLabel,
          },
          ...prev.slice(0, 7),
        ]);
        setStatusMessage(
          detectedMismatch
            ? `Switched to ${effectiveLanguage.toUpperCase()}. Execution finished cleanly! (Exit 0)`
            : 'Execution finished cleanly! (Exit 0)'
        );
        if (activeAttempt && !isResolved && !detectedMismatch) {
          setShowReflectionBox(true);
        }
      }
    } catch {
      setStatusMessage('Network error: failed to communicate with sandbox');
    } finally {
      setIsRunning(false);
    }
    return null;
  }, [code, stdinText, expectedText, isRunning, activeAttempt, isResolved, language, activeAssignment, currentFileName]);

  const handleGetNextHint = useCallback(async () => {
    if (!activeAttempt || isLoadingHint || isRunning) return;

    setIsLoadingHint(true);
    try {
      let attempt = activeAttempt;
      if (JSON.stringify([code, stdinText, expectedText]) !== analysedProgram) {
        // The editor changed since the last analysis: look at the current code before hinting.
        const refreshed = await handleRun();
        if (!refreshed) return;
        attempt = refreshed;
        // After an edit, never open the full solution without the student confirming it again.
        if (attempt.id !== activeAttempt.id && activeAttempt.current_level >= 4) return;
      }
      if (attempt.current_level >= attempt.max_level_allowed) return;
      const hint = await requestNextHint(attempt.id);
      if (hint) {
        setUnlockedHints((prev) => [...prev, hint]);
        setActiveAttempt((prev) => (prev ? { ...prev, current_level: hint.level } : null));

        if (hint.level === 3) {
          const match = hint.text.match(/line\s+(\d+)/i);
          if (match) {
            setHighlightedLine(Number.parseInt(match[1], 10));
          }
        }
      }
    } catch {
      alert('Unable to fetch next hint from server.');
    } finally {
      setIsLoadingHint(false);
    }
  }, [activeAttempt, isLoadingHint, isRunning, code, stdinText, expectedText, analysedProgram, handleRun]);

  const handleFeedback = async (hintId: string, helpful: boolean) => {
    await sendHintFeedback(hintId, helpful);
  };

  const handleResolveSubmit = async () => {
    if (activeAttempt) {
      await resolveAttempt(activeAttempt.id, reflectionText);
    }
    setIsResolved(true);
    setShowReflectionBox(false);
    setActiveAttempt(null);
    setUnlockedHints([]);
    setStatusMessage('Bug fixed! Learning history recorded.');
  };

  const handleReset = () => {
    if (activeAssignment) {
      setCode(activeAssignment.starter_code || '');
      setStatusMessage('Reset to assignment starter code');
    } else {
      setOpenedFileName(null);
      setCode('');
      setStatusMessage('Editor cleared. Write, paste, or open a file.');
    }
    resetAttemptState();
  };

  // Keyboard shortcut Ctrl/Cmd + Shift + H to request next hint
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && (e.key === 'H' || e.key === 'h')) {
        e.preventDefault();
        handleGetNextHint();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleGetNextHint]);

  const hasFailingRun = Boolean(
    runResult && (runResult.exit_code !== 0 || runResult.timed_out || Boolean(runResult.stderr))
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', width: '100%' }}>
      <a href="#main-content" className="skip-to-content">
        Skip to main content
      </a>

      {/* Top Navigation Header with Multi-Language, Auth & Theme controls */}
      <Header
        themeMode={mode}
        onThemeChange={setMode}
        language={language}
        onLanguageChange={handleLanguageChange}
        activeView={activeView}
        onNavigate={setActiveView}
        user={user}
        activeAssignmentTitle={activeAssignment?.title || null}
        onOpenAuth={(m) => {
          setAuthModalMode(m);
          setAuthModalOpen(true);
        }}
        onLogout={async () => {
          await logoutUser();
          setUser(null);
          if (activeView === 'instructor') setActiveView('practice');
        }}
        onOpenTour={() => setTourOpen(true)}
      />

      {activeView === 'dashboard' ? (
        <main id="main-content" style={{ flex: 1, minHeight: 0, overflowY: 'auto', backgroundColor: 'var(--color-bg)' }}>
          <StudentDashboard
            user={user}
            onPracticeCategory={handlePracticeCategory}
            onOpenAssignment={handleOpenAssignment}
            onGoToPractice={() => setActiveView('practice')}
            onOpenAuth={(m) => {
              setAuthModalMode(m);
              setAuthModalOpen(true);
            }}
          />
        </main>
      ) : activeView === 'instructor' ? (
        <main id="main-content" style={{ flex: 1, minHeight: 0, overflowY: 'auto', backgroundColor: 'var(--color-bg)' }}>
          <InstructorDashboard
            user={user}
            onOpenAuth={(m) => {
              setAuthModalMode(m);
              setAuthModalOpen(true);
            }}
          />
        </main>
      ) : (
        <main id="main-content" style={{ display: 'flex', flexDirection: 'column', flex: 1 }}>
        {/* Primary Practice Workbench (60/40 Split, stacks below 900px) */}
        <div className="workspace-grid">
          {/* Left Column: Assignment Banner (if active) + Code Editor & Action Dock */}
          <section
            aria-label="Code Editor Area"
            style={{
              display: 'flex',
              flexDirection: 'column',
              height: '100%',
              minHeight: 0,
              overflow: 'hidden',
            }}
          >
            {activeAssignment && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '12px',
                  padding: '8px 14px',
                  backgroundColor: 'rgba(99, 102, 241, 0.1)',
                  borderBottom: '1px solid rgba(99, 102, 241, 0.25)',
                  borderRight: '1px solid var(--color-border)',
                  fontSize: '12.5px',
                }}
              >
                <div>
                  <strong>{activeAssignment.title}</strong>
                  <span style={{ color: 'var(--color-text-muted)', marginLeft: '8px' }}>
                    {activeAssignment.description}
                    {activeAssignment.constraints ? ` • Constraints: ${activeAssignment.constraints}` : ''}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setActiveAssignment(null);
                    handleLanguageChange(language);
                  }}
                  title="Return to Free Practice"
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '4px',
                    padding: '4px 8px',
                    borderRadius: 'var(--radius-control)',
                    border: '1px solid var(--color-border)',
                    backgroundColor: 'var(--color-surface)',
                    color: 'var(--color-text-muted)',
                    fontSize: '11.5px',
                    fontWeight: 600,
                    flexShrink: 0,
                  }}
                >
                  <X size={12} />
                  <span>Free Practice</span>
                </button>
              </div>
            )}

            {/* Editor Container */}
            <div style={{ flex: 1, minHeight: 0 }}>
              <CodeEditor
                code={code}
                onChange={setCode}
                resolvedTheme={resolvedTheme}
                language={language}
                fileName={currentFileName}
                onRunShortcut={handleRun}
                isRunning={isRunning}
                highlightedLine={highlightedLine}
              />
            </div>

          {/* Action Dock */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '8px',
              padding: '8px var(--space-4)',
              backgroundColor: 'var(--color-surface)',
              borderTop: '1px solid var(--color-border)',
              borderRight: '1px solid var(--color-border)',
              minHeight: '56px',
              flexShrink: 0,
            }}
          >
            {/* Run, Clear & Open File Controls */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
              <button
                id="run-code-button"
                type="button"
                onClick={handleRun}
                disabled={isRunning}
                title="Execute program in sandbox (Ctrl+Enter)"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '8px',
                  minHeight: '38px',
                  padding: '0 16px',
                  backgroundColor: 'var(--color-accent)',
                  color: 'var(--color-on-accent)',
                  border: 'none',
                  borderRadius: 'var(--radius-control)',
                  fontWeight: 600,
                  fontSize: '13.5px',
                  opacity: isRunning ? 0.75 : 1,
                  cursor: isRunning ? 'wait' : 'pointer',
                  transition: 'background-color var(--transition-fast)',
                }}
              >
                <Play size={15} fill="currentColor" />
                <span>{isRunning ? 'Running...' : 'Run Code'}</span>
                <span
                  style={{
                    fontSize: '10px',
                    padding: '2px 5px',
                    background: 'rgba(255, 255, 255, 0.2)',
                    borderRadius: '4px',
                    fontWeight: 700,
                    marginLeft: '2px',
                  }}
                >
                  Ctrl ↵
                </span>
              </button>

              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                title="Open a local .py, .java, or .cpp file"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  minHeight: '38px',
                  padding: '0 12px',
                  backgroundColor: 'var(--color-surface-raised)',
                  color: 'var(--color-text)',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-control)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <Upload size={14} />
                <span>Open File</span>
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".py,.java,.cpp,.cc,.cxx,.txt"
                onChange={handleFileUpload}
                style={{ display: 'none' }}
                aria-label="Open source code file"
              />

              <button
                type="button"
                onClick={handleReset}
                title={activeAssignment ? 'Reset to assignment starter code' : 'Clear editor'}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  minHeight: '38px',
                  padding: '0 12px',
                  backgroundColor: 'var(--color-surface-raised)',
                  color: 'var(--color-text-muted)',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-control)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <RotateCcw size={14} />
                <span>{activeAssignment ? 'Reset' : 'Clear'}</span>
              </button>
            </div>

            {/* Status Live Chip */}
            <div
              aria-live="polite"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                fontSize: '12px',
                fontWeight: 600,
                padding: '4px 10px',
                borderRadius: 'var(--radius-pill)',
                backgroundColor: hasFailingRun
                  ? 'rgba(239, 68, 68, 0.1)'
                  : 'var(--color-surface-raised)',
                border: hasFailingRun
                  ? '1px solid rgba(239, 68, 68, 0.3)'
                  : '1px solid var(--color-border)',
                color: hasFailingRun ? 'var(--color-danger)' : 'var(--color-text-muted)',
              }}
            >
              {hasFailingRun ? (
                <AlertTriangle size={13} color="var(--color-danger)" />
              ) : (
                <CheckCircle2 size={13} color="var(--color-success)" />
              )}
              <span>{statusMessage}</span>
            </div>
          </div>
        </section>

        {/* Right Column: Full-Height Output Console */}
        <section
          aria-label="Output Console Panel"
          style={{
            height: '100%',
            minHeight: 0,
            overflow: 'hidden',
          }}
        >
          <OutputConsole
            result={runResult}
            isRunning={isRunning}
            stdinValue={stdinText}
            onStdinChange={setStdinText}
            expectedValue={language === 'python' ? expectedText : undefined}
            onExpectedChange={setExpectedText}
            onClear={() => setRunResult(null)}
          />
        </section>
        </div>

        {/* Below-the-Fold Dedicated Socratic Hint Ladder + Learning Context (Scrollable) */}
        <section
          id="hint-ladder-section"
          aria-label="Socratic Hint Ladder and Learning Context"
          className="below-fold-section"
        >
          <div className="ladder-section-card">
            <HintLadderPanel
              unlockedHints={unlockedHints}
              currentLevel={activeAttempt ? activeAttempt.current_level : 0}
              maxLevelAllowed={activeAttempt ? activeAttempt.max_level_allowed : (activeAssignment ? activeAssignment.max_level_allowed : 5)}
              hasActiveAttempt={Boolean(activeAttempt)}
              isLoadingHint={isLoadingHint}
              onGetNextHint={handleGetNextHint}
              onSelectLine={(line) => {
                setHighlightedLine(line);
                window.scrollTo({ top: 0, behavior: 'smooth' });
              }}
              onApplySolution={(fixedCode) => {
                setCode(fixedCode);
                window.scrollTo({ top: 0, behavior: 'smooth' });
              }}
              onFeedback={handleFeedback}
            />
          </div>

          <div className="context-cards-stack">
          <article className="info-card">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <BookOpen size={16} color="var(--color-accent)" />
              <h2 style={{ fontSize: '15px', fontWeight: 700, margin: 0 }}>
                {activeAssignment ? 'Assignment Brief' : 'Diagnostic & Concept Focus'}
              </h2>
            </div>
            {activeAssignment ? (
              <div style={{ fontSize: '13.5px', color: 'var(--color-text-muted)', lineHeight: 1.55 }}>
                <p style={{ color: 'var(--color-text)', fontWeight: 600, marginBottom: '4px' }}>
                  {activeAssignment.title}
                </p>
                <p>{activeAssignment.description}</p>
                {activeAssignment.constraints && (
                  <p style={{ marginTop: '6px' }}>
                    <strong>Constraints:</strong> {activeAssignment.constraints}
                  </p>
                )}
              </div>
            ) : activeAttempt ? (
              <div style={{ fontSize: '13.5px', color: 'var(--color-text-muted)', lineHeight: 1.55 }}>
                <p style={{ color: 'var(--color-text)', fontWeight: 600, marginBottom: '4px' }}>
                  {activeAttempt.category.replace(/_/g, ' ')} — {activeAttempt.concept.replace(/_/g, ' ')}
                </p>
                <p>
                  Hint Ladder level {activeAttempt.current_level} of {activeAttempt.max_level_allowed} unlocked.
                  Use each level to narrow down the cause before revealing Level 5.
                </p>
              </div>
            ) : (
              <p style={{ fontSize: '13.5px', color: 'var(--color-text-muted)', lineHeight: 1.55 }}>
                Write, paste, or open a Python, Java, or C++ program above and click <strong>Run Code</strong>.
                When an error occurs, SocraCode diagnoses the bug category and unlocks graded hints without giving away the fix upfront.
              </p>
            )}
          </article>

          <article className="info-card">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Terminal size={16} color="var(--color-accent)" />
                <h2 style={{ fontSize: '15px', fontWeight: 700, margin: 0 }}>Session Practice Log</h2>
              </div>
              <button
                type="button"
                onClick={() => setActiveView('dashboard')}
                style={{
                  background: 'none',
                  border: 'none',
                  color: 'var(--color-accent)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  textDecoration: 'underline',
                  padding: 0,
                }}
              >
                My Progress
              </button>
            </div>
            {sessionHistory.length === 0 ? (
              <p style={{ fontSize: '13.5px', color: 'var(--color-text-muted)', lineHeight: 1.55 }}>
                No runs in this session yet. Your recent runs and resolved bugs will appear here.
              </p>
            ) : (
              <ul style={{ listStyle: 'none', display: 'flex', flexDirection: 'column', gap: '6px', margin: 0, padding: 0 }}>
                {sessionHistory.slice(0, 4).map((entry) => (
                  <li
                    key={entry.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: '8px',
                      padding: '6px 10px',
                      borderRadius: 'var(--radius-control)',
                      backgroundColor: 'var(--color-surface-raised)',
                      border: '1px solid var(--color-border-subtle)',
                      fontSize: '12.5px',
                    }}
                  >
                    <span style={{ fontWeight: 600, color: 'var(--color-text)' }}>
                      {entry.fileName} ({entry.language.toUpperCase()})
                    </span>
                    <span
                      style={{
                        color: entry.outcome === 'passed' ? 'var(--color-success)' : 'var(--color-danger)',
                        fontWeight: 600,
                      }}
                    >
                      {entry.outcome === 'passed' ? 'Passed' : entry.category ? entry.category.replace(/_/g, ' ') : 'Error'} · {entry.timestamp}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </article>

          <article className="info-card">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <ShieldCheck size={16} color="var(--color-accent)" />
              <h2 style={{ fontSize: '15px', fontWeight: 700, margin: 0 }}>Shortcuts &amp; Sandbox</h2>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '13px', color: 'var(--color-text-muted)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>Run code in sandbox</span>
                <span className="kbd-key">Ctrl + Enter</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>Unlock next hint</span>
                <span className="kbd-key">Ctrl + Shift + H</span>
              </div>
              <p style={{ marginTop: '4px', lineHeight: 1.5 }}>
                Supports Python 3, Java (OpenJDK), and C++17 with a 5-second execution limit and optional Stdin input.
              </p>
            </div>
          </article>
          </div>
        </section>
      </main>
      )}

      {authModalOpen && (
        <AuthModal
          isOpen={authModalOpen}
          initialMode={authModalMode}
          onClose={() => setAuthModalOpen(false)}
          onAuthenticated={(loggedInUser) => {
            setUser(loggedInUser);
            if (loggedInUser.role === 'instructor') {
              setActiveView('instructor');
            }
          }}
        />
      )}

      <OnboardingTour isOpen={tourOpen} onClose={closeTour} />

      {/* Gamified Celebration Reflection Modal on Fix */}
      {showReflectionBox && (
        <div
          role="dialog"
          aria-labelledby="reflection-title"
          style={{
            position: 'fixed',
            inset: 0,
            backgroundColor: 'rgba(0, 0, 0, 0.75)',
            backdropFilter: 'blur(16px)',
            WebkitBackdropFilter: 'blur(16px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 100,
            padding: 'var(--space-4)',
          }}
        >
          <div
            style={{
              backgroundColor: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-container)',
              padding: '28px',
              maxWidth: '500px',
              width: '100%',
              boxShadow: 'var(--shadow-floating)',
            }}
          >
            {/* Header with Trophy & XP */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    width: '36px',
                    height: '36px',
                    borderRadius: 'var(--radius-control)',
                    backgroundColor: 'var(--color-surface-raised)',
                    border: '1px solid var(--color-border)',
                    color: 'var(--color-success)',
                  }}
                >
                  <CheckCircle2 size={18} />
                </div>
                <div>
                  <h3 id="reflection-title" style={{ fontSize: '17px', fontWeight: 700, margin: 0 }}>
                    Attempt Resolved
                  </h3>
                  <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
                    Program passed with Exit 0
                  </div>
                </div>
              </div>
            </div>

            <p style={{ fontSize: '13px', color: 'var(--color-text-muted)', lineHeight: '1.6', marginTop: '10px' }}>
              Reflecting on what went wrong solidifies debugging memory and prevents repeat mistakes. What was the underlying root cause?
            </p>

            <textarea
              value={reflectionText}
              onChange={(e) => setReflectionText(e.target.value)}
              placeholder="e.g., I missed the colon at the end of the if statement line..."
              rows={3}
              style={{
                width: '100%',
                marginTop: '12px',
                padding: '12px',
                backgroundColor: 'var(--color-code-bg)',
                color: 'var(--color-text)',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-control)',
                fontFamily: 'inherit',
                fontSize: '13px',
                resize: 'none',
              }}
            />

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
              <button
                type="button"
                onClick={() => setShowReflectionBox(false)}
                style={{
                  padding: '8px 16px',
                  backgroundColor: 'transparent',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-control)',
                  color: 'var(--color-text-muted)',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                Skip
              </button>

              <button
                type="button"
                onClick={handleResolveSubmit}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '8px 18px',
                  backgroundColor: 'var(--color-accent)',
                  color: 'var(--color-on-accent)',
                  border: 'none',
                  borderRadius: 'var(--radius-control)',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <Send size={13} />
                <span>Save to Learning Log</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default App;
