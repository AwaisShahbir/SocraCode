import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { OutputConsole } from '../src/features/output/OutputConsole';

afterEach(cleanup);

describe('OutputConsole', () => {
  it('opens the errors tab when a run fails', () => {
    render(
      <OutputConsole
        result={{
          stdout: '',
          stderr: "SyntaxError: expected ':'",
          exit_code: 1,
          duration_ms: 42,
          timed_out: false,
        }}
        isRunning={false}
        onClear={vi.fn()}
        stdinValue=""
        onStdinChange={vi.fn()}
      />
    );

    expect(screen.getByText(/SyntaxError: expected ':'/i)).toBeTruthy();
  });

  it('passes on program input', () => {
    const onStdinChange = vi.fn();
    render(
      <OutputConsole
        result={{
          stdout: 'ok',
          stderr: '',
          exit_code: 0,
          duration_ms: 12,
          timed_out: false,
        }}
        isRunning={false}
        onClear={vi.fn()}
        stdinValue=""
        onStdinChange={onStdinChange}
      />
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Input' }));
    fireEvent.change(screen.getByLabelText(/Program input/i), {
      target: { value: '42\n' },
    });
    expect(onStdinChange).toHaveBeenCalledWith('42\n');
  });

  it('can clear the last result', () => {
    const onClear = vi.fn();
    render(
      <OutputConsole
        result={{ stdout: 'hello', stderr: '', exit_code: 0, duration_ms: 42, timed_out: false }}
        isRunning={false}
        onClear={onClear}
        stdinValue=""
        onStdinChange={vi.fn()}
      />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Clear the output' }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });

  it('lets the student answer a running program', () => {
    const live = { events: [{ kind: 'out' as const, text: 'First number: ' }], waiting: true, onAnswer: vi.fn(), onEndInput: vi.fn(), onStop: vi.fn() };
    render(<OutputConsole result={null} isRunning live={live} onClear={vi.fn()} stdinValue="" onStdinChange={vi.fn()} />);
    expect(screen.getByText('Waiting for your answer')).toBeTruthy();
    const field = screen.getByLabelText('Your answer to the program');
    expect(document.activeElement).toBe(field);
    fireEvent.change(field, { target: { value: '8' } });
    fireEvent.keyDown(field, { key: 'Enter' });
    expect(live.onAnswer).toHaveBeenCalledWith('8');
    expect((field as HTMLInputElement).value).toBe('');
    fireEvent.keyDown(field, { key: 'd', ctrlKey: true });
    expect(live.onEndInput).toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }));
    expect(live.onStop).toHaveBeenCalled();
  });

  it('asks whether a clean result is right, and starts the expected output from it', () => {
    const onExpectedChange = vi.fn();
    const result = { stdout: 'Best: 70\n', stderr: '', exit_code: 0, duration_ms: 5, timed_out: false };
    const console = (extra: object, expected = '') => (
      <OutputConsole result={{ ...result, ...extra }} isRunning={false} onClear={vi.fn()} stdinValue="" onStdinChange={vi.fn()} expectedValue={expected} onExpectedChange={onExpectedChange} />
    );
    const { rerender } = render(console({}));
    fireEvent.click(screen.getByRole('button', { name: 'No, get help' }));
    expect(onExpectedChange).toHaveBeenCalledWith('Best: 70\n');
    expect(screen.getByLabelText(/Expected output/)).toBeTruthy();

    rerender(console({}, 'Best: 90'));
    expect(screen.queryByText('Is this the result you wanted?')).toBeNull();
    rerender(console({ exit_code: 1, stderr: 'Error' }));
    expect(screen.queryByText('Is this the result you wanted?')).toBeNull();
    rerender(console({}));
    fireEvent.click(screen.getByRole('button', { name: 'Yes' }));
  });
});
