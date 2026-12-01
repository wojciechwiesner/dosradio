import { describe, expect, it } from 'vitest';
import {
  AXIS_LOCK_PX,
  GestureTracker,
  SHEET_FLICK_VELOCITY,
  classifyRelease,
  neighbourIndex,
  sheetFractionWhileDragging,
  sheetSnapOnRelease,
} from '../src/ui/oneHandGestures';

describe('classifyRelease', () => {
  it('detects slow long swipes in four directions', () => {
    expect(classifyRelease(-80, 5, 400)).toEqual({ kind: 'swipe', dir: 'left' });
    expect(classifyRelease(80, -5, 400)).toEqual({ kind: 'swipe', dir: 'right' });
    expect(classifyRelease(4, -90, 500)).toEqual({ kind: 'swipe', dir: 'up' });
    expect(classifyRelease(0, 90, 500)).toEqual({ kind: 'swipe', dir: 'down' });
  });
  it('accepts a short fast flick but rejects a short slow drag', () => {
    expect(classifyRelease(-30, 0, 40)).toEqual({ kind: 'swipe', dir: 'left' });
    expect(classifyRelease(-30, 0, 400)).toEqual({ kind: 'none' });
  });
  it('treats near-zero movement as a tap', () => {
    expect(classifyRelease(2, -3, 90)).toEqual({ kind: 'tap' });
  });
  it('rejects diagonal movement (axis ratio)', () => {
    expect(classifyRelease(-70, 60, 300)).toEqual({ kind: 'none' });
  });
});

describe('GestureTracker', () => {
  it('locks the axis after the threshold and keeps it', () => {
    const g = new GestureTracker();
    g.start(100, 100, 0);
    expect(g.move(100 + AXIS_LOCK_PX - 1, 100)).toBeNull();
    expect(g.move(100 + AXIS_LOCK_PX, 102)).toBe('x');
    expect(g.move(100 + AXIS_LOCK_PX, 160)).toBe('x');
  });
  it('end returns the swipe and then nothing', () => {
    const g = new GestureTracker();
    g.start(200, 300, 1000);
    expect(g.end(120, 302, 1300)).toEqual({ kind: 'swipe', dir: 'left' });
    expect(g.end(0, 0, 2000)).toEqual({ kind: 'none' });
  });
  it('cancel drops the gesture', () => {
    const g = new GestureTracker();
    g.start(0, 0, 0);
    g.cancel();
    expect(g.end(100, 0, 100)).toEqual({ kind: 'none' });
  });
});

describe('sheet snapping', () => {
  it('snaps to the nearest point at rest', () => {
    expect(sheetSnapOnRelease(0.45, 0)).toBe(0.4);
    expect(sheetSnapOnRelease(0.8, 0)).toBe(0.92);
  });
  it('closes when released low', () => {
    expect(sheetSnapOnRelease(0.2, 0)).toBe(0);
  });
  it('flick down closes from half and steps down from full', () => {
    expect(sheetSnapOnRelease(0.4, SHEET_FLICK_VELOCITY)).toBe(0);
    expect(sheetSnapOnRelease(0.92, SHEET_FLICK_VELOCITY)).toBe(0.4);
  });
  it('flick up opens half from low and full from half', () => {
    expect(sheetSnapOnRelease(0.1, -SHEET_FLICK_VELOCITY)).toBe(0.4);
    expect(sheetSnapOnRelease(0.4, -SHEET_FLICK_VELOCITY)).toBe(0.92);
  });
  it('clamps the dragged fraction', () => {
    expect(sheetFractionWhileDragging(0.4, -1000, 800)).toBe(0.92);
    expect(sheetFractionWhileDragging(0.4, 1000, 800)).toBe(0);
    expect(sheetFractionWhileDragging(0.4, 80, 800)).toBeCloseTo(0.3);
  });
});

describe('neighbourIndex', () => {
  it('wraps both ways and handles unknown current and empty list', () => {
    expect(neighbourIndex(5, 4, 1)).toBe(0);
    expect(neighbourIndex(5, 0, -1)).toBe(4);
    expect(neighbourIndex(5, -1, 1)).toBe(0);
    expect(neighbourIndex(0, 0, 1)).toBe(-1);
  });
});
