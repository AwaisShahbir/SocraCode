import React, { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, ChevronRight, Copy, LoaderCircle, Lock, Maximize2, Minimize2, ThumbsDown, ThumbsUp } from 'lucide-react';
import { Dialog } from '../../components/Dialog';
import { useCopy } from '../../lib/useCopy';
import { useShortcuts } from '../../lib/shortcuts';
import type { UnlockedHint } from '../../types/runner';

interface HintLadderPanelProps {
  isExpanded: boolean;
  onToggleExpanded: () => void;
  /** Hints need an account. */
  isSignedIn: boolean;
  /** The last run went wrong, so there is something to help with. */
  hasProblem: boolean;
  unlockedHints: UnlockedHint[];
  currentLevel: number;
  maxLevelAllowed: number;
  hasActiveAttempt: boolean;
  isLoadingHint: boolean;
  /** The program is running and has asked the student something. */
  waitsForAnswer?: boolean;
  onStopProgram?: () => void;
  onGetNextHint: () => void;
  /** Asks for every mistake corrected at once. Only offered after level 5. */
  onGetWholeProgram?: () => void;
  onOpenAuth: (mode: 'login' | 'register') => void;
  onSelectLine?: (line: number) => void;
  onApplySolution?: (code: string) => void;
  onFeedback: (hintId: string, helpful: boolean) => void;
}

const LEVELS = [
  { level: 1, title: 'Guiding question', about: 'A question that points your attention to the right part of the program.' },
  { level: 2, title: 'Concept', about: 'The idea behind the mistake, explained in a few sentences.' },
  { level: 3, title: 'Location', about: 'The line to look at, marked in your code.' },
  { level: 4, title: 'Similar example', about: 'A small program with the same kind of mistake, and how it was corrected.' },
  { level: 5, title: 'Full solution', about: 'This mistake corrected in your program, with what changed and why it works.' },
];

/** The first line that an explanation talks about. */
const firstLine = (text?: string | null) => Number(text?.match(/\bline (\d+)/i)?.[1] ?? 1);

const CodeBlock: React.FC<{ code: string; onApply?: (code: string) => void; showLine?: number }> = ({ code, onApply, showLine = 1 }) => {
  const { copied, copy } = useCopy();
  // A long program opens at the corrected line instead of its first one.
  const blockRef = useRef<HTMLPreElement | null>(null);
  useEffect(() => {
    const block = blockRef.current;
    if (block) block.scrollTop = Math.max(0, showLine - 4) * (parseFloat(getComputedStyle(block).lineHeight) || 0);
  }, [code, showLine]);
  return (
    <div>
      <pre ref={blockRef} className="code-block" tabIndex={0}><code>{code}</code></pre>
      <div className="row" style={{ marginTop: 'var(--space-2)' }}>
        {onApply && (
          <button type="button" className="btn btn-small" onClick={() => onApply(code)}>Use this code in the editor</button>
        )}
        <button type="button" className="btn btn-quiet btn-small" onClick={() => void copy(code)}>
          {copied ? <Check size={16} /> : <Copy size={16} />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  );
};

/** Hint text marks code with `backticks`: show those parts as code. */
const WithCode: React.FC<{ text: string }> = ({ text }) =>
  text.split(/`([^`\n]+)`/).map((part, index) => (index % 2 ? <code key={index} className="inline-code">{part}</code> : part));

/** The body of one opened hint. Shows only what this level has. */
const HintBody: React.FC<{
  hint: UnlockedHint;
  onSelectLine?: (line: number) => void;
  onApplySolution?: (code: string) => void;
}> = ({ hint, onSelectLine, onApplySolution }) => {
  const line = hint.level === 3 ? hint.text.match(/line\s+(\d+)/i)?.[1] : undefined;
  // It appears below the first solution, which can be out of view.
  const wholeRef = useRef<HTMLHeadingElement | null>(null);
  useEffect(() => {
    // Scrolls inside the ladder only, so that the page itself stays where it is.
    const heading = wholeRef.current;
    const list = heading?.closest('.ladder-scroll');
    if (heading && list) list.scrollTop += heading.getBoundingClientRect().top - list.getBoundingClientRect().top - 16;
  }, [hint.whole_program]);

  if (hint.level < 5) {
    return (
      <>
        <p className="hint-text"><WithCode text={hint.text} /></p>
        {line && onSelectLine && (
          <button type="button" className="btn btn-small" onClick={() => onSelectLine(Number(line))}>Show line {line} in the editor</button>
        )}
        {hint.example_code && <CodeBlock code={hint.example_code} />}
        {hint.explanation && <p className="hint-detail" style={{ marginTop: 'var(--space-3)' }}><WithCode text={hint.explanation} /></p>}
      </>
    );
  }
  return (
    <>
      {hint.solution_code ? (
        <>
          <h4 className="hint-heading">{hint.more_problems ? 'Your program with this mistake corrected' : 'Corrected program'}</h4>
          <CodeBlock code={hint.solution_code} onApply={onApplySolution} showLine={firstLine(hint.explanation)} />
          {hint.explanation && <p className="hint-detail" style={{ marginTop: 'var(--space-3)' }}><WithCode text={hint.explanation} /></p>}
        </>
      ) : (
        <p className="hint-text"><WithCode text={hint.explanation || hint.text} /></p>
      )}
      {hint.whole_program && (
        <>
          <h4 ref={wholeRef} className="hint-heading">Whole program corrected</h4>
          <CodeBlock code={hint.whole_program.solution_code} onApply={onApplySolution} showLine={firstLine(hint.whole_program.explanation)} />
          <p className="hint-detail" style={{ marginTop: 'var(--space-3)' }}><WithCode text={hint.whole_program.explanation} /></p>
        </>
      )}
      {hint.teacher_solution_code && (
        <>
          <h4 className="hint-heading">Your instructor's solution</h4>
          <CodeBlock code={hint.teacher_solution_code} onApply={onApplySolution} />
        </>
      )}
    </>
  );
};

export const HintLadderPanel: React.FC<HintLadderPanelProps> = ({
  isExpanded,
  onToggleExpanded,
  isSignedIn,
  hasProblem,
  unlockedHints,
  currentLevel,
  maxLevelAllowed,
  hasActiveAttempt,
  isLoadingHint,
  waitsForAnswer = false,
  onStopProgram,
  onGetNextHint,
  onGetWholeProgram,
  onOpenAuth,
  onSelectLine,
  onApplySolution,
  onFeedback,
}) => {
  const shortcuts = useShortcuts();
  // Only the newest hint is open; the student can reopen any earlier one.
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  const [rated, setRated] = useState<Record<string, boolean>>({});
  const [confirmSolution, setConfirmSolution] = useState(false);
  const [confirmWhole, setConfirmWhole] = useState(false);

  const isFinished = hasActiveAttempt && currentLevel >= maxLevelAllowed;
  const newest = unlockedHints[unlockedHints.length - 1];

  const hasMoreProblems = isFinished && Boolean(newest?.more_problems);

  // Bring a new hint into view without moving keyboard focus.
  const currentRef = useRef<HTMLLIElement | null>(null);
  useEffect(() => {
    if (newest?.hint_id) currentRef.current?.scrollIntoView?.({ block: 'nearest' });
  }, [newest?.hint_id]);

  const lockReason = (level: number): string => {
    if (level > maxLevelAllowed) return 'Not available in this assignment';
    if (!isSignedIn) return 'Sign in to unlock';
    if (level === 1) return hasActiveAttempt ? 'Ready' : 'Unlocks after a run with a problem';
    return `Unlocks after level ${level - 1}`;
  };

  return (
    <section className="panel panel-ladder" aria-label="Hint ladder">
      <div className="toolbar">
        <h2 className="ladder-title">Hint ladder</h2>
        <div className="toolbar-end">
          {isSignedIn && hasActiveAttempt && (
            <span className="step-note">Level {currentLevel} of {maxLevelAllowed}</span>
          )}
          <button type="button" className="btn btn-small ladder-expand" aria-pressed={isExpanded} onClick={onToggleExpanded}>
            {isExpanded ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
            {isExpanded ? 'Shrink' : 'Expand'}
          </button>
        </div>
      </div>

      <div className="visually-hidden" aria-live="polite">
        {newest ? `Level ${newest.level}, ${LEVELS[newest.level - 1].title}: ${newest.text}` : ''}
      </div>

      <div className="ladder-scroll">
        {!isSignedIn ? (
          <div className="callout">
            <div>
              <h3>{hasProblem ? 'Sign in to get help with this problem' : 'Sign in to use hints'}</h3>
              <p>
                {hasProblem
                  ? 'Your code stays in the editor. After you sign in, you can get your first hint.'
                  : 'You can write and run code without an account. Hints and progress need one.'}
              </p>
            </div>
            <div className="row">
              <button type="button" className="btn btn-primary btn-large" onClick={() => onOpenAuth('login')}>Sign in</button>
              <button type="button" className="btn btn-large" onClick={() => onOpenAuth('register')}>Create account</button>
            </div>
          </div>
        ) : (
          !newest && (
            <p className="ladder-intro">
              {waitsForAnswer
                ? 'Your program is running and waits for your answer in the Output tab. If something goes wrong, you can get hints here.'
                : hasActiveAttempt
                ? 'Your program has a problem. Start with a question that helps you find it yourself.'
                : 'Run your code first. If something goes wrong, you can get hints here, one level at a time.'}
            </p>
          )
        )}

        <ol className="ladder-list">
          {LEVELS.map(({ level, title, about }) => {
            const hint = unlockedHints.find((h) => h.level === level);
            const state = !hint ? 'locked' : level === currentLevel ? 'current' : 'done';
            const isOpen = Boolean(hint) && (toggled[hint!.hint_id] ?? state === 'current');
            return (
              <li key={level} ref={state === 'current' ? currentRef : undefined} className="step" data-level={level} data-state={state} aria-current={state === 'current' ? 'step' : undefined}>
                <span className="step-marker" aria-hidden="true">{state === 'done' ? <Check size={16} /> : level}</span>
                {hint ? (
                  <>
                    <h3>
                      <button
                        type="button"
                        className="step-head"
                        aria-expanded={isOpen}
                        onClick={() => setToggled((prev) => ({ ...prev, [hint.hint_id]: !isOpen }))}
                      >
                        <span>{title}</span>
                        <span className="step-note">
                          {state === 'done' ? 'Read' : 'Current'}
                          {isOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                        </span>
                      </button>
                    </h3>
                    {isOpen && (
                      <div className="step-body">
                        <HintBody hint={hint} onSelectLine={onSelectLine} onApplySolution={onApplySolution} />
                        <div className="row feedback">
                          {rated[hint.hint_id] ? (
                            <span>Thanks. Your answer was saved.</span>
                          ) : (
                            <>
                              <span>Was this hint helpful?</span>
                              {[true, false].map((helpful) => (
                                <button
                                  key={String(helpful)}
                                  type="button"
                                  className="btn btn-quiet btn-small"
                                  onClick={() => {
                                    onFeedback(hint.hint_id, helpful);
                                    setRated((prev) => ({ ...prev, [hint.hint_id]: true }));
                                  }}
                                >
                                  {helpful ? <ThumbsUp size={16} /> : <ThumbsDown size={16} />}
                                  {helpful ? 'Yes' : 'No'}
                                </button>
                              ))}
                            </>
                          )}
                        </div>
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <div className="step-head">
                      <span>{title}</span>
                      <span className="step-note"><Lock size={14} aria-hidden="true" /> {lockReason(level)}</span>
                    </div>
                    <p className="step-about">{about}</p>
                  </>
                )}
              </li>
            );
          })}
        </ol>
      </div>

      {isSignedIn && hasActiveAttempt && (
        <div className="ladder-action">
          {waitsForAnswer ? (
            <>
              <p className="muted">
                Your program is running and waits for your answer in the Output tab. The hints above are about your last run.
                If something goes wrong again, you can get the next hint.
              </p>
              <button type="button" className="btn btn-small" style={{ marginTop: 'var(--space-2)' }} onClick={onStopProgram}>Stop the program</button>
            </>
          ) : isFinished ? (
            <>
              <p className="muted">
                {maxLevelAllowed < 5
                  ? `This assignment allows hints up to level ${maxLevelAllowed}. Try your fix and run it again.`
                  : hasMoreProblems
                    ? 'This mistake is solved, but your program has another one. Correct this one and run your code to get hints for the next.'
                    : 'You have seen every hint. Try the fix yourself, then run your code again.'}
              </p>
              {hasMoreProblems && onGetWholeProgram && !newest.whole_program && (
                <button type="button" className="btn btn-small" style={{ marginTop: 'var(--space-2)' }} disabled={isLoadingHint} onClick={() => setConfirmWhole(true)}>
                  {isLoadingHint && <LoaderCircle size={16} className="spin" />}
                  {isLoadingHint ? 'Correcting your program' : 'Show whole program corrected'}
                </button>
              )}
            </>
          ) : (
            <button
              type="button"
              className="btn btn-primary btn-large btn-block"
              disabled={isLoadingHint}
              title={shortcuts.hint}
              onClick={() => (currentLevel === 4 ? setConfirmSolution(true) : onGetNextHint())}
            >
              {isLoadingHint && <LoaderCircle size={16} className="spin" />}
              {isLoadingHint ? 'Getting your hint' : currentLevel === 0 ? 'Get hint' : currentLevel === 4 ? 'Show full solution' : 'Get next hint'}
            </button>
          )}
        </div>
      )}

      {confirmSolution && (
        <Dialog title="Show the full solution?" onClose={() => setConfirmSolution(false)}>
          <p>You learn more when you find the fix yourself. The similar example in level 4 shows the same kind of mistake.</p>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn"
              onClick={() => {
                setConfirmSolution(false);
                onGetNextHint();
              }}
            >
              Show solution
            </button>
            <button type="button" className="btn btn-primary" data-autofocus onClick={() => setConfirmSolution(false)}>Keep trying</button>
          </div>
        </Dialog>
      )}

      {confirmWhole && (
        <Dialog title="Show the whole program corrected?" onClose={() => setConfirmWhole(false)}>
          <p>This also shows the solutions of the mistakes you have not worked on yet. You learn more when you take them one at a time.</p>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn"
              onClick={() => {
                setConfirmWhole(false);
                onGetWholeProgram?.();
              }}
            >
              Show whole program
            </button>
            <button type="button" className="btn btn-primary" data-autofocus onClick={() => setConfirmWhole(false)}>One at a time</button>
          </div>
        </Dialog>
      )}
    </section>
  );
};
