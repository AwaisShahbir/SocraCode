import type {
  Assignment,
  Attempt,
  AuthResponse,
  ClassAttemptDetail,
  ClassDashboard,
  ClassSummary,
  ProgressDashboard,
  LiveState,
  RunRequest,
  RunResult,
  UnlockedHint,
  User,
  UserRole,
} from '../types/runner';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
const TOKEN_KEY = 'socracode_token';
const NO_SERVER = 'The server did not respond. Check that the backend is running.';

/** Fired when the server says the saved session is no longer valid. */
export const SESSION_ENDED_EVENT = 'socracode:session-ended';

/** Either the data, or a message that can be shown to the user. */
type Result<T> = { data?: T; error?: string };

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Private browsing: the session lasts until the page closes.
  }
}

// --- Requests ---

/** An ID as part of an address. Anything that could change the address is refused. */
function idSegment(value: string): string {
  const id = value.trim();
  if (!/^[A-Za-z0-9_-]{1,128}$/.test(id)) throw new Error('Invalid ID');
  return id;
}

/** Send a request to our own server, with the session. A body makes it a POST. */
async function send(path: string, body?: object, method = body ? 'POST' : 'GET'): Promise<Response> {
  const token = getStoredToken();
  return fetch(new URL(path, API_BASE_URL), {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) },
    body: body && JSON.stringify(body),
  });
}

/** Forget an ended session, so the interface can ask the student to sign in again. */
function noticeEndedSession(response: Response): void {
  if (response.status === 401) {
    setStoredToken(null);
    window.dispatchEvent(new Event(SESSION_ENDED_EVENT));
  }
}

/** Run a request that needs a session. Returns null when it fails for any reason. */
async function authed<T>(request: () => Promise<Response>, read: (response: Response) => Promise<T>): Promise<T | null> {
  try {
    const response = await request();
    noticeEndedSession(response);
    return response.ok ? await read(response) : null;
  } catch {
    return null;
  }
}

const asJson = <T>(response: Response): Promise<T> => response.json();
const asDone = async (): Promise<true> => true;

/** Send a form. Returns the server's own message when it refuses. */
async function submit<T>(path: string, body: object, refused: string): Promise<Result<T>> {
  try {
    const response = await send(path, body);
    const answer = await response.json().catch(() => ({}));
    if (response.ok) return { data: answer as T };
    return { error: typeof answer.detail === 'string' ? answer.detail : refused };
  } catch {
    return { error: NO_SERVER };
  }
}

// --- Running code ---

export async function executeRun(request: RunRequest): Promise<RunResult> {
  const failed = (stderr: string): RunResult => ({ stdout: '', stderr, exit_code: -1, duration_ms: 0, timed_out: false });
  try {
    const response = await send('/runs', request);
    if (response.ok) return await response.json();
    const answer = await response.json().catch(() => ({}));
    return failed(`Server Error: ${answer.detail || `Server returned error (${response.status})`}`);
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : 'Unknown network failure';
    return failed(
      `The backend server did not respond at ${API_BASE_URL}. Ensure the FastAPI server is running with 'uvicorn app.main:app --port 8000'. (${message})`
    );
  }
}

// Programs that ask for input keep running on the server while the student answers.

export const startLiveRun = (request: RunRequest) => submit<LiveState>('/runs/live', request, 'The program could not be started.');

export async function followLiveRun(id: string, after: number, waiting: boolean): Promise<Result<LiveState>> {
  try {
    const response = await send(`/runs/live/${idSegment(id)}?after=${after}&waiting=${waiting}`);
    return response.ok ? { data: await response.json() } : { error: 'No news from the program.' };
  } catch {
    return { error: NO_SERVER };
  }
}

const tellLiveRun = async (id: string, path: string, body?: object, method = 'POST'): Promise<boolean> => {
  try {
    return (await send(`/runs/live/${idSegment(id)}${path}`, body, method)).ok;
  } catch {
    return false;
  }
};
export const typeIntoLiveRun = (id: string, text: string) => tellLiveRun(id, '/input', { text });
export const endLiveInput = (id: string) => tellLiveRun(id, '/end-input');
export const stopLiveRun = (id: string) => tellLiveRun(id, '', undefined, 'DELETE');

// --- Attempts and hints ---

export interface FailedRun {
  language: string;
  source: string;
  code: string;
  error_text: string;
  timed_out?: boolean;
  assignment_id?: string | null;
  stdin?: string | null;
  expected_output?: string | null;
  contradicts_label?: boolean;
}

export const createAttempt = (run: FailedRun) => authed<Attempt>(() => send('/attempts', run), asJson);

/**
 * The student edited the program and it still fails. The backend keeps the hint level when the
 * mistake is the same, and starts a new attempt when it is a different one.
 */
export const updateAttemptCode = (attemptId: string, run: FailedRun) =>
  authed<Attempt>(async () => send(`/attempts/${idSegment(attemptId)}/code`, run), asJson);

export const requestNextHint = (attemptId: string) =>
  authed<UnlockedHint>(async () => send(`/attempts/${idSegment(attemptId)}/hint`, undefined, 'POST'), asJson);

export const resolveAttempt = async (attemptId: string, reflection?: string): Promise<boolean> =>
  Boolean(await authed(async () => send(`/attempts/${idSegment(attemptId)}/resolve`, { reflection: reflection || null }), asDone));

export const sendHintFeedback = async (hintId: string, helpful: boolean): Promise<boolean> =>
  Boolean(await authed(async () => send(`/hints/${idSegment(hintId)}/feedback`, { helpful }), asDone));

// --- Accounts ---

async function startSession(path: string, form: object, refused: string): Promise<Result<AuthResponse>> {
  const result = await submit<AuthResponse>(path, form, refused);
  if (result.data) setStoredToken(result.data.access_token);
  return result;
}

export const registerUser = (form: { name: string; email: string; password: string; role: UserRole; join_code?: string }) =>
  startSession('/auth/register', form, 'Could not create account.');

export const loginUser = (form: { email: string; password: string }) =>
  startSession('/auth/login', form, 'Invalid email or password.');

export async function logoutUser(): Promise<void> {
  try {
    await send('/auth/logout', undefined, 'POST');
  } finally {
    setStoredToken(null);
  }
}

export async function fetchCurrentUser(): Promise<User | null> {
  if (!getStoredToken()) return null;
  try {
    const response = await send('/me');
    if (response.ok) return await response.json();
    // Opening the page with an old session is normal, so this does not report an ended session.
    if (response.status === 401) setStoredToken(null);
    return null;
  } catch {
    return null;
  }
}

export const fetchMyProgress = () => authed<ProgressDashboard>(() => send('/me/progress'), asJson);

// --- Classes and assignments ---

export const fetchClasses = async () => (await authed<ClassSummary[]>(() => send('/classes'), asJson)) ?? [];

export const createClass = (name: string) => submit<ClassSummary>('/classes', { name }, 'Could not create class.');

export const joinClass = (joinCode: string) =>
  submit<ClassSummary>('/classes/join', { join_code: joinCode }, 'Could not join class.');

export const fetchAssignments = async (classId?: string) =>
  (await authed<Assignment[]>(async () => send(`/assignments${classId ? `?class_id=${idSegment(classId)}` : ''}`), asJson)) ?? [];

export const createAssignment = (form: {
  class_id: string;
  title: string;
  language: string;
  description: string;
  starter_code: string;
  reference_solution?: string;
  constraints: string;
  max_level_allowed: number;
}) => submit<Assignment>('/assignments', form, 'Could not save assignment.');

export const fetchClassDashboard = (classId: string) =>
  authed<ClassDashboard>(async () => send(`/classes/${idSegment(classId)}/dashboard`), asJson);

export const fetchClassAttemptDetail = (classId: string, attemptId: string) =>
  authed<ClassAttemptDetail>(async () => send(`/classes/${idSegment(classId)}/attempts/${idSegment(attemptId)}`), asJson);

export async function downloadClassCsv(classId: string, className: string): Promise<boolean> {
  const file = await authed(
    async () => send(`/classes/${idSegment(classId)}/export`),
    (response) => response.blob()
  );
  if (!file) return false;
  saveFile(file, `socracode-${className.toLowerCase().replace(/[^a-z0-9]+/g, '-') || classId}.csv`);
  return true;
}

/** Let the browser download something as a file. */
export function saveFile(content: Blob, fileName: string): void {
  const url = URL.createObjectURL(content);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}
