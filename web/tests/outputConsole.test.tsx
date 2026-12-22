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
});
