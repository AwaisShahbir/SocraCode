import React, { useState } from 'react';
import { Dialog } from '../../components/Dialog';
import { useShortcuts } from '../../lib/shortcuts';

interface OnboardingTourProps {
  onClose: () => void;
}

const STEPS = [
  {
    title: 'Write code and run it',
    body: 'Write, paste or open a Python, Java or C++ program, then click Run. You can do this without an account.',
  },
  {
    title: 'Get a hint when you are stuck',
    body: 'Sign in to use hints. They come in five levels: a question, the concept, the location, a similar example and the full solution. You open one at a time, so you can solve the problem yourself first.',
  },
  {
    title: 'Fix it and see your progress',
    body: 'When your program works, note what went wrong. My progress shows which concepts to practise next.',
  },
];

export const OnboardingTour: React.FC<OnboardingTourProps> = ({ onClose }) => {
  const shortcuts = useShortcuts();
  const [index, setIndex] = useState(0);
  const isLast = index === STEPS.length - 1;

  return (
    <Dialog title={STEPS[index].title} onClose={onClose}>
      <div aria-live="polite">
        <p className="field-note">Step {index + 1} of {STEPS.length}</p>
        <p style={{ marginTop: 'var(--space-2)', fontSize: '16px' }}>{STEPS[index].body}</p>
      </div>
      {isLast && (
        <div className="shortcut-list" aria-label="Keyboard shortcuts">
          <span>Run your code</span><kbd>{shortcuts.run}</kbd>
          <span>Get the next hint</span><kbd>{shortcuts.hint}</kbd>
          <span>Leave the editor with the keyboard</span><kbd>Esc</kbd>
        </div>
      )}
      <div className="dialog-actions">
        {index > 0 ? (
          <button type="button" className="btn" onClick={() => setIndex(index - 1)}>Back</button>
        ) : (
          <button type="button" className="btn" onClick={onClose}>Skip tour</button>
        )}
        <button type="button" className="btn btn-primary" data-autofocus onClick={() => (isLast ? onClose() : setIndex(index + 1))}>
          {isLast ? 'Start coding' : 'Next'}
        </button>
      </div>
    </Dialog>
  );
};
