import React, { useEffect, useRef, useState } from 'react';
import type { RunEvent } from '../../types/runner';

interface TranscriptProps {
  events: RunEvent[];
  /** Set while the program runs: shows the place to type. */
  live?: { waiting: boolean; onAnswer: (text: string) => void; onEndInput: () => void };
}

/** The conversation with a program: what it printed and what was typed, in order. */
export const Transcript: React.FC<TranscriptProps> = ({ events, live }) => {
  const [text, setText] = useState('');
  const field = useRef<HTMLInputElement>(null);
  const waiting = Boolean(live?.waiting);

  useEffect(() => {
    if (waiting) field.current?.focus({ preventScroll: true });
  }, [waiting]);
  useEffect(() => {
    const body = field.current?.closest('.output-body');
    if (body) body.scrollTop = body.scrollHeight;
  }, [events.length, waiting]);

  const send = () => {
    live?.onAnswer(text);
    setText('');
  };

  return (
    <div className="output-text">
      {events.map((e, i) => (
        <span key={i} data-kind={e.kind}>{e.text}</span>
      ))}
      {live && (
        <input
          ref={field}
          className="answer-field"
          data-waiting={waiting}
          aria-label="Your answer to the program"
          autoComplete="off"
          autoCapitalize="off"
          spellCheck={false}
          placeholder={waiting ? 'Type here, then press Enter' : ''}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.ctrlKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            } else if (e.key.toLowerCase() === 'd' && e.ctrlKey) {
              e.preventDefault();
              live.onEndInput();
            }
          }}
        />
      )}
    </div>
  );
};
