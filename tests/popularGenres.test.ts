import { describe, expect, it } from 'vitest';
import { MUSIC_GROUPS, STATIONS } from '../src/radio/stations';
import { POPULAR_STATIONS } from '../src/radio/popularStations';
import { STATION_SCENE } from '../src/ui/ambientLogic';
import { MUSIC_GROUPS as ORBITA_GROUPS, STATIONS as ORBITA_STATIONS } from '../orbita/src/data.js';
import { stationName } from '../orbita/src/i18n.js';

const POPULAR_IDS = [
  'dance-pop-hity', 'boom-bap-bity', 'trap-rnb-noc', 'nu-disco-parkiet', 'reggaeton-calor', 'afrobeats-slonce',
  'soul-motown', 'bossa-nova-kawiarnia', 'reggae-plaza', 'indie-gitarowo', 'rock-klasyka',
];

describe('Popularne Gatunki', () => {
  it('is the first group in Classic and Orbita with all 11 stations', () => {
    expect(MUSIC_GROUPS[0].id).toBe('popularne');
    expect(MUSIC_GROUPS[0].stations).toEqual(POPULAR_IDS);
    expect(ORBITA_GROUPS[0].id).toBe('popularne');
    expect(ORBITA_GROUPS[0].stations).toEqual(POPULAR_IDS);
    const classic = new Set(STATIONS.map((s) => s.id));
    const orbita = new Set(ORBITA_STATIONS.map((s) => String(s.id)));
    for (const id of POPULAR_IDS) {
      expect(classic.has(id)).toBe(true);
      expect(orbita.has(id)).toBe(true);
      expect(STATION_SCENE[id]).toBeTruthy();
      expect(stationName({ id, name: 'fallback' })).not.toBe('fallback');
    }
  });

  it('gives every station its own negative prompt and only vocal stations ask for wordless vocals', () => {
    for (const st of POPULAR_STATIONS) {
      expect(st.negative).toBeTruthy();
      if (st.vocal) {
        expect(st.prompt).toContain('wordless');
        expect(st.negative?.split(', ')).not.toContain('vocals');
      } else {
        expect(st.prompt).not.toContain('wordless');
      }
    }
    expect(POPULAR_STATIONS.filter((s) => s.vocal).map((s) => s.id)).toEqual([
      'trap-rnb-noc', 'nu-disco-parkiet',
    ]);
  });
});
