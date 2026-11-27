/** Lean-back idle state machine for AmbiRadio Classic. Pure: no DOM, injectable clock. */

export const IDLE_DELAY_MS = 12_000;
/** Pointer jitter below this distance (px) is not user activity (desktop mice drift). */
export const MOVE_THRESHOLD_PX = 6;

export interface IdleOptions {
  now: () => number;
  onChange: (leanBack: boolean) => void;
  delayMs?: number;
}

export class IdleMachine {
  private playing = false;
  private blocked = false;
  private on = false;
  private lastActivity: number;
  private anchor: { x: number; y: number } | null = null;
  private readonly delay: number;

  constructor(private readonly opts: IdleOptions) {
    this.delay = opts.delayMs ?? IDLE_DELAY_MS;
    this.lastActivity = opts.now();
  }

  get leanBack(): boolean {
    return this.on;
  }

  setPlaying(playing: boolean): void {
    if (playing === this.playing) return;
    this.playing = playing;
    this.activity();
  }

  /** Modal, sheet, focused text input or a non-Classic view. */
  setBlocked(blocked: boolean): void {
    if (blocked === this.blocked) return;
    this.blocked = blocked;
    this.activity();
  }

  /** Any real user activity: key, wheel, touch, click, scroll, focus change. */
  activity(): void {
    this.lastActivity = this.opts.now();
    this.set(false);
  }

  /** Pointer moves only count when they travel more than MOVE_THRESHOLD_PX from the last counted position. */
  pointerMove(x: number, y: number): void {
    if (!this.anchor) {
      this.anchor = { x, y }; // first sighting of the pointer: we cannot tell jitter from intent
      this.activity();
      return;
    }
    if (Math.hypot(x - this.anchor.x, y - this.anchor.y) <= MOVE_THRESHOLD_PX) return;
    this.anchor = { x, y };
    this.activity();
  }

  /** Call periodically (about twice a second). */
  tick(): void {
    if (!this.playing || this.blocked) {
      this.lastActivity = this.opts.now();
      this.set(false);
      return;
    }
    if (this.opts.now() - this.lastActivity >= this.delay) this.set(true);
  }

  private set(next: boolean): void {
    if (next === this.on) return;
    this.on = next;
    this.opts.onChange(next);
  }
}
