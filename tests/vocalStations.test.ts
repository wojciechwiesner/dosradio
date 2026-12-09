import { describe, expect, it } from 'vitest';
import { MUSIC_GROUPS, STATIONS } from '../src/radio/stations';
import { VOCAL_STATIONS } from '../src/radio/vocalStations';
import { STATION_SCENE } from '../src/ui/ambientLogic';
import { MUSIC_GROUPS as ORBITA_GROUPS, STATIONS as ORBITA_STATIONS } from '../orbita/src/data.js';
import { stationName } from '../orbita/src/i18n.js';

const VOCAL_IDS = [
  'dreamy-chmury', 'rap-flow', 'eurodance-90s', 'vocal-house-diva', 'vocal-trance-euforia',
  'soulful-deep-house', 'hard-dance-vocal',
];

describe('Wokale i Klimaty', () => {
  it('is wired into Classic and Orbita with all 7 stations', () => {
    const classicGroup = MUSIC_GROUPS.find((g) => g.id === 'vocal-moods');
    const orbitaGroup = ORBITA_GROUPS.find((g) => g.id === 'vocal-moods');
    expect(classicGroup?.stations).toEqual(VOCAL_IDS);
    expect(orbitaGroup?.stations).toEqual(VOCAL_IDS);
    const classic = new Set(STATIONS.map((s) => s.id));
    const orbita = new Set(ORBITA_STATIONS.map((s) => String(s.id)));
    for (const id of VOCAL_IDS) {
      expect(classic.has(id)).toBe(true);
      expect(orbita.has(id)).toBe(true);
      expect(STATION_SCENE[id]).toBeTruthy();
      expect(stationName({ id, name: 'fallback' })).not.toBe('fallback');
    }
  });

  it('runs every station in vocal mode without a "no vocals" negative', () => {
    for (const st of VOCAL_STATIONS) {
      expect(st.vocal).toBe(true);
      expect(st.negative?.split(', ')).not.toContain('vocals');
      expect(st.negative?.split(', ')).not.toContain('singing');
      expect(st.prompt.trim().endsWith('instrumental')).toBe(false);
    }
    const euro = VOCAL_STATIONS.find((s) => s.id === 'eurodance-90s');
    expect(euro?.bpm).toBeGreaterThanOrEqual(130);
    expect(euro?.bpm).toBeLessThanOrEqual(140);
    expect(STATIONS.some((s) => s.id === 'hard-dance')).toBe(true);
  });
});
