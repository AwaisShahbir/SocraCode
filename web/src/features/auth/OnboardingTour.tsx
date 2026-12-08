import React, { useEffect, useState } from 'react';
import { ArrowRight, Play, Sparkles, TrendingUp, X } from 'lucide-react';

interface OnboardingTourProps {
  isOpen: boolean;
  onClose: () => void;
}

const TOUR_STEPS = [
  {
    title: '1. Write or pick code, then Run',
    body: 'Choose Python, Java, or C++ in the header, load a challenge or paste your own code, and click Run Code (or press Ctrl+Enter). Your code executes inside an isolated sandbox.',
    icon: Play,
  },
  {
    title: '2. Climb the 5-level Hint Ladder',
    body: 'When a program fails, SocraCode unlocks Level 1 (Nudge) first instead of spoiling the answer. Unlock Level 2 (Concept), Level 3 (Location), Level 4 (Worked Example), and Level 5 only when needed.',
    icon: Sparkles,
  },
  {
    title: '3. Fix, reflect, and track progress',
    body: 'After fixing the bug and seeing Exit 0, record a short reflection and check My Progress to see which concepts need more practice.',
    icon: TrendingUp,
  },
];

export const OnboardingTour: React.FC<OnboardingTourProps> = ({ isOpen, onClose }) => {
  const [stepIdx, setStepIdx] = useState(0);

  const handleClose = () => {
    setStepIdx(0);
    onClose();
  };

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setStepIdx(0);
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const step = TOUR_STEPS[stepIdx];
  const Icon = step.icon;
  const isLast = stepIdx === TOUR_STEPS.length - 1;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="tour-step-title"
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(0, 0, 0, 0.68)',
        backdropFilter: 'blur(10px)',
        WebkitBackdropFilter: 'blur(10px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 130,
        padding: 'var(--space-4)',
      }}
    >
      <div
        style={{
          backgroundColor: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-container)',
          padding: '24px',
          maxWidth: '460px',
          width: '100%',
          boxShadow: 'var(--shadow-floating)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
          <span
            style={{
              fontSize: '11px',
              fontWeight: 700,
              color: 'var(--color-accent)',
              padding: '3px 10px',
              borderRadius: 'var(--radius-pill)',
              backgroundColor: 'rgba(99, 102, 241, 0.12)',
              border: '1px solid rgba(99, 102, 241, 0.25)',
            }}
          >
            Quick Tour • Step {stepIdx + 1} of {TOUR_STEPS.length}
          </span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Skip tour"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '32px',
              height: '32px',
              borderRadius: 'var(--radius-control)',
              border: '1px solid var(--color-border)',
              backgroundColor: 'transparent',
              color: 'var(--color-text-muted)',
            }}
          >
            <X size={16} />
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '10px' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '38px',
              height: '38px',
              borderRadius: '10px',
              background: 'var(--color-accent-gradient)',
              color: '#FFFFFF',
              flexShrink: 0,
            }}
          >
            <Icon size={18} />
          </div>
          <h2 id="tour-step-title" style={{ fontSize: '16px', fontWeight: 800, margin: 0 }}>
            {step.title}
          </h2>
        </div>

        <p style={{ fontSize: '13.5px', lineHeight: '1.6', color: 'var(--color-text-muted)', maxWidth: '72ch' }}>
          {step.body}
        </p>

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '20px' }}>
          <button
            type="button"
            onClick={handleClose}
            style={{
              padding: '8px 14px',
              backgroundColor: 'transparent',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-control)',
              color: 'var(--color-text-muted)',
              fontSize: '12.5px',
              fontWeight: 600,
            }}
          >
            Skip tour
          </button>

          <button
            type="button"
            autoFocus
            onClick={() => {
              if (isLast) {
                onClose();
              } else {
                setStepIdx((prev) => prev + 1);
              }
            }}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '8px 18px',
              background: 'var(--color-accent-gradient)',
              color: '#FFFFFF',
              border: 'none',
              borderRadius: 'var(--radius-control)',
              fontSize: '13px',
              fontWeight: 700,
              boxShadow: 'var(--shadow-accent-glow)',
            }}
          >
            <span>{isLast ? 'Start coding' : 'Next'}</span>
            <ArrowRight size={14} />
          </button>
        </div>
      </div>
    </div>
  );
};
