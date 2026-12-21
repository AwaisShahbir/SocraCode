import { describe, expect, it, vi } from 'vitest';
import {
  fetchClassDashboard,
  getOrCreateGuestId,
  requestNextHint,
} from '../src/lib/api';

describe('api client security helpers', () => {
  it('generates a persistent guest id prefixed with guest-', () => {
    localStorage.clear();
    const first = getOrCreateGuestId();
    const second = getOrCreateGuestId();
    expect(first.startsWith('guest-')).toBe(true);
    expect(second).toBe(first);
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
