import type {
  Assignment,
  Attempt,
  AuthResponse,
  ClassAttemptDetail,
  ClassDashboard,
  ClassSummary,
  ProgressDashboard,
  RunRequest,
  RunResult,
  UnlockedHint,
  User,
  UserRole,
} from '../types/runner';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
const TOKEN_KEY = 'socracode_token';
const GUEST_ID_KEY = 'socracode_guest_id';

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

const SAFE_ID_PATTERN = /^[A-Za-z0-9_-]{1,128}$/;

function safePathSegment(value: string, label: string): string {
  const trimmed = value.trim();
  if (!SAFE_ID_PATTERN.test(trimmed)) {
    throw new Error(`Invalid ${label}`);
  }
  return encodeURIComponent(trimmed);
}

function buildApiUrl(path: string, queryParams?: Record<string, string>): string {
  const base = new URL(API_BASE_URL);
  const resolved = new URL(path, base);
  if (resolved.origin !== base.origin) {
    throw new Error('Blocked cross-origin API request');
  }
  if (queryParams) {
    for (const [k, v] of Object.entries(queryParams)) {
      resolved.searchParams.set(k, v);
    }
  }
  return resolved.toString();
}

function generateCryptoHex(byteLength: number): string {
  const bytes = new Uint8Array(byteLength);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export function getOrCreateGuestId(): string {
  try {
    let existing = localStorage.getItem(GUEST_ID_KEY);
    if (!existing) {
      const rand =
        typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : generateCryptoHex(16);
      existing = `guest-${rand}`;
      localStorage.setItem(GUEST_ID_KEY, existing);
    }
    return existing;
  } catch {
    return 'guest-local';
  }
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...extra,
  };
  const token = getStoredToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

export async function executeRun(request: RunRequest): Promise<RunResult> {
  try {
    const response = await fetch(`${API_BASE_URL}/runs`, {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      const detail = errorData.detail || `Server returned error (${response.status})`;
      return {
        stdout: '',
        stderr: `Server Error: ${detail}`,
        exit_code: -1,
        duration_ms: 0,
        timed_out: false,
      };
    }

    return await response.json();
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : 'Unknown network failure';
    return {
      stdout: '',
      stderr: `The backend server did not respond at ${API_BASE_URL}. Ensure the FastAPI server is running with 'uvicorn app.main:app --port 8000'. (${message})`,
      exit_code: -1,
      duration_ms: 0,
      timed_out: false,
    };
  }
}

export async function createAttempt(params: {
  language: string;
  source: string;
  code: string;
  error_text: string;
  timed_out?: boolean;
  assignment_id?: string | null;
  user_id?: string | null;
  stdin?: string | null;
  expected_output?: string | null;
}): Promise<Attempt | null> {
  return sendProgram('/attempts', params);
}

/**
 * The student edited the program and it still fails. The backend keeps the hint level when the
 * mistake is the same, and starts a new attempt when it is a different one.
 */
export async function updateAttemptCode(
  attemptId: string,
  params: Parameters<typeof createAttempt>[0]
): Promise<Attempt | null> {
  try {
    return await sendProgram(`/attempts/${safePathSegment(attemptId, 'attemptId')}/code`, params);
  } catch {
    return null;
  }
}

async function sendProgram(
  path: string,
  params: Parameters<typeof createAttempt>[0]
): Promise<Attempt | null> {
  try {
    const token = getStoredToken();
    const payload = {
      ...params,
      user_id: token ? undefined : params.user_id || getOrCreateGuestId(),
    };
    const response = await fetch(buildApiUrl(path), {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      return null;
    }
    return await response.json();
  } catch {
    return null;
  }
}

export async function requestNextHint(attemptId: string): Promise<UnlockedHint | null> {
  try {
    const safeAttemptId = safePathSegment(attemptId, 'attemptId');
    const response = await fetch(buildApiUrl(`/attempts/${safeAttemptId}/hint`), {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
    });

    if (!response.ok) {
      return null;
    }
    return await response.json();
  } catch {
    return null;
  }
}

export async function resolveAttempt(attemptId: string, reflection?: string): Promise<boolean> {
  try {
    const safeAttemptId = safePathSegment(attemptId, 'attemptId');
    const response = await fetch(buildApiUrl(`/attempts/${safeAttemptId}/resolve`), {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify({ reflection: reflection || null }),
    });
    return response.ok;
  } catch {
    return false;
  }
}

export async function sendHintFeedback(hintId: string, helpful: boolean): Promise<boolean> {
  try {
    const safeHintId = safePathSegment(hintId, 'hintId');
    const response = await fetch(buildApiUrl(`/hints/${safeHintId}/feedback`), {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify({ helpful }),
    });
    return response.ok;
  } catch {
    return false;
  }
}

// --- Auth ---

export async function registerUser(params: {
  name: string;
  email: string;
  password: string;
  role: UserRole;
  join_code?: string;
}): Promise<{ data?: AuthResponse; error?: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/auth/register`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      return { error: body.detail || 'Could not create account.' };
    }
    const data = body as AuthResponse;
    setStoredToken(data.access_token);
    return { data };
  } catch {
    return { error: 'The server did not respond. Check that the backend is running.' };
  }
}

export async function loginUser(params: {
  email: string;
  password: string;
}): Promise<{ data?: AuthResponse; error?: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      return { error: body.detail || 'Invalid email or password.' };
    }
    const data = body as AuthResponse;
    setStoredToken(data.access_token);
    return { data };
  } catch {
    return { error: 'The server did not respond. Check that the backend is running.' };
  }
}

export async function logoutUser(): Promise<void> {
  try {
    await fetch(`${API_BASE_URL}/auth/logout`, {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
    });
  } finally {
    setStoredToken(null);
  }
}

export async function fetchCurrentUser(): Promise<User | null> {
  const token = getStoredToken();
  if (!token) return null;
  try {
    const response = await fetch(`${API_BASE_URL}/me`, {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) {
      if (response.status === 401) setStoredToken(null);
      return null;
    }
    return await response.json();
  } catch {
    return null;
  }
}

// --- Student Progress ---

export async function fetchMyProgress(): Promise<ProgressDashboard | null> {
  try {
    const token = getStoredToken();
    const url = token
      ? buildApiUrl('/me/progress')
      : buildApiUrl('/me/progress', {
          guest_id: safePathSegment(getOrCreateGuestId(), 'guestId'),
        });
    const response = await fetch(url, {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

// --- Classes & Assignments ---

export async function fetchClasses(): Promise<ClassSummary[]> {
  try {
    const response = await fetch(`${API_BASE_URL}/classes`, {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) return [];
    return await response.json();
  } catch {
    return [];
  }
}

export async function createClass(name: string): Promise<{ data?: ClassSummary; error?: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/classes`, {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify({ name }),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      return { error: body.detail || 'Could not create class.' };
    }
    return { data: body as ClassSummary };
  } catch {
    return { error: 'Network error while creating class.' };
  }
}

export async function joinClass(joinCode: string): Promise<{ data?: ClassSummary; error?: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/classes/join`, {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify({ join_code: joinCode }),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      return { error: body.detail || 'Could not join class.' };
    }
    return { data: body as ClassSummary };
  } catch {
    return { error: 'Network error while joining class.' };
  }
}

export async function fetchAssignments(classId?: string): Promise<Assignment[]> {
  try {
    const url = classId
      ? buildApiUrl('/assignments', { class_id: safePathSegment(classId, 'classId') })
      : buildApiUrl('/assignments');
    const response = await fetch(url, {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) return [];
    return await response.json();
  } catch {
    return [];
  }
}

export async function createAssignment(params: {
  class_id: string;
  title: string;
  language: string;
  description: string;
  starter_code: string;
  reference_solution?: string;
  constraints: string;
  max_level_allowed: number;
}): Promise<{ data?: Assignment; error?: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/assignments`, {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify(params),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      return { error: body.detail || 'Could not save assignment.' };
    }
    return { data: body as Assignment };
  } catch {
    return { error: 'Network error while saving assignment.' };
  }
}

export async function fetchClassDashboard(classId: string): Promise<ClassDashboard | null> {
  try {
    const safeClassId = safePathSegment(classId, 'classId');
    const response = await fetch(buildApiUrl(`/classes/${safeClassId}/dashboard`), {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

export async function fetchClassAttemptDetail(
  classId: string,
  attemptId: string
): Promise<ClassAttemptDetail | null> {
  try {
    const safeClassId = safePathSegment(classId, 'classId');
    const safeAttemptId = safePathSegment(attemptId, 'attemptId');
    const response = await fetch(buildApiUrl(`/classes/${safeClassId}/attempts/${safeAttemptId}`), {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

export async function downloadClassCsv(classId: string, className: string): Promise<boolean> {
  try {
    const safeClassId = safePathSegment(classId, 'classId');
    const response = await fetch(buildApiUrl(`/classes/${safeClassId}/export`), {
      credentials: 'include',
      headers: authHeaders(),
    });
    if (!response.ok) return false;
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    const safeName = className.toLowerCase().replace(/[^a-z0-9]+/g, '-');
    link.download = `socracode-${safeName || classId}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    return true;
  } catch {
    return false;
  }
}
