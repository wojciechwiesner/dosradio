import { describe, expect, it } from 'vitest';
import {
  applyCatalog,
  groupById,
  MUSIC_GROUPS,
  NEGATIVE_PROMPT,
  stationById,
  STATIONS,
  stationsForGroup,
} from '../src/radio/stations';
import { isKidsStation, KIDS_GROUP_ID, KIDS_NEGATIVE, LULLABY_STATION_ID } from '../src/radio/kidsStations';
import { GROUP_SCENE, SCENE_ORDER, sceneForStation, STATION_SCENE } from '../src/ui/ambientLogic';
import {
  DEFAULT_FORM,
  HERO_PRESETS,
  INITIAL_STATE,
  PLACE_PRESETS,
  SLEEP_FADE_MS,
  THEME_PRESETS,
  isBusy,
  phaseLabel,
  randomStory,
  shouldShowStoryCard,
  sleepFadeVolume,
  storyReducer,
  storyRequestBody,
  type StoryState,
} from '../src/radio/kidsStory';

const KIDS_IDS = ['dzieci-zabawa', 'dzieci-przygoda', 'dzieci-usypianki'];

describe('kids stations wiring', () => {
  it('adds the "Dla dzieci" group with three stations in order', () => {
    const group = groupById(KIDS_GROUP_ID);
    expect(group?.name).toBe('Dla dzieci');
    expect(group?.color).toMatch(/^#[0-9a-f]{6}$/i);
    expect(MUSIC_GROUPS.some((g) => g.id === 'dzieci')).toBe(true);
    expect(stationsForGroup('dzieci').map((s) => s.id)).toEqual(KIDS_IDS);
  });

  it('gives every kids station the gentle negative prompt and the spec from the brief', () => {
    for (const id of KIDS_IDS) {
      const st = stationById(id);
      expect(st.group).toBe('dzieci');
      expect(st.negative).toContain(KIDS_NEGATIVE);
      expect(st.prompt).toContain('instrumental');
      expect(st.host).toBe('Zosia');
    }
    expect(stationById('dzieci-zabawa')).toMatchObject({ bpm: 110, density: 0.45, brightness: 0.7 });
    expect(stationById('dzieci-przygoda').bpm).toBe(96);
    const lullaby = stationById(LULLABY_STATION_ID);
    expect(lullaby.bpm).toBeGreaterThanOrEqual(60);
    expect(lullaby.bpm).toBeLessThanOrEqual(66);
    expect(lullaby).toMatchObject({ density: 0.2, brightness: 0.3 });
    expect(lullaby.prompt).toContain('no percussion');
    expect(lullaby.negative).toContain('percussion');
  });

  it('leaves the adult stations on the default negative prompt', () => {
    // Kids and "Popularne Gatunki" carry their own negatives; every other adult station keeps the default.
    const ownNegative = STATIONS.filter((s) => s.negative && s.group !== 'popularne' && s.group !== 'vocal-moods' && s.group !== 'sen' && s.group !== 'spa').map((s) => s.id).sort();
    expect(ownNegative).toEqual([...KIDS_IDS].sort());
    expect(NEGATIVE_PROMPT).not.toContain('scary');
  });

  it('keeps the negative prompt when the server catalog overrides the station', () => {
    applyCatalog({ stations: [{ id: 'dzieci-usypianki', name: 'Usypianki', group: 'dzieci' }] });
    expect(stationById('dzieci-usypianki').negative).toContain('percussion');
    applyCatalog(null);
  });

  it('recognises kids stations by id or group', () => {
    expect(isKidsStation('dzieci-zabawa')).toBe(true);
    expect(isKidsStation(stationById('dzieci-przygoda'))).toBe(true);
    expect(isKidsStation({ id: 'custom-x', group: 'dzieci' })).toBe(true);
    expect(isKidsStation(stationById('dos-groove'))).toBe(false);
    expect(isKidsStation(null)).toBe(false);
  });
});

describe('kids ambient scenes', () => {
  it('maps the group and the three stations to calm known scenes', () => {
    expect(GROUP_SCENE.dzieci).toBeDefined();
    expect(SCENE_ORDER).toContain(GROUP_SCENE.dzieci);
    expect(STATION_SCENE['dzieci-zabawa']).toBe('liquid');
    expect(STATION_SCENE['dzieci-przygoda']).toBe('aurora');
    expect(STATION_SCENE['dzieci-usypianki']).toBe('candle');
    expect(sceneForStation(stationById('dzieci-usypianki'), 'dzieci')).toBe('candle');
  });
});

describe('story card logic', () => {
  it('shows the card for the kids group filter or a kids station only', () => {
    expect(shouldShowStoryCard('dzieci', stationById('dos-groove'))).toBe(true);
    expect(shouldShowStoryCard(null, stationById('dzieci-usypianki'))).toBe(true);
    expect(shouldShowStoryCard('chill-noc', stationById('warm-jazz'))).toBe(false);
  });

  it('offers the presets from the brief', () => {
    expect([...HERO_PRESETS]).toEqual(['smok', 'kotek', 'piesek', 'robot', 'jednorożec']);
    expect([...PLACE_PRESETS]).toEqual(['las', 'kosmos', 'morze', 'zamek']);
    expect([...THEME_PRESETS]).toEqual(['przyjaźń', 'odwaga', 'sen']);
  });

  it('builds a trimmed, capped request body and leaves out empty fields', () => {
    const body = storyRequestBody({ ...DEFAULT_FORM, hero: '  mały   smok ', place: '', theme: 'x'.repeat(60), childName: ' Zuzia ', minutes: 8, lullaby: false });
    expect(body).toEqual({ hero: 'mały smok', theme: 'x'.repeat(40), child_name: 'Zuzia', minutes: 8, lullaby: false });
    expect(storyRequestBody({ ...DEFAULT_FORM, minutes: 4 as 3 }).minutes).toBe(5);
  });

  it('"Losuj bajkę" picks new presets but keeps the name, length and lullaby', () => {
    let seed = 0;
    const rand = () => ((seed = (seed * 9301 + 49297) % 233280) / 233280);
    const form = { ...DEFAULT_FORM, childName: 'Ola', minutes: 3 as const };
    for (let i = 0; i < 20; i++) {
      const next = randomStory(form, rand);
      expect(HERO_PRESETS).toContain(next.hero);
      expect(PLACE_PRESETS).toContain(next.place);
      expect(THEME_PRESETS).toContain(next.theme);
      expect(next.hero).not.toBe(form.hero);
      expect(next.place).not.toBe(form.place);
      expect(next.theme).not.toBe(form.theme);
      expect(next).toMatchObject({ childName: 'Ola', minutes: 3, lullaby: true });
    }
  });

  it('walks writing -> reading -> lullaby with Polish progress labels', () => {
    let state: StoryState = storyReducer(INITIAL_STATE, { type: 'start' });
    expect(state.phase).toBe('writing');
    expect(phaseLabel(state)).toBe('Piszę bajkę…');
    expect(isBusy(state)).toBe(true);
    state = storyReducer(state, { type: 'generated', title: 'Smok i gwiazdy' });
    expect(phaseLabel(state)).toBe('Czytam: Smok i gwiazdy…');
    state = storyReducer(state, { type: 'finished', lullaby: true, now: 0, sleepMinutes: 20 });
    expect(state.phase).toBe('lullaby');
    expect(state.sleepAt).toBe(20 * 60_000);
    expect(phaseLabel(state, 0)).toBe('Gra usypianka. Ściszę radio za 20 min.');
    expect(storyReducer(state, { type: 'stop' })).toEqual(INITIAL_STATE);
  });

  it('ends without a sleep timer when the lullaby is off, and shows errors with retry state', () => {
    let state = storyReducer(storyReducer(storyReducer(INITIAL_STATE, { type: 'start' }), { type: 'generated', title: 'T' }),
      { type: 'finished', lullaby: false, now: 0, sleepMinutes: 20 });
    expect(state).toEqual(INITIAL_STATE);
    state = storyReducer(storyReducer(INITIAL_STATE, { type: 'start' }), { type: 'failed', error: 'Dziś była już darmowa bajka.' });
    expect(state.phase).toBe('error');
    expect(phaseLabel(state)).toBe('Dziś była już darmowa bajka.');
    expect(isBusy(state)).toBe(false);
    expect(storyReducer(state, { type: 'start' }).phase).toBe('writing'); // retry
  });

  it('ignores a late "generated" after the listener stopped', () => {
    const stopped = storyReducer(storyReducer(INITIAL_STATE, { type: 'start' }), { type: 'stop' });
    expect(storyReducer(stopped, { type: 'generated', title: 'x' }).phase).toBe('idle');
  });

  it('fades the master volume to zero over 60 s once the sleep time comes', () => {
    expect(SLEEP_FADE_MS).toBe(60_000);
    expect(sleepFadeVolume(999, 1000, 0.8)).toBe(0.8);
    expect(sleepFadeVolume(1000, 1000, 0.8)).toBeCloseTo(0.8);
    expect(sleepFadeVolume(31_000, 1000, 0.8)).toBeCloseTo(0.4);
    expect(sleepFadeVolume(61_000, 1000, 0.8)).toBeNull();
  });
});
