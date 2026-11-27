/** Pure gesture logic for the one-hand mobile layout: swipe classification, axis lock, sheet snapping. No DOM. */

/** Movement (px) before the gesture commits to an axis. */
export const AXIS_LOCK_PX = 10;
/** Minimum travel (px) for a slow swipe. */
export const SWIPE_MIN_PX = 48;
/** A fast flick may be shorter than SWIPE_MIN_PX but not below this. */
export const FLICK_MIN_PX = 24;
/** Flick speed in px per ms. */
export const FLICK_VELOCITY = 0.5;
/** The dominant axis must travel at least this many times the other one. */
export const AXIS_RATIO = 1.5;
/** Gestures slower than this with little travel are taps / presses, not swipes. */
export const TAP_MAX_PX = 8;

export type Axis = 'x' | 'y';
export type SwipeDir = 'left' | 'right' | 'up' | 'down';
export type GestureResult = { kind: 'swipe'; dir: SwipeDir } | { kind: 'tap' } | { kind: 'none' };

export class GestureTracker {
  private x0 = 0;
  private y0 = 0;
  private t0 = 0;
  private lockedAxis: Axis | null = null;
  private active = false;

  start(x: number, y: number, t: number): void {
    this.x0 = x;
    this.y0 = y;
    this.t0 = t;
    this.lockedAxis = null;
    this.active = true;
  }

  /** Returns the locked axis once the movement is clear enough, else null. */
  move(x: number, y: number): Axis | null {
    if (!this.active) return null;
    if (!this.lockedAxis) {
      const dx = Math.abs(x - this.x0);
      const dy = Math.abs(y - this.y0);
      if (Math.max(dx, dy) >= AXIS_LOCK_PX) this.lockedAxis = dx >= dy ? 'x' : 'y';
    }
    return this.lockedAxis;
  }

  get axis(): Axis | null {
    return this.lockedAxis;
  }

  end(x: number, y: number, t: number): GestureResult {
    if (!this.active) return { kind: 'none' };
    this.active = false;
    return classifyRelease(x - this.x0, y - this.y0, t - this.t0);
  }

  cancel(): void {
    this.active = false;
  }
}

/** Classifies a finished touch from its total displacement (px) and duration (ms). */
export function classifyRelease(dx: number, dy: number, ms: number): GestureResult {
  const ax = Math.abs(dx);
  const ay = Math.abs(dy);
  const main = Math.max(ax, ay);
  const minor = Math.min(ax, ay);
  if (main <= TAP_MAX_PX) return { kind: 'tap' };
  if (main < AXIS_LOCK_PX || main < minor * AXIS_RATIO) return { kind: 'none' };
  const velocity = main / Math.max(ms, 1);
  if (main < SWIPE_MIN_PX && !(main >= FLICK_MIN_PX && velocity >= FLICK_VELOCITY)) return { kind: 'none' };
  if (ax > ay) return { kind: 'swipe', dir: dx < 0 ? 'left' : 'right' };
  return { kind: 'swipe', dir: dy < 0 ? 'up' : 'down' };
}

// ---------- bottom sheet snapping ----------

/** Visible fraction of the viewport height: closed, half, nearly full. */
export const SHEET_SNAPS = [0, 0.4, 0.92] as const;
/** Releasing below this fraction closes the sheet (when not flicked up). */
export const SHEET_CLOSE_BELOW = 0.24;
/** Sheet flick speed (px per ms) that skips to the next snap in the flick direction. */
export const SHEET_FLICK_VELOCITY = 0.6;

/**
 * Snap target after a drag release.
 * @param fraction visible fraction of the viewport at release (0-0.92)
 * @param velocityY px per ms, positive = moving down
 */
export function sheetSnapOnRelease(fraction: number, velocityY: number): number {
  const [, half, full] = SHEET_SNAPS;
  if (velocityY >= SHEET_FLICK_VELOCITY) return fraction > half + (full - half) / 2 ? half : 0;
  if (velocityY <= -SHEET_FLICK_VELOCITY) return fraction < half ? half : full;
  if (fraction < SHEET_CLOSE_BELOW) return 0;
  return Math.abs(fraction - half) <= Math.abs(fraction - full) ? half : full;
}

/** Visible fraction while dragging: start fraction minus finger travel, clamped to the sheet's range. */
export function sheetFractionWhileDragging(startFraction: number, dyPx: number, viewportPx: number): number {
  const max = SHEET_SNAPS[SHEET_SNAPS.length - 1];
  return Math.min(max, Math.max(0, startFraction - dyPx / Math.max(viewportPx, 1)));
}

/** Index of the neighbour station in a list, wrapping around. Returns -1 for an empty list. */
export function neighbourIndex(length: number, currentIndex: number, step: 1 | -1): number {
  if (length <= 0) return -1;
  const from = currentIndex < 0 ? (step === 1 ? -1 : 0) : currentIndex;
  return (from + step + length) % length;
}
