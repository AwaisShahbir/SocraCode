import type { LocalRunResult, SupportedLanguage } from './types';

/** What a finished local run means for the student. */
export type Verdict =
  | 'not_started' // nothing to learn from: no compiler, or the computer refused the program
  | 'needs_input' // it asked for more answers than it got, which is not a mistake in the code
  | 'failed'
  | 'wrong_output' // ran cleanly, but printed something else than the student expects
  | 'as_expected'
  | 'clean';

/** Compare printed output, ignoring spaces at line ends and blank lines around it. */
export function sameOutput(actual: string, expected: string): boolean {
  const clean = (text: string): string =>
    text
      .trim()
      .split(/\r?\n/)
      .map((line) => line.trimEnd())
      .join('\n');
  return clean(actual) === clean(expected);
}

/** Does this program read what a user types? */
export function readsInput(code: string, language: SupportedLanguage): boolean {
  const reads = {
    python: /\binput\s*\(|\bsys\.stdin\b/,
    java: /\bSystem\.(in|console)\b/,
    cpp: /\bcin\b|\bgetline\s*\(|\bscanf\s*\(|\bgetchar\s*\(|\bfgets\s*\(/,
  }[language];
  const comments = language === 'python' ? /#.*$/gm : /\/\/.*$|\/\*[\s\S]*?\*\//gm;
  return reads.test(code.replace(comments, ''));
}

export function judgeRun(run: LocalRunResult, expected: string): Verdict {
  if (run.phase === 'spawn_error' || run.phase === 'blocked') {
    return 'not_started';
  }
  if (run.timed_out) {
    // A slow compiler says nothing about the program. A slow program does.
    return run.phase === 'compile' ? 'not_started' : 'failed';
  }
  if (run.exit_code !== 0) {
    return /EOFError|java\.util\.NoSuchElementException/.test(run.stderr) ? 'needs_input' : 'failed';
  }
  if (!expected.trim()) {
    return 'clean';
  }
  return sameOutput(run.stdout, expected) ? 'as_expected' : 'wrong_output';
}
