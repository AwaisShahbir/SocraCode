import React, { useEffect, useRef } from 'react';
import { X } from 'lucide-react';

interface DialogProps {
  title: string;
  onClose: () => void;
  /** For code and other wide content. */
  wide?: boolean;
  children: React.ReactNode;
}

const FOCUSABLE = 'button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]';

/**
 * One dialog for the whole product: keeps keyboard focus inside, closes with Escape and gives
 * focus back to where the student was. Mark the first control to focus with data-autofocus.
 */
export const Dialog: React.FC<DialogProps> = ({ title, onClose, wide = false, children }) => {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const returnTo = document.activeElement as HTMLElement | null;
    const box = boxRef.current;
    const controls = () => Array.from(box?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []);
    (box?.querySelector<HTMLElement>('[data-autofocus]') ?? controls()[0])?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseRef.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const items = controls();
      const edge = e.shiftKey ? items[0] : items[items.length - 1];
      if (document.activeElement === edge || !box?.contains(document.activeElement)) {
        e.preventDefault();
        (e.shiftKey ? items[items.length - 1] : items[0])?.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      returnTo?.focus();
    };
  }, []);

  return (
    <div className="dialog-backdrop">
      <div ref={boxRef} className={wide ? 'dialog dialog-wide' : 'dialog'} role="dialog" aria-modal="true" aria-labelledby="dialog-title">
        <div className="dialog-head">
          <h2 id="dialog-title">{title}</h2>
          <button type="button" className="btn btn-quiet btn-small" onClick={onClose} aria-label="Close" title="Close (Esc)">
            <X size={16} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
};
