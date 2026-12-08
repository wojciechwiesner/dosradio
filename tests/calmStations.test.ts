import { describe, expect, it, vi } from 'vitest';
import { MUSIC_GROUPS, STATIONS } from '../src/radio/stations';
import {
  CALM_MIN_BREAK_MINUTES, CALM_NEGATIVE, CALM_STATIONS, CONSONANT_TAIL, effectiveBreakInterval,
  effectiveFirstBreakDelayMs, isCalmStation, CALM_DUCK_LEVEL, effectiveDuckLevel,
} from '../src/radio/calmStations';
import { CALM_CROSSFADE_S, ChunkStreamer } from '../src/radio/chunkStreamer';
import { applyStationToHelper } from '../src/radio/liveLyria';
import { STATION_SCENE } from '../src/ui/ambientLogic';
import { MUSIC_GROUPS as ORBITA_GROUPS, STATIONS as ORBITA_STATIONS } from '../orbita/src/data.js';
import { groupName, stationName } from '../orbita/src/i18n.js';

const SLEEP_IDS = ['sen-delta', 'sen-theta', 'asmr-sen'];
const SPA_IDS = ['spa-kobido', 'spa-gorace-kamienie', 'spa-relaks', 'asmr-szept'];
const MS_PER_MINUTE = 60_000;
const DEFAULT_CROSSFADE_S = 2.4;

describe('calm groups wiring', () => {
  it('registers Sen and Masaż i Spa in Classic and Orbita with the right stations', () => {
    for (const [id, ids] of [['sen', SLEEP_IDS], ['spa', SPA_IDS]] as const) {
      expect(MUSIC_GROUPS.find((g) => g.id === id)?.stations).toEqual(ids);
      expect(ORBITA_GROUPS.find((g) => g.id === id)?.stations).toEqual(ids);
      expect(groupName({ id, name: 'fallback' })).not.toBe('fallback');
    }
    const vocalIdx = MUSIC_GROUPS.findIndex((g) => g.id === 'vocal-moods');
    expect(MUSIC_GROUPS[vocalIdx + 1]?.id).toBe('sen');
    expect(MUSIC_GROUPS[vocalIdx + 2]?.id).toBe('spa');
  });

  it('gives every calm station a scene, an Orbita row and a localized name', () => {
    const classic = new Set(STATIONS.map((s) => s.id));
    const orbita = new Set(ORBITA_STATIONS.map((s) => String(s.id)));
    for (const { id } of CALM_STATIONS) {
      expect(classic.has(id)).toBe(true);
      expect(orbita.has(id)).toBe(true);
      expect(STATION_SCENE[id]).toBeTruthy();
      expect(stationName({ id, name: 'fallback' })).not.toBe('fallback');
    }
    expect(CALM_STATIONS.map((s) => s.id)).toEqual([...SLEEP_IDS, ...SPA_IDS]);
  });
});

describe('calm station prompts', () => {
  it('stays consonant, instrumental and drumless on every station', () => {
    for (const st of CALM_STATIONS) {
      expect(st.prompt).toContain('no dissonance');
      expect(st.prompt).toContain('no vocals');
      expect(st.prompt.endsWith(CONSONANT_TAIL)).toBe(true);
      expect(st.negative).toBe(CALM_NEGATIVE);
      expect(st.negative).toContain('vocals');
      expect(st.negative).toContain('drums');
      expect(st.scale).toMatch(/^[A-Z_]+_MAJOR_[A-Z_]+_MINOR$/);
      expect(st.muteDrums).toBe(true);
      expect(st.vocal).toBe(false);
      expect(st.category).toBe('chill');
      expect(st.host).toBe(st.group === 'sen' ? 'Tymon' : 'Nina');
    }
  });

  it('recognises calm stations by id or group only', () => {
    expect(isCalmStation('sen-theta')).toBe(true);
    expect(isCalmStation({ id: 'custom', group: 'spa' })).toBe(true);
    expect(isCalmStation('dos-groove')).toBe(false);
    expect(isCalmStation(null)).toBe(false);
  });

  it('sends scale and muteDrums to Lyria only for calm stations and clears them afterwards', async () => {
    const helper = { setWeightedPrompts: vi.fn(async () => {}), setMusicGenerationConfig: vi.fn(async () => {}) };
    const call = () => (helper.setMusicGenerationConfig.mock.calls.at(-1) as unknown as [Record<string, unknown>])[0];
    await applyStationToHelper(helper as never, STATIONS.find((s) => s.id === 'sen-delta')!);
    expect(call()).toMatchObject({ scale: 'A_MAJOR_G_FLAT_MINOR', muteDrums: true });
    await applyStationToHelper(helper as never, STATIONS.find((s) => s.id === 'dos-groove')!);
    expect(call().scale).toBeUndefined();
    expect(call().muteDrums).toBeUndefined();
  });
});

describe('calm break timing', () => {
  it('never lets a calm station break more often than every hour', () => {
    expect(CALM_MIN_BREAK_MINUTES).toBe(60);
    expect(effectiveBreakInterval(5, true)).toBeGreaterThanOrEqual(CALM_MIN_BREAK_MINUTES);
    expect(effectiveBreakInterval(5, false)).toBe(5);
    expect(effectiveFirstBreakDelayMs(90_000, true)).toBeGreaterThanOrEqual(CALM_MIN_BREAK_MINUTES * MS_PER_MINUTE);
    expect(effectiveFirstBreakDelayMs(90_000, false)).toBe(90_000);
  });
});

describe('calm ducking under the whisper', () => {
  it('ducks the music at least to CALM_DUCK_LEVEL on calm stations only', () => {
    expect(CALM_DUCK_LEVEL).toBeLessThan(0.24);
    expect(effectiveDuckLevel(0.24, true)).toBe(CALM_DUCK_LEVEL);
    expect(effectiveDuckLevel(0.05, true)).toBe(0.05); // a listener asking for even quieter music wins
    expect(effectiveDuckLevel(1, true)).toBe(1); // un-ducking is untouched
    expect(effectiveDuckLevel(0.24, false)).toBe(0.24);
  });
});

describe('calm crossfade', () => {
  function fakeCtx() {
    const ramps: number[] = [];
    const ctx = {
      currentTime: 0,
      createGain: () => ({
        connect: vi.fn(), disconnect: vi.fn(),
        gain: { setValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn((_v: number, t: number) => ramps.push(t)) },
      }),
      createBufferSource: () => ({ connect: vi.fn(), start: vi.fn(), buffer: null, onended: null }),
      decodeAudioData: vi.fn(async () => ({ duration: 30 })),
    };
    return { ctx, ramps };
  }

  async function firstFadeInEnd(crossfadeS?: number): Promise<number> {
    const { ctx, ramps } = fakeCtx();
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true, status: 200, headers: { get: () => null }, arrayBuffer: async () => new ArrayBuffer(8),
    })));
    const streamer = new ChunkStreamer(ctx as never, {} as never, 'sen-delta', { onChunk: () => {}, onError: () => {} }, crossfadeS);
    expect(await streamer.start()).toBe(true);
    streamer.stop();
    vi.unstubAllGlobals();
    const startAt = 0.05;
    return ramps[0] - startAt;
  }

  it('uses the long crossfade only when asked for', async () => {
    expect(CALM_CROSSFADE_S).toBeGreaterThan(DEFAULT_CROSSFADE_S);
    expect(await firstFadeInEnd()).toBeCloseTo(DEFAULT_CROSSFADE_S, 5);
    expect(await firstFadeInEnd(CALM_CROSSFADE_S)).toBeCloseTo(CALM_CROSSFADE_S, 5);
  });
});
