import { useSyncExternalStore } from 'react';

/** Keyboard shortcuts the student can change. They are remembered in this browser. */

export type ShortcutId = 'run' | 'hint';
type Shortcuts = Record<ShortcutId, string>;

export const SHORTCUTS: { id: ShortcutId; label: string }[] = [
  { id: 'run', label: 'Run your code' },
  { id: 'hint', label: 'Get the next hint' },
];
export const USUAL_SHORTCUTS: Shortcuts = { run: 'Ctrl + Enter', hint: 'Ctrl + Shift + H' };

const STORAGE_KEY = 'socracode_shortcuts';

/** Keys that the browser or the code editor needs. Taking them over would surprise people or not work at all. */
const TAKEN = new Set([
  ...[...'ACDFLNOPRSTUVWXYZ'].map((key) => `Ctrl + ${key}`),
  ...[...'CIJNPRTVWZ'].map((key) => `Ctrl + Shift + ${key}`),
  ...[...'DEF'].map((key) => `Alt + ${key}`),
  ...[...'0123456789/+-='].map((key) => `Ctrl + ${key}`),
  'Ctrl + ArrowLeft', 'Ctrl + ArrowRight', 'Ctrl + ArrowUp', 'Ctrl + ArrowDown', 'Ctrl + Home', 'Ctrl + End',
  'Ctrl + Backspace', 'Ctrl + Delete', 'Ctrl + F4', 'Ctrl + F5', 'Alt + F4', 'Alt + ArrowLeft', 'Alt + ArrowRight',
  'F1', 'F3', 'F5', 'F6', 'F7', 'F10', 'F11', 'F12',
]);

type Keys = Pick<KeyboardEvent, 'key' | 'code' | 'ctrlKey' | 'metaKey' | 'altKey' | 'shiftKey'>;

/** The keys as text, such as "Ctrl + Shift + H". Null while only Ctrl, Alt or Shift is held. */
export function keysOf(e: Keys): string | null {
  if (['Control', 'Shift', 'Alt', 'Meta', 'AltGraph', 'Dead', 'Process', 'Unidentified'].includes(e.key)) return null;
  // The place of the key helps where Shift or another alphabet changes the sign, such as "!" for Shift + 1.
  const fromPlace = e.code.match(/^(?:Key|Digit)(.)$/)?.[1];
  const key = /^[a-z]$/i.test(e.key) ? e.key.toUpperCase() : (fromPlace ?? (e.key === ' ' ? 'Space' : e.key));
  return [(e.ctrlKey || e.metaKey) && 'Ctrl', e.altKey && 'Alt', e.shiftKey && 'Shift', key].filter(Boolean).join(' + ');
}

/** Why these keys cannot be used for this action, or null when they can. */
export function shortcutProblem(keys: string, id: ShortcutId, current: Shortcuts): string | null {
  if (!/^(Ctrl|Alt) \+ /.test(keys) && !/^(Shift \+ )?F\d+$/.test(keys)) return `Add Ctrl or Alt, or use a function key. ${keys} alone is needed for typing.`;
  // On many keyboards Ctrl + Alt is the same as AltGr, which types signs such as @ and {.
  if (keys.startsWith('Ctrl + Alt')) return 'Ctrl + Alt types special signs on many keyboards. Choose other keys.';
  if (TAKEN.has(keys)) return `${keys} is already used by the browser or the editor. Choose other keys.`;
  const other = SHORTCUTS.find((item) => item.id !== id && current[item.id] === keys);
  return other ? `${keys} is already used for "${other.label}". Choose other keys.` : null;
}

function load(): Shortcuts {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}') as Partial<Shortcuts>;
    const result = { ...USUAL_SHORTCUTS };
    for (const { id } of SHORTCUTS) {
      const keys = saved[id];
      if (typeof keys === 'string' && !shortcutProblem(keys, id, { ...USUAL_SHORTCUTS, ...saved })) result[id] = keys;
    }
    return result.run === result.hint ? USUAL_SHORTCUTS : result;
  } catch {
    return USUAL_SHORTCUTS;
  }
}

let shortcuts = load();
const listeners = new Set<() => void>();

export function saveShortcuts(next: Shortcuts): void {
  shortcuts = next;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Private browsing: they last until the page closes.
  }
  listeners.forEach((tell) => tell());
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};

/** The current shortcuts. Every place that shows them follows a change. */
export const useShortcuts = (): Shortcuts => useSyncExternalStore(subscribe, () => shortcuts);
