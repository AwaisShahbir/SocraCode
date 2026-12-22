import React, { useState } from 'react';
import { CircleAlert, Check, CircleCheck, Copy, Keyboard, LoaderCircle, SquareTerminal, Trash2 } from 'lucide-react';
import { needsMoreInput } from '../../lib/runChecks';
import { useCopy } from '../../lib/useCopy';
import type { RunResult } from '../../types/runner';

type Tab = 'output' | 'errors' | 'input';

interface OutputConsoleProps {
  result: RunResult | null;
  isRunning: boolean;
  onClear: () => void;
  stdinValue: string;
  onStdinChange: (value: string) => void;
  /** What the program asks for, shown next to the input field. */
  questions?: string[];
  /** Undefined hides the field. */
  expectedValue?: string;
  onExpectedChange?: (value: string) => void;
}

export const OutputConsole: React.FC<OutputConsoleProps> = ({
  result,
  isRunning,
  onClear,
  stdinValue,
  onStdinChange,
  questions = [],
  expectedValue,
  onExpectedChange,
}) => {
  // The student's choice of tab holds until the next run, which shows the most useful tab again.
  const [chosen, setChosen] = useState<{ forResult: RunResult | null; tab: Tab } | null>(null);
  const failed = Boolean(result && (result.exit_code !== 0 || result.timed_out));
  const waiting = needsMoreInput(result);
  const usual: Tab = waiting ? 'input' : failed && result?.stderr ? 'errors' : 'output';
  const tab = chosen && chosen.forResult === result ? chosen.tab : usual;

  const { copied, copy } = useCopy();
  const shownText = tab === 'output' ? result?.stdout : tab === 'errors' ? result?.stderr : '';

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: 'output', label: 'Output', icon: <SquareTerminal size={16} /> },
    { id: 'errors', label: 'Errors', icon: <CircleAlert size={16} /> },
    { id: 'input', label: 'Input', icon: <Keyboard size={16} /> },
  ];

  const moveTab = (e: React.KeyboardEvent) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!step) return;
    const next = tabs[(tabs.findIndex((t) => t.id === tab) + step + tabs.length) % tabs.length].id;
    setChosen({ forResult: result, tab: next });
    document.getElementById(`tab-${next}`)?.focus();
  };

  return (
    <section className="panel panel-output" aria-label="Program output">
      <div className="toolbar" style={{ paddingTop: 0, paddingBottom: 0 }}>
        <div className="tabs" role="tablist" aria-label="Program output" onKeyDown={moveTab}>
          {tabs.map((t) => (
            <button
              key={t.id}
              id={`tab-${t.id}`}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              aria-controls="output-body"
              tabIndex={tab === t.id ? 0 : -1}
              onClick={() => setChosen({ forResult: result, tab: t.id })}
            >
              {t.icon} {t.label}
              {t.id === 'errors' && result?.stderr && !waiting && <span className="tab-dot" role="img" aria-label="has messages" />}
              {t.id === 'input' && (stdinValue || expectedValue) && <span className="tab-dot" data-tone="accent" role="img" aria-label="filled in" />}
            </button>
          ))}
        </div>
        <div className="toolbar-end">
          {isRunning ? (
            <span className="result"><LoaderCircle size={16} className="spin" /> Running</span>
          ) : (
            result && (
              <span className="result" data-ok={waiting ? undefined : !failed}>
                {waiting ? <Keyboard size={16} /> : failed ? <CircleAlert size={16} /> : <CircleCheck size={16} />}
                {waiting ? 'Waiting for input' : result.timed_out ? 'Stopped: took too long' : failed ? 'Ended with an error' : `Finished in ${(result.duration_ms / 1000).toFixed(2)} s`}
              </span>
            )
          )}
          {shownText && !isRunning && (
            <button type="button" className="btn btn-quiet btn-small" aria-label="Copy this text" title="Copy this text" onClick={() => void copy(shownText)}>
              {copied ? <Check size={16} /> : <Copy size={16} />}
            </button>
          )}
          {result && !isRunning && (
            <button type="button" className="btn btn-quiet btn-small" aria-label="Clear the output" title="Clear the output" onClick={onClear}>
              <Trash2 size={16} />
            </button>
          )}
        </div>
      </div>

      <div className="output-body" id="output-body" role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={0}>
        {tab === 'output' &&
          (result?.stdout ? (
            <pre className="output-text">{result.stdout}</pre>
          ) : (
            <p className="console-empty"><SquareTerminal size={24} aria-hidden="true" /> {result ? 'Your program did not print anything.' : 'Run your code to see what it prints.'}</p>
          ))}
        {tab === 'errors' &&
          (result?.stderr ? (
            <pre className="output-text">{result.stderr}</pre>
          ) : (
            <p className="console-empty">{result ? <CircleCheck size={24} aria-hidden="true" /> : <CircleAlert size={24} aria-hidden="true" />} {result ? 'No errors in the last run.' : 'Error messages from your program appear here.'}</p>
          ))}
        {tab === 'input' && (
          <div className="input-grid">
            <div className="field">
              <label htmlFor="program-stdin">Program input</label>
              <textarea
                id="program-stdin"
                rows={3}
                spellCheck={false}
                placeholder={'For example:\nSara\n16'}
                value={stdinValue}
                onChange={(e) => onStdinChange(e.target.value)}
                aria-describedby="program-stdin-note"
              />
              <span className="field-note" id="program-stdin-note">{questions.length ? `One answer per line, in this order: ${questions.join(', ')}.` : 'What a user would type, one answer per line.'}</span>
            </div>
            {expectedValue !== undefined && onExpectedChange && (
              <div className="field">
                <label htmlFor="expected-output">Expected output (optional)</label>
                <textarea
                  id="expected-output"
                  rows={3}
                  spellCheck={false}
                  placeholder="For example: 80.0"
                  value={expectedValue}
                  onChange={(e) => onExpectedChange(e.target.value)}
                  aria-describedby="expected-output-note"
                />
                <span className="field-note" id="expected-output-note">
                  Fill this in to get hints when the result is wrong.
                </span>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
