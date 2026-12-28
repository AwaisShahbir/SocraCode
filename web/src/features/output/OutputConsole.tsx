import React, { useState } from 'react';
import { CircleAlert, Check, CircleCheck, Copy, Keyboard, LoaderCircle, Square, SquareTerminal, Trash2 } from 'lucide-react';
import { useCopy } from '../../lib/useCopy';
import type { RunEvent, RunResult } from '../../types/runner';
import { Transcript } from './Transcript';

type Tab = 'output' | 'errors' | 'input';

interface OutputConsoleProps {
  result: RunResult | null;
  isRunning: boolean;
  onClear: () => void;
  stdinValue: string;
  onStdinChange: (value: string) => void;
  /** A program that is running now and can be answered. */
  live?: {
    events: RunEvent[];
    waiting: boolean;
    onAnswer: (text: string) => void;
    onEndInput: () => void;
    onStop: () => void;
  } | null;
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
  live = null,
  expectedValue,
  onExpectedChange,
}) => {
  // The student's choice of tab holds until the next run, which shows the most useful tab again.
  const [chosen, setChosen] = useState<{ forResult: RunResult | null; tab: Tab } | null>(null);
  const failed = Boolean(result && !result.stopped && (result.exit_code !== 0 || result.timed_out));
  const usual: Tab = failed && result?.stderr ? 'errors' : 'output';
  const tab = live ? 'output' : chosen && chosen.forResult === result ? chosen.tab : usual;

  // A program without errors can still be wrong, and only the student knows what it should print.
  const [rightResult, setRightResult] = useState<RunResult | null>(null);
  const askAboutResult =
    result !== null && !failed && !result.stopped && !live && !isRunning && !result.contradicts_label &&
    Boolean(result.stdout.trim()) && Boolean(onExpectedChange) && !expectedValue?.trim() && rightResult !== result;

  const correctResult = () => {
    // Starting from what was printed, the student only has to change the lines that are wrong.
    onExpectedChange?.(result?.stdout ?? '');
    setChosen({ forResult: result, tab: 'input' });
    setTimeout(() => document.getElementById('expected-output')?.focus());
  };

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
              {t.id === 'errors' && result?.stderr && <span className="tab-dot" role="img" aria-label="has messages" />}
              {t.id === 'input' && (stdinValue || expectedValue) && <span className="tab-dot" data-tone="accent" role="img" aria-label="filled in" />}
            </button>
          ))}
        </div>
        <div className="toolbar-end">
          {live && (
            <>
              <button type="button" className="btn btn-quiet btn-small" title="Tell the program that there are no more answers (Ctrl + D)" onClick={live.onEndInput}>
                No more input
              </button>
              <button type="button" className="btn btn-quiet btn-small" onClick={live.onStop}>
                <Square size={14} /> Stop
              </button>
            </>
          )}
          {live?.waiting ? (
            <span className="result"><Keyboard size={16} /> Waiting for your answer</span>
          ) : isRunning ? (
            <span className="result"><LoaderCircle size={16} className="spin" /> Running</span>
          ) : (
            result && (
              <span className="result" data-ok={result.stopped ? undefined : !failed}>
                {result.stopped ? <Square size={14} /> : failed ? <CircleAlert size={16} /> : <CircleCheck size={16} />}
                {result.stopped ? 'Stopped' : result.timed_out ? 'Stopped: took too long' : failed ? 'Ended with an error' : `Finished in ${(result.duration_ms / 1000).toFixed(2)} s`}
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
          (live ? (
            <Transcript events={live.events} live={live} />
          ) : result?.transcript?.length ? (
            <Transcript events={result.transcript} />
          ) : result?.stdout ? (
            <pre className="output-text">{result.stdout}</pre>
          ) : (
            <p className="console-empty"><SquareTerminal size={24} aria-hidden="true" /> {result ? 'Your program did not print anything.' : 'Run your code to see what it prints.'}</p>
          ))}
        {tab === 'output' && askAboutResult && (
          <div className="row result-question" role="group" aria-label="Is this the result you wanted?">
            <span>Is this the result you wanted?</span>
            <button type="button" className="btn btn-small" onClick={() => setRightResult(result)}>Yes</button>
            <button type="button" className="btn btn-small" onClick={correctResult}>No, get help</button>
          </div>
        )}
        {tab === 'errors' &&
          (result?.stderr ? (
            <pre className="output-text">{result.stderr}</pre>
          ) : (
            <p className="console-empty">{result ? <CircleCheck size={24} aria-hidden="true" /> : <CircleAlert size={24} aria-hidden="true" />} {result ? 'No errors in the last run.' : 'Error messages from your program appear here.'}</p>
          ))}
        {tab === 'input' && (
          <div className="input-grid">
            <div className="field">
              <label htmlFor="program-stdin">Program input (optional)</label>
              <textarea
                id="program-stdin"
                rows={3}
                spellCheck={false}
                placeholder={'For example:\nSara\n16'}
                value={stdinValue}
                onChange={(e) => onStdinChange(e.target.value)}
                aria-describedby="program-stdin-note"
              />
              <span className="field-note" id="program-stdin-note">Leave this empty to answer in the Output tab. Or write the answers here once, one per line.</span>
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
                  Write what your program should print, then run it. If the result differs, you get hints.
                </span>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
