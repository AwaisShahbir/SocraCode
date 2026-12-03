export type SupportedLanguage = 'python' | 'java' | 'cpp';

export type UserRole = 'student' | 'instructor';

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: string;
  joined_class_id?: string | null;
}

export interface LocalRunnerOptions {
  timeoutMs?: number;
  maxOutputBytes?: number;
  pythonPath?: string;
  javacPath?: string;
  javaPath?: string;
  gppPath?: string;
  stdin?: string;
}

export interface LocalRunResult {
  stdout: string;
  stderr: string;
  exit_code: number;
  duration_ms: number;
  timed_out: boolean;
  phase: 'compile' | 'run' | 'spawn_error';
}

export interface Attempt {
  id: string;
  language: SupportedLanguage | string;
  source: string;
  category: string;
  concept: string;
  buggy_line: number;
  confidence: number;
  current_level: number;
  max_level_allowed: number;
  started_at: string;
}

export interface UnlockedHint {
  attempt_id: string;
  level: number;
  level_name: string;
  text: string;
  shown_at: string;
  is_last_available_level: boolean;
  hint_id: string;
  example_code?: string | null;
  solution_code?: string | null;
  explanation?: string | null;
  diff_summary?: string | null;
}

export interface ExtensionConfigSnapshot {
  backendUrl: string;
  timeoutSeconds: number;
  pythonPath: string;
  javacPath: string;
  javaPath: string;
  gppPath: string;
}

export type LadderStatus = 'idle' | 'loading' | 'clean_run' | 'active' | 'resolved' | 'error';

export interface WebviewState {
  status: LadderStatus;
  statusMessage: string;
  errorMessage?: string;
  activeLanguage?: SupportedLanguage;
  activeFileName?: string;
  backendUrl: string;
  privacySummary: string;
  user: User | null;
  lastRun?: LocalRunResult | null;
  attempt: Attempt | null;
  hints: UnlockedHint[];
  feedbackSent: Record<string, boolean>;
  showLevel5Confirm: boolean;
  showReflectionBox: boolean;
}

export type WebviewToExtensionMessage =
  | { type: 'ready' }
  | { type: 'helpMe' }
  | { type: 'nextHint' }
  | { type: 'confirmLevel5' }
  | { type: 'cancelLevel5' }
  | { type: 'openResolvePrompt' }
  | { type: 'submitResolve'; reflection?: string }
  | { type: 'cancelResolvePrompt' }
  | { type: 'sendFeedback'; hintId: string; helpful: boolean }
  | { type: 'signIn' }
  | { type: 'signOut' }
  | { type: 'openSettings' }
  | { type: 'goToLine'; lineNumber: number };

export type ExtensionToWebviewMessage = {
  type: 'stateUpdate';
  state: WebviewState;
};
