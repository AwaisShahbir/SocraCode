import React from 'react';
import { MAX_WIDTH, MIN_WIDTH } from '../lib/ladderWidth';

interface PanelDividerProps {
  /** Width of the panel on the right, in percent. */
  width: number;
  onResize: (width: number) => void;
}

/** Drag, or use the left and right arrow keys, to share the space between the code and the hints. */
export const PanelDivider: React.FC<PanelDividerProps> = ({ width, onResize }) => (
  <div
    className="divider"
    role="separator"
    aria-orientation="vertical"
    aria-label="Resize the hint ladder"
    aria-valuenow={width}
    aria-valuemin={MIN_WIDTH}
    aria-valuemax={MAX_WIDTH}
    tabIndex={0}
    title="Drag to resize"
    onPointerDown={(e) => {
      e.preventDefault();
      e.currentTarget.setPointerCapture(e.pointerId);
    }}
    onPointerMove={(e) => {
      if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
      const area = e.currentTarget.parentElement!.getBoundingClientRect();
      onResize(((area.right - e.clientX) / area.width) * 100);
    }}
    onKeyDown={(e) => {
      const step = e.key === 'ArrowLeft' ? 5 : e.key === 'ArrowRight' ? -5 : 0;
      if (!step) return;
      e.preventDefault();
      onResize(width + step);
    }}
  />
);
