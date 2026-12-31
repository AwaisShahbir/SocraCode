import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { App } from '../src/App';
import * as api from '../src/lib/api';

vi.mock('../src/features/editor/CodeEditor', () => ({
  CodeEditor: ({ value, code, onChange }: { value?: string; code?: string; onChange: (text: string) => void }) => (
    <textarea aria-label="code" value={value ?? code} onChange={(e) => onChange(e.target.value)} />
  ),
}));
vi.mock('../src/lib/api', async (original) => ({
  ...(await original<typeof api>()),
  isSignedIn: () => true,
  fetchCurrentUser: vi.fn(async () => ({ id: 'u', name: 'Mina', email: 'm@example.com', role: 'student' })),
  startLiveRun: vi.fn(),
  followLiveRun: vi.fn(),
  stopLiveRun: vi.fn(async () => true),
  createAttempt: vi.fn(),
  updateAttemptCode: vi.fn(),
  requestNextHint: vi.fn(),
  resolveAttempt: vi.fn(async () => true),
}));

const mocked = vi.mocked(api);
const ended = (stderr: string) => ({
  data: { id: 'r1', events: [], next: 0, waiting: false, result: { stdout: '', stderr, exit_code: 1, duration_ms: 1, timed_out: false } },
});
const asking = { data: { id: 'r2', events: [{ kind: 'out' as const, text: 'Enter your choice: ' }], next: 1, waiting: true, result: null } };
const attempt = { id: 'a1', language: 'python', source: 'web', category: 'x', concept: 'x', buggy_line: 1, confidence: 1, current_level: 0, max_level_allowed: 5, started_at: '' };

beforeEach(() => {
  localStorage.setItem('socracode_tour_seen', '1');
  window.scrollTo = vi.fn();
  window.matchMedia = vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })) as never;
  mocked.createAttempt.mockResolvedValue(attempt as never);
  mocked.requestNextHint.mockResolvedValue({ attempt_id: 'a1', hint_id: 'h1', level: 1, level_name: 'Nudge', text: 'Look at your elif line.', shown_at: '', is_last_available_level: false });
  mocked.followLiveRun.mockImplementation(() => new Promise(() => {})); // the menu waits for the student
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const type = (code: string) => fireEvent.change(screen.getByLabelText('code'), { target: { value: code } });
const runCode = () => fireEvent.click(document.getElementById('run-code-button')!);

async function failWith(error: string) {
  render(<App />);
  await waitFor(() => expect(screen.queryByText(/Sign in to use hints/)).toBeNull());
  type('choice = input("Enter your choice: ")');
  mocked.startLiveRun.mockResolvedValueOnce(ended(error) as never);
  runCode();
  fireEvent.click(await screen.findByRole('button', { name: 'Get hint' }));
  await screen.findAllByText(/Look at your elif line/);
  type('choice = input("Enter your choice: ")  # changed');
  mocked.startLiveRun.mockResolvedValueOnce(asking as never);
}

it('says that the mistake is corrected as soon as the program starts and asks', async () => {
  await failWith("  File \"solution.py\", line 1\nSyntaxError: expected ':'");
  runCode();
  expect((await screen.findAllByText(/That mistake is corrected/)).length).toBeGreaterThan(0);
  expect(mocked.resolveAttempt).toHaveBeenCalledWith('a1', '');
  expect(screen.queryAllByText(/Look at your elif line/)).toHaveLength(0);
});

it('explains a waiting program instead of showing a hint button that does nothing', async () => {
  await failWith('ValueError: list.remove(x): x not in list');
  fireEvent.click(screen.getByRole('button', { name: 'Get next hint' }));
  await screen.findByText(/The hints above are about your last run/);
  expect(screen.queryByRole('button', { name: /next hint|Getting your hint/ })).toBeNull();
  expect(mocked.resolveAttempt).not.toHaveBeenCalled(); // this mistake may still be there
  fireEvent.click(screen.getByRole('button', { name: 'Stop the program' }));
  await waitFor(() => expect(mocked.stopLiveRun).toHaveBeenCalledWith('r2'));
});
