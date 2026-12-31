import type { RunResult, SupportedLanguage } from '../types/runner';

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

/** True when the program asked for more answers than it got. That is not a mistake in the code. */
export function needsMoreInput(result: RunResult | null): boolean {
  return Boolean(result && result.exit_code !== 0 && /EOFError|java\.util\.NoSuchElementException/.test(result.stderr));
}

/** An error that kept the program from starting at all. When the program starts, this mistake is corrected. */
export function preventsStart(errorText: string): boolean {
  return /^\s*(SyntaxError|IndentationError|TabError)\b/m.test(errorText) || /\.(java|cpp):\d+(:\d+)?: (fatal )?error:/.test(errorText);
}

/** Does this program read what a user types? Such a program runs live, so it can be answered. */
export function readsInput(code: string, language: SupportedLanguage): boolean {
  const reads = {
    python: /\binput\s*\(|\bsys\.stdin\b/,
    java: /\bSystem\.(in|console)\b/,
    cpp: /\bcin\b|\bgetline\s*\(|\bscanf\s*\(|\bgetchar\s*\(|\bfgets\s*\(/,
  }[language];
  const comments = language === 'python' ? /#.*$/gm : /\/\/.*$|\/\*[\s\S]*?\*\//gm;
  return reads.test(code.replace(comments, ''));
}
