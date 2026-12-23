import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SettingsPage } from '../src/features/settings/SettingsPage';
import { keysOf, saveShortcuts, shortcutProblem, USUAL_SHORTCUTS } from '../src/lib/shortcuts';
import type { User } from '../src/types/runner';

const STUDENT: User = { id: 'u1', name: 'Sam', email: 'sam@example.com', role: 'student', created_at: '2026-01-01T00:00:00Z' };

function show(user: User | null = STUDENT) {
  const on = { onHistoryDeleted: vi.fn(), onAccountDeleted: vi.fn(), onOpenAuth: vi.fn() };
  render(
    <SettingsPage user={user} themeMode="system" onThemeChange={vi.fn()} fontSize={14} fontSizes={[14, 16]} onFontSizeChange={vi.fn()} {...on} />
  );
  return on;
}

afterEach(() => {
  cleanup();
  saveShortcuts(USUAL_SHORTCUTS);
  vi.restoreAllMocks();
});

const press = (init: KeyboardEventInit) => new KeyboardEvent('keydown', init);

describe('shortcuts', () => {
  it('names keys the same way on every keyboard', () => {
    expect(keysOf(press({ key: 'Enter', code: 'Enter', ctrlKey: true }))).toBe('Ctrl + Enter');
    expect(keysOf(press({ key: 'Enter', code: 'Enter', metaKey: true }))).toBe('Ctrl + Enter');
    expect(keysOf(press({ key: 'H', code: 'KeyH', ctrlKey: true, shiftKey: true }))).toBe('Ctrl + Shift + H');
    expect(keysOf(press({ key: '!', code: 'Digit1', altKey: true, shiftKey: true }))).toBe('Alt + Shift + 1');
    expect(keysOf(press({ key: 'Control', code: 'ControlLeft', ctrlKey: true }))).toBeNull();
  });

  it('refuses keys that are needed for something else', () => {
    const problem = (keys: string) => shortcutProblem(keys, 'run', USUAL_SHORTCUTS);
    for (const keys of ['R', 'Shift + A', 'Enter', 'Ctrl + C', 'Ctrl + W', 'F5', 'Ctrl + Alt + Q', 'Ctrl + Shift + H']) {
      expect(problem(keys), keys).toBeTruthy();
    }
    for (const keys of ['F8', 'Alt + R', 'Ctrl + Enter', 'Ctrl + Shift + Enter']) expect(problem(keys), keys).toBeNull();
  });
});

describe('SettingsPage', () => {
  it('records a new shortcut, refuses a taken one and restores the usual ones', () => {
    show();
    fireEvent.click(screen.getByRole('button', { name: 'Change the shortcut: Run your code' }));
    fireEvent.keyDown(window, { key: 's', code: 'KeyS', ctrlKey: true });
    expect(screen.getByText(/already used by the browser/)).toBeTruthy();
    fireEvent.keyDown(window, { key: 'F8', code: 'F8' });
    expect(screen.getByText('F8')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Use the usual shortcuts' }));
    expect(screen.getByText('Ctrl + Enter')).toBeTruthy();
  });

  it('deletes nothing until it is confirmed', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }));
    const on = show();
    fireEvent.click(screen.getByRole('button', { name: 'Delete history' }));
    fireEvent.click(screen.getByRole('button', { name: 'Keep it' }));
    expect(fetchSpy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Delete history' }));
    fireEvent.click(screen.getAllByRole('button', { name: 'Delete history' })[1]);
    await waitFor(() => expect(on.onHistoryDeleted).toHaveBeenCalledTimes(1));
    expect(String(fetchSpy.mock.calls[0][0])).toContain('/me/history');
  });

  it('keeps the account when the password is wrong', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ detail: 'The password is not correct.' }), { status: 403 }));
    const on = show();
    fireEvent.click(screen.getByRole('button', { name: 'Delete account' }));
    fireEvent.change(screen.getByLabelText('Your password'), { target: { value: 'x' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'Delete account' })[1]);
    expect((await screen.findByRole('alert')).textContent).toBe('The password is not correct.');
    expect(on.onAccountDeleted).not.toHaveBeenCalled();
  });

  it('works without an account, but then has no data to delete', () => {
    show(null);
    expect(screen.queryByRole('button', { name: 'Delete account' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeTruthy();
  });
});
