import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PanelDivider } from '../src/components/PanelDivider';
import { useLadderWidth } from '../src/lib/ladderWidth';

beforeEach(() => localStorage.clear());
afterEach(cleanup);

describe('hint ladder width', () => {
  it('expands, shrinks and is remembered', () => {
    const { result } = renderHook(() => useLadderWidth());
    const usual = result.current.width;
    act(() => result.current.toggleExpanded());
    expect(result.current.isExpanded).toBe(true);
    expect(renderHook(() => useLadderWidth()).result.current.width).toBe(result.current.width);
    act(() => result.current.toggleExpanded());
    expect(result.current.width).toBe(usual);
  });

  it('never hides the code or the hints', () => {
    const { result } = renderHook(() => useLadderWidth());
    act(() => result.current.resize(500));
    expect(result.current.width).toBe(70);
    act(() => result.current.resize(1));
    expect(result.current.width).toBe(28);
  });

  it('can be resized with the keyboard', () => {
    const onResize = vi.fn();
    render(<PanelDivider width={40} onResize={onResize} />);
    fireEvent.keyDown(screen.getByRole('separator'), { key: 'ArrowLeft' });
    expect(onResize).toHaveBeenCalledWith(45);
  });
});
