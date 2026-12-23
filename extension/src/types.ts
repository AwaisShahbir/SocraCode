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
  /** Folder of the student's file, so the program finds the files next to it. */
  workingDir?: string;
}

export interface LocalRunResult {
  stdout: string;
  stderr: string;
  exit_code: number;
  duration_ms: number;
  timed_out: boolean;
  phase: 'compile' | 'run' | 'spawn_error' | 'blocked';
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

export interface Assignment {
  id: string;
  title: string;
  class_name?: string | null;
  language: SupportedLanguage;
  description: string;
  starter_code: string;
  constraints: string;
  max_level_allowed: number;
}

/** Shown before joining, so a student can tell whose class it is. */
export interface ClassPreview {
  name: string;
  instructor_name: string;
  instructor_email: string;
}

/** What the student typed for a run. Kept per file. */
export interface RunInput {
  stdin: string;
  expected: string;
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
  teacher_solution_code?: string | null;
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
  /** The assignment of the active file. */
  assignment: Assignment | null;
  fileKey: string;
  runInput: RunInput;
  /** The program needs answers: open the input box and put the cursor there. */
  askForInput: boolean;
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
  | { type: 'setRunInput'; fileKey: string; stdin: string; expected: string }
  | { type: 'openAssignment' }
  | { type: 'closeAssignment' }
  | { type: 'applySolution'; hintId: string; teacher: boolean }
  | { type: 'signIn' }
  | { type: 'signOut' }
  | { type: 'openSettings' }
  | { type: 'goToLine'; lineNumber: number };

export type ExtensionToWebviewMessage = {
  type: 'stateUpdate';
  state: WebviewState;
};
