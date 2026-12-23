import { buildPrivacySafeAttemptPayload } from './privacy';
import type { Assignment, Attempt, AuthResponse, ClassPreview, SupportedLanguage, UnlockedHint, User } from './types';

export interface TokenStore {
  getToken(): Promise<string | undefined>;
  setToken(token: string | undefined): Promise<void>;
}

export class ApiClientError extends Error {
  readonly statusCode?: number;

  constructor(message: string, statusCode?: number) {
    super(message);
    this.name = 'ApiClientError';
    this.statusCode = statusCode;
  }
}

export class SocraCodeApiClient {
  private readonly getBaseUrl: () => string;
  private readonly tokenStore: TokenStore;
  private readonly fetchImpl: typeof fetch;

  constructor(options: {
    getBaseUrl: () => string;
    tokenStore: TokenStore;
    fetchImpl?: typeof fetch;
  }) {
    this.getBaseUrl = options.getBaseUrl;
    this.tokenStore = options.tokenStore;
    this.fetchImpl = options.fetchImpl ?? fetch;
  }

  private normalizeBaseUrl(): string {
    let url = this.getBaseUrl().trim();
    while (url.endsWith('/')) {
      url = url.slice(0, -1);
    }
    return url;
  }

  private async requestJson<T>(
    path: string,
    init: {
      method?: string;
      body?: unknown;
      requireAuthHeader?: boolean;
    } = {}
  ): Promise<T> {
    const baseUrl = this.normalizeBaseUrl();
    const token = await this.tokenStore.getToken();
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      // Asks for a token, which is kept in VS Code's secret storage. Web pages get a cookie instead.
      'X-SocraCode-Client': 'extension',
    };
    if (token && init.requireAuthHeader !== false) {
      headers.Authorization = `Bearer ${token}`;
    }

    let response: Response;
    try {
      response = await this.fetchImpl(`${baseUrl}${path}`, {
        method: init.method ?? 'GET',
        headers,
        body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
        signal: AbortSignal.timeout(10000),
      });
    } catch {
      throw new ApiClientError(
        `The server at ${baseUrl} did not respond. Check your internet connection and the server address in the SocraCode settings, then try again.`
      );
    }

    const parsedBody = (await response.json().catch(() => ({}))) as Record<string, unknown>;
    if (!response.ok) {
      const detail =
        typeof parsedBody.detail === 'string'
          ? parsedBody.detail
          : `Request failed with status ${response.status}.`;
      if (response.status === 401 && token) {
        await this.tokenStore.setToken(undefined);
      }
      throw new ApiClientError(detail, response.status);
    }

    return parsedBody as T;
  }

  async checkHealth(): Promise<boolean> {
    try {
      await this.requestJson<{ status?: string }>('/health', { requireAuthHeader: false });
      return true;
    } catch {
      return false;
    }
  }

  async login(email: string, password: string): Promise<AuthResponse> {
    const res = await this.requestJson<AuthResponse>('/auth/login', {
      method: 'POST',
      body: { email, password },
      requireAuthHeader: false,
    });
    await this.tokenStore.setToken(res.access_token);
    return res;
  }

  async logout(): Promise<void> {
    try {
      await this.requestJson<{ status?: string }>('/auth/logout', { method: 'POST' });
    } catch {
      // Ignore network errors while signing out locally
    } finally {
      await this.tokenStore.setToken(undefined);
    }
  }

  async isSignedIn(): Promise<boolean> {
    return Boolean(await this.tokenStore.getToken());
  }

  async getCurrentUser(): Promise<User | null> {
    const token = await this.tokenStore.getToken();
    if (!token) {
      return null;
    }
    try {
      return await this.requestJson<User>('/me');
    } catch (err) {
      if (err instanceof ApiClientError && err.statusCode === 401) {
        return null;
      }
      return null;
    }
  }

  /** Assignments of the student's classes. The server never includes the reference solution. */
  async listAssignments(): Promise<Assignment[]> {
    return this.requestJson<Assignment[]>('/assignments');
  }

  async lookUpClass(joinCode: string): Promise<ClassPreview> {
    return this.requestJson<ClassPreview>('/classes/lookup', { method: 'POST', body: { join_code: joinCode } });
  }

  async joinClass(joinCode: string): Promise<{ name: string }> {
    return this.requestJson<{ name: string }>('/classes/join', { method: 'POST', body: { join_code: joinCode } });
  }

  async createAttempt(params: {
    language: SupportedLanguage;
    code: string;
    errorText: string;
    timedOut: boolean;
    assignmentId?: string;
    previousAttemptId?: string;
    stdin?: string;
    expectedOutput?: string;
    contradictsLabel?: boolean;
  }): Promise<Attempt> {
    const payload = buildPrivacySafeAttemptPayload({
      language: params.language,
      code: params.code,
      errorText: params.errorText,
      timedOut: params.timedOut,
      assignmentId: params.assignmentId,
      stdin: params.stdin,
      expectedOutput: params.expectedOutput,
      contradictsLabel: params.contradictsLabel,
    });
    // An edited program with the same mistake keeps its hint level; the backend decides.
    const path = params.previousAttemptId
      ? `/attempts/${encodeURIComponent(params.previousAttemptId)}/code`
      : '/attempts';
    return this.requestJson<Attempt>(path, {
      method: 'POST',
      body: payload,
    });
  }

  async requestNextHint(attemptId: string): Promise<UnlockedHint> {
    return this.requestJson<UnlockedHint>(`/attempts/${encodeURIComponent(attemptId)}/hint`, {
      method: 'POST',
    });
  }

  async resolveAttempt(attemptId: string, reflection?: string): Promise<void> {
    await this.requestJson<Record<string, unknown>>(
      `/attempts/${encodeURIComponent(attemptId)}/resolve`,
      {
        method: 'POST',
        body: { reflection: reflection?.trim() ? reflection.trim() : null },
      }
    );
  }

  async sendHintFeedback(hintId: string, helpful: boolean): Promise<void> {
    await this.requestJson<Record<string, unknown>>(
      `/hints/${encodeURIComponent(hintId)}/feedback`,
      {
        method: 'POST',
        body: { helpful },
      }
    );
  }
}
