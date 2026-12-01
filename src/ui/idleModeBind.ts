/** DOM wiring for lean-back mode: activity listeners, blocked-state probe, body class, CSS glow variables. */
import type { AmbientFrameInfo, AmbientGL } from './ambientGL';
import { IdleMachine } from './idleMode';

const POLL_MS = 500;
const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'focusin', 'focusout'] as const;
const NON_TEXT_INPUTS = new Set(['range', 'checkbox', 'radio', 'button', 'submit', 'reset', 'file', 'color']);
const RGB_MAX = 255;
/** Static glow strength under prefers-reduced-motion. */
const STATIC_KICK = 0.35;

export interface IdleBinding {
  setPlaying(playing: boolean): void;
}

function textFieldFocused(): boolean {
  const el = document.activeElement as HTMLElement | null;
  if (!el) return false;
  if (el.isContentEditable || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT') return true;
  return el.tagName === 'INPUT' && !NON_TEXT_INPUTS.has((el as HTMLInputElement).type);
}

function dialogOpen(): boolean {
  return Array.from(document.querySelectorAll<HTMLElement>('[role=dialog], .modal')).some((el) => {
    if (el.classList.contains('open')) return true;
    if (el.classList.contains('modal') || el.classList.contains('os-sheet')) return false;
    return !el.hidden && el.getClientRects().length > 0;
  });
}

function orbitaVisible(): boolean {
  const shell = document.getElementById('orbitaShell');
  return !!shell && !shell.hidden;
}

/** Scene tint to a saturated "r g b" triplet (max channel at 255) for `rgb(var(--ambi-tint) / a)`. */
export function tintTriplet(tint: readonly [number, number, number]): string {
  const peak = Math.max(...tint, 0.01);
  return tint.map((c) => Math.round((c / peak) * RGB_MAX)).join(' ');
}

export function initIdleMode(getAmbient: () => AmbientGL | null): IdleBinding {
  const root = document.documentElement;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');

  const onFrame = (f: AmbientFrameInfo): void => {
    root.style.setProperty('--ambi-kick', f.kick.toFixed(3));
    root.style.setProperty('--ambi-level', f.level.toFixed(3));
    root.style.setProperty('--ambi-tint', tintTriplet(f.tint));
  };

  const machine = new IdleMachine({
    now: () => performance.now(),
    onChange(on) {
      document.body.classList.toggle('lean-back', on);
      const ambient = getAmbient();
      ambient?.setLeanBack(on);
      if (on && !reduced.matches) ambient?.setFrameListener(onFrame);
      else ambient?.setFrameListener(null);
      if (on && reduced.matches) root.style.setProperty('--ambi-kick', String(STATIC_KICK));
      if (!on) root.style.setProperty('--ambi-kick', '0');
    },
  });

  const activity = (): void => machine.activity();
  for (const type of ACTIVITY_EVENTS) document.addEventListener(type, activity, { passive: true, capture: true });
  document.addEventListener('scroll', activity, { passive: true, capture: true });
  document.addEventListener('pointermove', (e) => machine.pointerMove(e.clientX, e.clientY), { passive: true });

  window.setInterval(() => {
    machine.setBlocked(dialogOpen() || textFieldFocused() || orbitaVisible());
    machine.tick();
  }, POLL_MS);

  // E2E only (?ambidebug=1): the radio needs a live backend to reach "playing", so tests can force the state.
  const debug = (window as unknown as { __ambiDebug?: Record<string, unknown> }).__ambiDebug;
  if (debug) debug.forcePlaying = (playing: boolean) => machine.setPlaying(playing);

  return { setPlaying: (playing) => machine.setPlaying(playing) };
}
