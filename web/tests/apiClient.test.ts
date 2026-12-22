import { describe, expect, it, vi } from 'vitest';
import {
  fetchClassDashboard,
  getStoredToken,
  requestNextHint,
  SESSION_ENDED_EVENT,
  setStoredToken,
} from '../src/lib/api';

describe('api client security helpers', () => {
  it('forgets an ended session and tells the app', async () => {
    setStoredToken('old-token');
    const onEnded = vi.fn();
    window.addEventListener(SESSION_ENDED_EVENT, onEnded);
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 401 }));
    expect(await requestNextHint('att-1')).toBeNull();
    expect(getStoredToken()).toBeNull();
    expect(onEnded).toHaveBeenCalledTimes(1);
    window.removeEventListener(SESSION_ENDED_EVENT, onEnded);
    fetchSpy.mockRestore();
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
