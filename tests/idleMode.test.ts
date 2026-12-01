import { describe, expect, it } from 'vitest';
import { IDLE_DELAY_MS, IdleMachine, MOVE_THRESHOLD_PX } from '../src/ui/idleMode';

function make() {
  let t = 0;
  const log: boolean[] = [];
  const m = new IdleMachine({ now: () => t, onChange: (v) => log.push(v) });
  return { m, log, advance: (ms: number) => { t += ms; m.tick(); } };
}

describe('IdleMachine', () => {
  it('enters lean-back after 12 s of silence while playing', () => {
    const { m, advance } = make();
    m.setPlaying(true);
    advance(IDLE_DELAY_MS - 1);
    expect(m.leanBack).toBe(false);
    advance(1);
    expect(m.leanBack).toBe(true);
  });

  it('never enters while paused', () => {
    const { m, advance } = make();
    advance(IDLE_DELAY_MS * 3);
    expect(m.leanBack).toBe(false);
  });

  it('leaves instantly on activity and restarts the timer', () => {
    const { m, advance, log } = make();
    m.setPlaying(true);
    advance(IDLE_DELAY_MS);
    m.activity();
    expect(m.leanBack).toBe(false);
    advance(IDLE_DELAY_MS - 1);
    expect(m.leanBack).toBe(false);
    expect(log).toEqual([true, false]);
  });

  it('ignores pointer jitter up to the threshold and reacts to larger moves', () => {
    const { m, advance } = make();
    m.setPlaying(true);
    m.pointerMove(100, 100);
    advance(IDLE_DELAY_MS);
    expect(m.leanBack).toBe(true);
    m.pointerMove(100 + MOVE_THRESHOLD_PX, 100);
    expect(m.leanBack).toBe(true);
    m.pointerMove(100 + MOVE_THRESHOLD_PX + 1, 100);
    expect(m.leanBack).toBe(false);
  });

  it('blocked state (modal, input, Orbita) prevents and cancels lean-back', () => {
    const { m, advance } = make();
    m.setPlaying(true);
    advance(IDLE_DELAY_MS);
    m.setBlocked(true);
    expect(m.leanBack).toBe(false);
    advance(IDLE_DELAY_MS * 2);
    expect(m.leanBack).toBe(false);
    m.setBlocked(false);
    advance(IDLE_DELAY_MS - 1);
    expect(m.leanBack).toBe(false);
    advance(1);
    expect(m.leanBack).toBe(true);
  });

  it('pausing leaves lean-back', () => {
    const { m, advance } = make();
    m.setPlaying(true);
    advance(IDLE_DELAY_MS);
    m.setPlaying(false);
    expect(m.leanBack).toBe(false);
  });
});
