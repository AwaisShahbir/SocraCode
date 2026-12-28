export type SupportedLanguage = 'python' | 'java' | 'cpp';

export interface RunRequest {
  language: SupportedLanguage;
  code: string;
  stdin?: string | null;
}

/** A piece of the conversation with a running program. */
export interface RunEvent {
  kind: 'out' | 'err' | 'in' | 'note';
  text: string;
}

export interface LiveState {
  id: string;
  events: RunEvent[];
  next: number;
  waiting: boolean;
  result: RunResult | null;
}

export interface RunResult {
  stdout: string;
  stderr: string;
  exit_code: number;
  duration_ms: number;
  timed_out: boolean;
  /** Ended before it was finished, by the student or the server. */
  stopped?: boolean;
  /** Ran without an error, but a calculation does not match its own label. */
  contradicts_label?: boolean;
  /** Set for programs that asked for input. */
  transcript?: RunEvent[];
}

export interface Attempt {
  id: string;
  language: string;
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
  teacher_solution_code?: string | null;
  teacher_solution_note?: string | null;
  /** Level 5 solved this mistake, but the program has others. */
  more_problems?: boolean;
  /** Added here when the student asks for it after level 5. */
  whole_program?: WholeProgram;
}

/** Every mistake corrected at once. */
export interface WholeProgram {
  solution_code: string;
  explanation: string;
}

export type ThemeMode = 'light' | 'dark' | 'system';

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
  joined_class_id?: string | null;
}

export interface ProgressSummary {
  bugs_fixed_this_week: number;
  bugs_fixed_last_week: number;
  bugs_fixed_delta_text: string;
  avg_hints_per_bug: number;
  avg_hints_last_week: number | null;
  avg_hints_delta_text: string;
  avg_time_to_fix_seconds: number | null;
  avg_time_last_week_seconds: number | null;
  avg_time_delta_text: string;
  total_attempts: number;
  total_resolved: number;
}

export interface ConceptPracticeItem {
  concept: string;
  display_name: string;
  recommended_category: string;
  attempts: number;
  hints_used: number;
  resolved_count: number;
  avg_hints: number;
  practice_score: number;
  status_label: 'Needs practice' | 'Improving' | 'Steady' | string;
  last_seen: string;
}

export interface RecentAttemptItem {
  id: string;
  started_at: string;
  resolved_at: string | null;
  language: string;
  category: string;
  concept: string;
  concept_label: string;
  hints_used: number;
  time_to_fix_seconds: number | null;
  status: 'Fixed' | 'In progress' | string;
}

export interface ProgressDashboard {
  user_id: string;
  summary: ProgressSummary;
  concepts_to_practise: ConceptPracticeItem[];
  recent_attempts: RecentAttemptItem[];
}

/** Shown before joining, so a student can tell whose class it is. */
export interface ClassPreview {
  name: string;
  instructor_name: string;
  instructor_email: string;
}

export interface ClassSummary {
  id: string;
  instructor_id: string;
  name: string;
  join_code: string;
  created_at: string;
  student_count: number;
  instructor_name?: string | null;
}

export interface Assignment {
  id: string;
  class_id: string;
  class_name?: string | null;
  title: string;
  language: SupportedLanguage;
  description: string;
  starter_code: string;
  constraints: string;
  max_level_allowed: number;
  has_reference_solution: boolean;
  created_at: string;
}

export interface ClassStudentRow {
  student_id: string;
  name: string;
  email: string;
  attempts_count: number;
  resolved_count: number;
  avg_hints: number;
  /** The middle value, so one program left open overnight does not distort it. */
  median_seconds_to_fix: number | null;
  last_active: string | null;
}

export interface ClassConceptHeat {
  concept: string;
  display_name: string;
  attempts: number;
  hints_used: number;
  resolved_count: number;
}

export interface ClassAttemptSummary {
  id: string;
  student_id: string | null;
  student_name: string;
  assignment_id: string | null;
  assignment_title: string | null;
  language: string;
  category: string;
  concept: string;
  concept_label: string;
  current_level: number;
  resolved_at: string | null;
  started_at: string;
  seconds_to_fix: number | null;
}

export interface AssignmentResult {
  assignment_id: string;
  students_started: number;
  attempts: number;
  resolved_count: number;
  avg_hints: number;
  median_seconds_to_fix: number | null;
}

export interface ClassDashboard {
  class_info: ClassSummary;
  students: ClassStudentRow[];
  concept_heat: ClassConceptHeat[];
  attempts: ClassAttemptSummary[];
  assignment_results: AssignmentResult[];
}

export interface ClassAttemptDetail {
  id: string;
  student_name: string;
  assignment_title: string | null;
  language: string;
  category: string;
  concept: string;
  buggy_line: number;
  current_level: number;
  code: string;
  error_text: string;
  reflection: string | null;
  started_at: string;
  resolved_at: string | null;
  hint_events: Array<{
    id: string;
    level: number;
    hint_text: string;
    shown_at: string;
    helpful: number | null;
  }>;
}
