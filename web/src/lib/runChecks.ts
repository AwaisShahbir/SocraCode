import type { RunResult } from '../types/runner';

/** Compare printed output, ignoring spaces at line ends and blank lines around it. */
export function sameOutput(actual: string, expected: string): boolean {
  const clean = (text: string) =>
    text
      .trim()
      .split(/\r?\n/)
      .map((line) => line.trimEnd())
      .join('\n');
  return clean(actual) === clean(expected);
}

/**
 * Some failures are not mistakes in the student's code: a missing compiler or a stopped server.
 * Explain those instead of giving hints.
 */
export function describeEnvironmentProblem(result: RunResult): string | null {
  const { stderr } = result;
  if (/^(Internal runner error|Docker execution failed|Docker CLI was not found)/.test(stderr)) {
    return 'The program could not be started on this computer. See the Errors tab.';
  }
  if (/^(Server Error|The backend server did not respond)/.test(stderr)) {
    return 'The server did not run your program. See the Errors tab.';
  }
  if (/not found on host system/.test(stderr)) {
    return 'The compiler for this language is not installed on the server.';
  }
  return null;
}

/** True when the program asked for an answer that was not typed in the Input tab. That is not a mistake in the code. */
export function needsMoreInput(result: RunResult | null): boolean {
  return Boolean(result && result.exit_code !== 0 && /EOFError|java\.util\.NoSuchElementException/.test(result.stderr));
}

/** The questions a Python program asks, in the order they are written. */
export function inputQuestions(code: string): string[] {
  return [...code.matchAll(/\binput\(\s*(["'])(.*?)\1\s*\)/g)].map((m) => m[2].replace(/\\n/g, ' ').replace(/[:?\s]+$/, '').trim()).filter(Boolean);
}
