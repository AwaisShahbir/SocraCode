import * as assert from 'node:assert/strict';
import test from 'node:test';
import { ApiClientError, SocraCodeApiClient, type TokenStore } from '../src/apiClient';

function createMemoryTokenStore(initial?: string): TokenStore & { readRaw: () => string | undefined } {
  let token = initial;
  return {
    getToken: async () => token,
    setToken: async (next: string | undefined) => {
      token = next;
    },
    readRaw: () => token,
  };
}

test('createAttempt sends source=extension and only code + error_text payload', async () => {
  const calls: Array<{ url: string; method?: string; body?: Record<string, unknown>; headers: Record<string, string> }> = [];
  const store = createMemoryTokenStore();

  const mockFetch = (async (input: string | URL | Request, init?: RequestInit) => {
    const parsedBody = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined;
    calls.push({
      url: String(input),
      method: init?.method,
      body: parsedBody,
      headers: (init?.headers ?? {}) as Record<string, string>,
    });
    return new Response(
      JSON.stringify({
        id: 'att-ext-1',
        language: 'python',
        source: 'extension',
        category: 'undefined_name',
        concept: 'Variable Scope & Naming',
        buggy_line: 1,
        confidence: 0.99,
        current_level: 0,
        max_level_allowed: 5,
        started_at: '2026-12-03T15:00:00Z',
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } }
    );
  }) as typeof fetch;

  const client = new SocraCodeApiClient({
    getBaseUrl: () => 'http://127.0.0.1:8000/',
    tokenStore: store,
    getGuestId: () => 'guest-ext-abc',
    fetchImpl: mockFetch,
  });

  const attempt = await client.createAttempt({
    language: 'python',
    code: 'print(total)',
    errorText: "NameError: name 'total' is not defined",
    timedOut: false,
  });

  assert.equal(attempt.id, 'att-ext-1');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'http://127.0.0.1:8000/attempts');
  assert.equal(calls[0].body?.source, 'extension');
  assert.equal(calls[0].body?.user_id, 'guest-ext-abc');
  assert.deepEqual(Object.keys(calls[0].body ?? {}).sort(), [
    'code',
    'error_text',
    'language',
    'source',
    'timed_out',
    'user_id',
  ]);
});

test('login stores Bearer token and clears it on 401 expiry', async () => {
  const store = createMemoryTokenStore();
  let mode: 'login' | 'unauthorized' = 'login';

  const mockFetch = (async () => {
    if (mode === 'login') {
      return new Response(
        JSON.stringify({
          user: {
            id: 'u-1',
            name: 'Awais',
            email: 'awais@example.edu',
            role: 'student',
            created_at: '2026-12-03T00:00:00Z',
          },
          access_token: 'tok-secret-123',
          token_type: 'bearer',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(JSON.stringify({ detail: 'Invalid session' }), {
      status: 401,
      headers: { 'Content-Type': 'application/json' },
    });
  }) as typeof fetch;

  const client = new SocraCodeApiClient({
    getBaseUrl: () => 'http://127.0.0.1:8000',
    tokenStore: store,
    getGuestId: () => 'guest-ext-abc',
    fetchImpl: mockFetch,
  });

  const auth = await client.login('awais@example.edu', 'pass123');
  assert.equal(auth.user.name, 'Awais');
  assert.equal(store.readRaw(), 'tok-secret-123');

  mode = 'unauthorized';
  const me = await client.getCurrentUser();
  assert.equal(me, null);
  assert.equal(store.readRaw(), undefined);
});

test('requestNextHint throws helpful ApiClientError on unreachable server', async () => {
  const store = createMemoryTokenStore();
  const mockFetch = (async () => {
    throw new Error('ECONNREFUSED');
  }) as typeof fetch;

  const client = new SocraCodeApiClient({
    getBaseUrl: () => 'http://127.0.0.1:8000',
    tokenStore: store,
    getGuestId: () => 'guest-ext-abc',
    fetchImpl: mockFetch,
  });

  await assert.rejects(
    () => client.requestNextHint('att-1'),
    (err: unknown) => err instanceof ApiClientError && /Your code stays on your machine/i.test(err.message)
  );
});

test('createAttempt sends an edited program to the existing attempt', async () => {
  const urls: string[] = [];
  const client = new SocraCodeApiClient({
    getBaseUrl: () => 'http://127.0.0.1:8000',
    tokenStore: createMemoryTokenStore(),
    getGuestId: () => 'guest-ext-abc',
    fetchImpl: (async (input: string | URL | Request) => {
      urls.push(String(input));
      return new Response(JSON.stringify({ id: 'att-1', current_level: 2 }), { status: 200 });
    }) as typeof fetch,
  });
  const attempt = await client.createAttempt({
    language: 'python',
    code: 'print(totl)',
    errorText: "NameError: name 'totl' is not defined",
    timedOut: false,
    previousAttemptId: 'att-1',
  });
  assert.equal(attempt.current_level, 2);
  assert.deepEqual(urls, ['http://127.0.0.1:8000/attempts/att-1/code']);
});
