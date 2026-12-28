import type { SupportedLanguage } from './types';

export const EXTENSION_PRIVACY_SUMMARY =
  'Your code runs locally on this machine. SocraCode sends only your active file code, language, captured output or error text, and the input and correct output you type in this panel, and only when you ask for help.';

export interface AttemptRequestPayload {
  language: SupportedLanguage;
  source: 'extension';
  code: string;
  error_text: string;
  timed_out: boolean;
  assignment_id?: string;
  stdin?: string;
  expected_output?: string;
  contradicts_label?: boolean;
}

/**
 * Construct a strict minimal payload: code, language, what the program printed or the error, and the
 * input and correct output that the student typed for this purpose. Never paths or other files,
 * per Constraint 7 of the original project brief (see CLAUDE.md).
 */
export function buildPrivacySafeAttemptPayload(params: {
  language: SupportedLanguage;
  code: string;
  errorText: string;
  timedOut: boolean;
  assignmentId?: string;
  stdin?: string;
  expectedOutput?: string;
  contradictsLabel?: boolean;
}): AttemptRequestPayload {
  const payload: AttemptRequestPayload = {
    language: params.language,
    source: 'extension',
    code: params.code,
    error_text: params.errorText,
    timed_out: Boolean(params.timedOut),
  };

  if (params.assignmentId) {
    payload.assignment_id = params.assignmentId;
  }

  if (params.stdin) {
    payload.stdin = params.stdin;
  }
  if (params.expectedOutput) {
    payload.expected_output = params.expectedOutput;
  }
  if (params.contradictsLabel) {
    payload.contradicts_label = true;
  }

  return payload;
}

export function mapVsCodeLanguageId(languageId: string): SupportedLanguage | null {
  switch (languageId.toLowerCase()) {
    case 'python':
      return 'python';
    case 'java':
      return 'java';
    case 'cpp':
    case 'c++':
      return 'cpp';
    default:
      return null;
  }
}
