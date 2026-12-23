import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EXAMPLES } from '../src/features/practice/examples';
import { PracticeGuide } from '../src/features/practice/PracticeGuide';

afterEach(cleanup);

describe('PracticeGuide', () => {
  it('starts with examples for the language in the editor and can show another one', () => {
    render(<PracticeGuide language="python" onOpenExample={vi.fn()} onOpenTour={vi.fn()} />);
    expect(screen.getByText('Average mark')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Java' }));
    expect(screen.queryByText('Average mark')).toBeNull();
    expect(screen.getByText('List the scores')).toBeTruthy();
  });

  it('links to the VS Code extension', () => {
    render(<PracticeGuide language="python" onOpenExample={vi.fn()} onOpenTour={vi.fn()} />);
    const link = screen.getByRole('link', { name: /Get the extension/ });
    expect(link.getAttribute('href')).toContain('itemName=AwaisShabbir.socracode-vscode');
  });

  it('opens the chosen program', () => {
    const onOpenExample = vi.fn();
    render(<PracticeGuide language="cpp" onOpenExample={onOpenExample} onOpenTour={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Open example: Book count' }));
    expect(onOpenExample).toHaveBeenCalledWith(EXAMPLES.find((e) => e.id === 'cpp-books'));
  });
});
