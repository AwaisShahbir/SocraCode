import { describe, expect, it, vi } from 'vitest';
import {
  apiBaseFor,
  fetchClassDashboard,
  isSignedIn,
  loginUser,
  requestNextHint,
  SESSION_ENDED_EVENT,
} from '../src/lib/api';

describe('api client security helpers', () => {
  it('forgets an ended session and tells the app', async () => {
    const onEnded = vi.fn();
    window.addEventListener(SESSION_ENDED_EVENT, onEnded);
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 401 }));
    expect(await requestNextHint('att-1')).toBeNull();
    expect(isSignedIn()).toBe(false);
    expect(onEnded).toHaveBeenCalledTimes(1);
    window.removeEventListener(SESSION_ENDED_EVENT, onEnded);
    fetchSpy.mockRestore();
  });

  it('keeps nothing about the session where scripts can read it', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ user: { id: 'u1' } }), { status: 200 }));
    await loginUser({ email: 'a@example.com', password: 'x' });
    expect(isSignedIn()).toBe(true);
    expect(Object.keys(localStorage)).toEqual([]);
    expect(fetchSpy.mock.calls[0][1]).toMatchObject({ credentials: 'include' });
    fetchSpy.mockRestore();
  });

  it('gives a server on this computer the same name as the page', () => {
    expect(apiBaseFor('http://127.0.0.1:8080', 'localhost')).toBe('http://localhost:8080');
    expect(apiBaseFor('/api/', 'example.com')).toBe('/api');
    expect(apiBaseFor('https://api.example.com', 'localhost')).toBe('https://api.example.com');
  });

  it('rejects path-traversal identifiers without calling fetch', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch');
    const res1 = await requestNextHint('../admin/secret');
    const res2 = await fetchClassDashboard('class/../../escape');
    expect(res1).toBeNull();
    expect(res2).toBeNull();
    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });
});
