import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HintLadderPanel } from '../src/features/ladder/HintLadderPanel';
import type { UnlockedHint } from '../src/types/runner';

afterEach(cleanup);

const makeHint = (level: number, levelName: string, text: string): UnlockedHint => ({
  attempt_id: 'att-1',
  hint_id: `hint-${level}`,
  level,
  level_name: levelName,
  text,
  shown_at: '2026-12-21T07:00:00Z',
  is_last_available_level: level >= 5,
});

const signedIn = { isExpanded: false, onToggleExpanded: vi.fn(), isSignedIn: true, hasProblem: true, onOpenAuth: vi.fn() };

describe('HintLadderPanel', () => {
  it('displays all five ladder levels with locked states when no attempt is active', () => {
    render(
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[]}
        currentLevel={0}
        maxLevelAllowed={5}
        hasActiveAttempt={false}
        isLoadingHint={false}
        onGetNextHint={vi.fn()}
        onFeedback={vi.fn()}
      />
    );

    expect(screen.getByText('Guiding question')).toBeTruthy();
    expect(screen.getByText('Concept')).toBeTruthy();
    expect(screen.getByText('Location')).toBeTruthy();
    expect(screen.getByText('Similar example')).toBeTruthy();
    expect(screen.getByText('Full solution')).toBeTruthy();
    expect(screen.getByText(/Unlocks after level 4/)).toBeTruthy();
  });

  it('calls onGetNextHint when advancing from Level 1 to Level 2', () => {
    const onGetNextHint = vi.fn();
    render(
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[makeHint(1, 'Nudge', 'Check the punctuation on your header line.')]}
        currentLevel={1}
        maxLevelAllowed={5}
        hasActiveAttempt={true}
        isLoadingHint={false}
        onGetNextHint={onGetNextHint}
        onFeedback={vi.fn()}
      />
    );

    expect(screen.getAllByText(/Check the punctuation on your header line\./i).length).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Get Next Hint/i }));
    expect(onGetNextHint).toHaveBeenCalledTimes(1);
  });

  it('requires confirmation before revealing Level 5 solution', () => {
    const onGetNextHint = vi.fn();
    render(
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[
          makeHint(1, 'Nudge', 'Hint 1'),
          makeHint(2, 'Concept', 'Hint 2'),
          makeHint(3, 'Location', 'Look closely at line 3.'),
          makeHint(4, 'Similar Example', 'Example pattern'),
        ]}
        currentLevel={4}
        maxLevelAllowed={5}
        hasActiveAttempt={true}
        isLoadingHint={false}
        onGetNextHint={onGetNextHint}
        onFeedback={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: /Show Full Solution/i }));
    expect(onGetNextHint).not.toHaveBeenCalled();

    const confirmDialog = screen.getByRole('dialog');
    expect(confirmDialog).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Keep Trying/i }));
    expect(onGetNextHint).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /Show Full Solution/i }));
    fireEvent.click(screen.getByRole('button', { name: /^Show Solution$/i }));
    expect(onGetNextHint).toHaveBeenCalledTimes(1);
  });

  it('renders both automated verified fix and teacher provided solution sections at Level 5', () => {
    render(
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[
          makeHint(1, 'Nudge', 'Hint 1'),
          makeHint(2, 'Concept', 'Hint 2'),
          makeHint(3, 'Location', 'Look closely at line 1.'),
          makeHint(4, 'Similar Example', 'Example'),
          {
            ...makeHint(5, 'Full Solution', 'Full solution'),
            solution_code: 'def add(a, b):\n    return a + b\n',
            diff_summary: 'Added missing colon',
            explanation: 'Header statements require a colon.',
            teacher_solution_code: 'def add(a, b):\n    total = a + b\n    return total\n',
            teacher_solution_note: 'Provided by your course instructor.',
          },
        ]}
        currentLevel={5}
        maxLevelAllowed={5}
        hasActiveAttempt={true}
        isLoadingHint={false}
        onGetNextHint={vi.fn()}
        onApplySolution={vi.fn()}
        onFeedback={vi.fn()}
      />
    );

    expect(screen.getByText('Corrected program')).toBeTruthy();
    expect(screen.getByText(/instructor.s solution/i)).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /Use this code in the editor/i })).toHaveLength(2);
  });

  it('asks a signed-out visitor to sign in and offers no hint button', () => {
    const onOpenAuth = vi.fn();
    render(
      <HintLadderPanel
        isExpanded={false}
        onToggleExpanded={vi.fn()}
        isSignedIn={false}
        hasProblem
        onOpenAuth={onOpenAuth}
        unlockedHints={[]}
        currentLevel={0}
        maxLevelAllowed={5}
        hasActiveAttempt={false}
        isLoadingHint={false}
        onGetNextHint={vi.fn()}
        onFeedback={vi.fn()}
      />
    );
    expect(screen.queryByRole('button', { name: /hint/i })).toBeNull();
    expect(screen.getAllByText('Sign in to unlock')).toHaveLength(5);
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(onOpenAuth).toHaveBeenCalledWith('login');
  });

  it('closes the level 5 dialog with Escape without opening the solution', () => {
    const onGetNextHint = vi.fn();
    render(
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[makeHint(4, 'Similar Example', 'Example')]}
        currentLevel={4}
        maxLevelAllowed={5}
        hasActiveAttempt
        isLoadingHint={false}
        onGetNextHint={onGetNextHint}
        onFeedback={vi.fn()}
      />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Show full solution' }));
    expect(document.activeElement?.textContent).toBe('Keep trying');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(onGetNextHint).not.toHaveBeenCalled();
  });

  it('shows the code parts of a hint as code', () => {
    render(
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[makeHint(1, 'Nudge', 'What is `i` in the last round?')]}
        currentLevel={1}
        maxLevelAllowed={5}
        hasActiveAttempt={true}
        isLoadingHint={false}
        onGetNextHint={vi.fn()}
        onFeedback={vi.fn()}
      />
    );
    expect(screen.getByText('i').tagName).toBe('CODE');
  });

  it('offers the whole program only when level 5 left other mistakes, and asks first', () => {
    const onGetWholeProgram = vi.fn();
    const panel = (hint: UnlockedHint) => (
      <HintLadderPanel
        {...signedIn}
        unlockedHints={[hint]}
        currentLevel={5}
        maxLevelAllowed={5}
        hasActiveAttempt={true}
        isLoadingHint={false}
        onGetNextHint={vi.fn()}
        onGetWholeProgram={onGetWholeProgram}
        onFeedback={vi.fn()}
      />
    );
    const solved = { ...makeHint(5, 'Full Solution', 'Fixed'), solution_code: 'first', explanation: 'One' };
    const { rerender } = render(panel(solved));
    expect(screen.queryByRole('button', { name: 'Show whole program corrected' })).toBeNull();

    rerender(panel({ ...solved, more_problems: true }));
    fireEvent.click(screen.getByRole('button', { name: 'Show whole program corrected' }));
    expect(onGetWholeProgram).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Show whole program' }));
    expect(onGetWholeProgram).toHaveBeenCalledTimes(1);

    rerender(panel({ ...solved, more_problems: true, whole_program: { solution_code: 'every fix', explanation: 'All' } }));
    expect(screen.getByText('every fix')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Show whole program corrected' })).toBeNull();
  });
});
