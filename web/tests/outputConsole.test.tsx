import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { OutputConsole } from '../src/features/output/OutputConsole';

afterEach(cleanup);

describe('OutputConsole', () => {
  it('shows stderr tab automatically when a run fails with no stdout', () => {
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
        onClear={vi.fn()}
      />
    );

    expect(screen.getByText(/SyntaxError: expected ':'/i)).toBeTruthy();
  });

  it('forwards stdin changes and invokes onClear', () => {
    const onStdinChange = vi.fn();
    const onClear = vi.fn();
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
        onClear={onClear}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: /Stdin/i }));
    fireEvent.change(screen.getByLabelText(/Standard input/i), {
      target: { value: '42\n' },
    });
    expect(onStdinChange).toHaveBeenCalledWith('42\n');

    fireEvent.click(screen.getByTitle(/Clear Console Output/i));
    expect(onClear).toHaveBeenCalledTimes(1);
  });
});
