import { useCallback, useState } from 'react';

export const MIN_WIDTH = 28;
export const MAX_WIDTH = 70;
const USUAL_WIDTH = 40;
const EXPANDED_WIDTH = 65;
/** From this width on, the button offers to shrink the panel again. */
const EXPANDED_FROM = 55;
const STORAGE_KEY = 'socracode_ladder_width';

const clamp = (value: number) => Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.round(value)));

/** Width of the hint ladder in percent of the workspace, remembered between visits. */
export function useLadderWidth() {
  const [width, setWidth] = useState(() => {
    try {
      return clamp(Number(localStorage.getItem(STORAGE_KEY)) || USUAL_WIDTH);
    } catch {
      return USUAL_WIDTH;
    }
  });

  const resize = useCallback((next: number) => {
    const value = clamp(next);
    setWidth(value);
    try {
      localStorage.setItem(STORAGE_KEY, String(value));
    } catch {
      // Private browsing: the width is not remembered.
    }
  }, []);

  const isExpanded = width >= EXPANDED_FROM;
  return { width, resize, isExpanded, toggleExpanded: () => resize(isExpanded ? USUAL_WIDTH : EXPANDED_WIDTH) };
}
