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

describe('HintLadderPanel', () => {
  it('displays all five ladder levels with locked states when no attempt is active', () => {
    render(
      <HintLadderPanel
        unlockedHints={[]}
        currentLevel={0}
        maxLevelAllowed={5}
        hasActiveAttempt={false}
        isLoadingHint={false}
        onGetNextHint={vi.fn()}
        onFeedback={vi.fn()}
      />
    );

    expect(screen.getByText(/L1: Nudge/i)).toBeTruthy();
    expect(screen.getByText(/L2: Concept/i)).toBeTruthy();
    expect(screen.getByText(/L3: Location/i)).toBeTruthy();
    expect(screen.getByText(/L4: Parallel Example/i)).toBeTruthy();
    expect(screen.getByText(/L5: Full Solution/i)).toBeTruthy();
    expect(screen.getByText(/Level 0 of 5/i)).toBeTruthy();
  });

  it('calls onGetNextHint when advancing from Level 1 to Level 2', () => {
    const onGetNextHint = vi.fn();
    render(
      <HintLadderPanel
        unlockedHints={[makeHint(1, 'Nudge', 'Check the punctuation on your header line.')]}
        currentLevel={1}
        maxLevelAllowed={5}
        hasActiveAttempt={true}
        isLoadingHint={false}
        onGetNextHint={onGetNextHint}
        onFeedback={vi.fn()}
      />
    );

    expect(screen.getByText(/Check the punctuation on your header line\./i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Get Next Hint/i }));
    expect(onGetNextHint).toHaveBeenCalledTimes(1);
  });

  it('requires confirmation before revealing Level 5 solution', () => {
    const onGetNextHint = vi.fn();
    render(
      <HintLadderPanel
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

    expect(screen.getByText(/Option 1: Automated Verified Fix/i)).toBeTruthy();
    expect(screen.getByText(/Option 2: Teacher Provided Solution/i)).toBeTruthy();
    expect(screen.getByRole('button', { name: /Apply Teacher Solution/i })).toBeTruthy();
  });
});
