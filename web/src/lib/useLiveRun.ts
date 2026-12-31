import { useCallback, useEffect, useRef, useState } from 'react';
import type { RunEvent, RunRequest, RunResult } from '../types/runner';
import { endLiveInput, followLiveRun, startLiveRun, stopLiveRun, typeIntoLiveRun } from './api';

const failed = (stderr: string): RunResult => ({ stdout: '', stderr, exit_code: -1, duration_ms: 0, timed_out: false });

/** What the student typed during a run, as program input. */
export const typedText = (events: RunEvent[]): string => events.filter((e) => e.kind === 'in').map((e) => e.text).join('');

export interface LiveRun {
  /** What the console shows while a program runs. Null when no program is running. */
  screen: { events: RunEvent[]; waiting: boolean } | null;
  /** `onAsks` is called once, when the program has printed something and waits for the first time. */
  run: (request: RunRequest, onAsks?: () => void) => Promise<{ result: RunResult; typed: string }>;
  answer: (text: string) => void;
  endInput: () => void;
  stop: () => void;
}

/** Runs a program that asks questions, the way a terminal does. */
export function useLiveRun(): LiveRun {
  const [screen, setScreen] = useState<LiveRun['screen']>(null);
  const id = useRef<string | null>(null);
  const stopWanted = useRef(false);

  const stop = useCallback(() => {
    stopWanted.current = true;
    if (id.current) void stopLiveRun(id.current);
  }, []);
  useEffect(() => stop, [stop]);

  const run = useCallback(async (request: RunRequest, onAsks?: () => void) => {
    stopWanted.current = false;
    setScreen({ events: [], waiting: false });
    try {
      const started = await startLiveRun(request);
      if (!started.data) return { result: failed(`Server Error: ${started.error}`), typed: '' };
      let state = started.data;
      id.current = state.id;
      if (stopWanted.current) void stopLiveRun(state.id);
      const events: RunEvent[] = [...state.events];
      let misses = 0;
      let asked = false;
      while (!state.result) {
        setScreen({ events: [...events], waiting: state.waiting });
        if (!asked && state.waiting && events.some((e) => e.kind === 'out')) {
          asked = true;
          onAsks?.();
        }
        const news = await followLiveRun(state.id, state.next, state.waiting);
        if (news.data) {
          misses = 0;
          state = news.data;
          events.push(...state.events);
        } else {
          if (++misses > 3) return { result: failed('Server Error: The connection to the running program was lost.'), typed: typedText(events) };
          await new Promise((done) => setTimeout(done, 500));
        }
      }
      return { result: { ...state.result, transcript: events }, typed: typedText(events) };
    } finally {
      id.current = null;
      setScreen(null);
    }
  }, []);

  const answer = useCallback((text: string) => {
    if (id.current) void typeIntoLiveRun(id.current, `${text}\n`);
  }, []);
  const endInput = useCallback(() => {
    if (id.current) void endLiveInput(id.current);
  }, []);

  return { screen, run, answer, endInput, stop };
}
