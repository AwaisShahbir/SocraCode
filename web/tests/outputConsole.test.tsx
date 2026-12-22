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
});
