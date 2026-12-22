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
 * Some failures are not mistakes in the student's code: a missing compiler, a stopped server,
 * or a program that waits for input nobody gave it. Explain those instead of giving hints.
 */
export function describeEnvironmentProblem(result: RunResult, stdin: string): string | null {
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
  if (!stdin && /EOFError|java\.util\.NoSuchElementException/.test(stderr)) {
    return 'Your program is waiting for input. Open the Stdin tab, type the input, then run again.';
  }
  return null;
}
