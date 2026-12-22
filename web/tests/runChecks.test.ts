import type { RunResult } from '../src/types/runner';
import { describe, expect, it, vi } from 'vitest';
import { updateAttemptCode } from '../src/lib/api';
import { describeEnvironmentProblem, needsMoreInput, readsInput, sameOutput } from '../src/lib/runChecks';

const failed = (stderr: string) => ({ stdout: '', stderr, exit_code: 1, duration_ms: 1, timed_out: false });

describe('run checks', () => {
  it('compares output without caring about trailing spaces', () => {
    expect(sameOutput('9 \n10\n', '9\n10')).toBe(true);
    expect(sameOutput('9', '2')).toBe(false);
  });

  it('separates setup problems from mistakes in the code', () => {
    expect(describeEnvironmentProblem(failed('Internal runner error: blocked'))).toMatch(/could not be started/);
    expect(describeEnvironmentProblem(failed('EOFError: EOF when reading a line'))).toBeNull();
    expect(describeEnvironmentProblem(failed("NameError: name 'x' is not defined"))).toBeNull();
  });

  it('sends edited code to the existing attempt', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ id: 'att-1', current_level: 2 }), { status: 200 }));
    const attempt = await updateAttemptCode('att-1', { language: 'python', source: 'web', code: 'x', error_text: 'e' });
    expect(attempt?.current_level).toBe(2);
    expect(String(fetchSpy.mock.calls[0][0])).toMatch(/\/attempts\/att-1\/code$/);
    fetchSpy.mockRestore();
  });
});

const run = (stderr: string, exit_code = 1) => ({ stdout: '', stderr, exit_code, duration_ms: 5, timed_out: false }) as RunResult;

describe('a program that asks for input', () => {
  it('is not reported as a mistake or a broken computer', () => {
    const result = run('EOFError: EOF when reading a line');
    expect(needsMoreInput(result)).toBe(true);
    expect(describeEnvironmentProblem(result)).toBeNull();
    expect(needsMoreInput(run("SyntaxError: expected ':'"))).toBe(false);
    expect(needsMoreInput(run('', 0))).toBe(false);
  });

  it('is recognised in every language, but not from a comment', () => {
    expect(readsInput('n = int(input("N: "))', 'python')).toBe(true);
    expect(readsInput('# ask with input()\nprint(1)', 'python')).toBe(false);
    expect(readsInput('Scanner s = new Scanner(System.in);', 'java')).toBe(true);
    expect(readsInput('std::cin >> n;', 'cpp')).toBe(true);
    expect(readsInput('// cin\ncout << 1;', 'cpp')).toBe(false);
  });
});
