import type { SupportedLanguage } from './types';

export const EXTENSION_PRIVACY_SUMMARY =
  'Your code runs locally on this machine. SocraCode sends only your active file code, language, and captured error text to the configured backend when you request hints.';

export interface AttemptRequestPayload {
  language: SupportedLanguage;
  source: 'extension';
  code: string;
  error_text: string;
  timed_out: boolean;
  user_id?: string;
  assignment_id?: string;
}

/**
 * Construct a strict minimal payload containing only code, language, and captured error text
 * per Constraint 7 and Section 8 of SocraCode_Master_Prompt.md.
 */
export function buildPrivacySafeAttemptPayload(params: {
  language: SupportedLanguage;
  code: string;
  errorText: string;
  timedOut: boolean;
  guestOrUserId?: string;
  assignmentId?: string;
}): AttemptRequestPayload {
  const payload: AttemptRequestPayload = {
    language: params.language,
    source: 'extension',
    code: params.code,
    error_text: params.errorText,
    timed_out: Boolean(params.timedOut),
  };

  if (params.guestOrUserId) {
    payload.user_id = params.guestOrUserId;
  }
  if (params.assignmentId) {
    payload.assignment_id = params.assignmentId;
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
