/**
 * "Bajka na dobranoc": pure parts of the story card (presets, request body, state machine,
 * sleep-timer fade). No DOM, no audio, no network: the UI lives in src/ui/kidsStory.ts.
 */
import { isKidsStation, KIDS_GROUP_ID } from './kidsStations';
import type { Station } from './stations';

export const FIELD_MAX = 40;
export const STORY_LENGTHS = [3, 5, 8] as const;
export type StoryLength = (typeof STORY_LENGTHS)[number];
export const SLEEP_OPTIONS = [10, 20, 30] as const;
export const DEFAULT_SLEEP_MINUTES = 20;
export const SLEEP_FADE_MS = 60_000;

export const HERO_PRESETS = ['smok', 'kotek', 'piesek', 'robot', 'jednorożec'] as const;
export const PLACE_PRESETS = ['las', 'kosmos', 'morze', 'zamek'] as const;
export const THEME_PRESETS = ['przyjaźń', 'odwaga', 'sen'] as const;

export interface StoryForm {
  hero: string;
  place: string;
  theme: string;
  childName: string;
  minutes: StoryLength;
  lullaby: boolean;
  sleepMinutes: number;
}

export const DEFAULT_FORM: StoryForm = {
  hero: 'smok',
  place: 'las',
  theme: 'sen',
  childName: '',
  minutes: 5,
  lullaby: true,
  sleepMinutes: DEFAULT_SLEEP_MINUTES,
};

export interface StoryRequestBody {
  hero?: string;
  place?: string;
  theme?: string;
  child_name?: string;
  minutes: StoryLength;
  lullaby: boolean;
}

/** Show the card when the listener filters to the kids group or is on a kids station. */
export function shouldShowStoryCard(activeGroup: string | null | undefined, station: Pick<Station, 'id' | 'group'> | null): boolean {
  return activeGroup === KIDS_GROUP_ID || isKidsStation(station);
}

const clean = (value: string): string => value.replace(/\s+/g, ' ').trim().slice(0, FIELD_MAX);

/** Body for POST /radio-api/kids/story: trimmed, length-capped, empty fields left out. */
export function storyRequestBody(form: StoryForm): StoryRequestBody {
  const body: StoryRequestBody = {
    minutes: (STORY_LENGTHS as readonly number[]).includes(form.minutes) ? form.minutes : 5,
    lullaby: Boolean(form.lullaby),
  };
  const hero = clean(form.hero);
  const place = clean(form.place);
  const theme = clean(form.theme);
  const name = clean(form.childName);
  if (hero) body.hero = hero;
  if (place) body.place = place;
  if (theme) body.theme = theme;
  if (name) body.child_name = name;
  return body;
}

const pick = <T>(items: readonly T[], rand: () => number, avoid?: T): T => {
  const pool = items.length > 1 && avoid !== undefined ? items.filter((item) => item !== avoid) : items;
  return pool[Math.min(pool.length - 1, Math.floor(rand() * pool.length))];
};

/** "Losuj bajkę": a new hero, place and theme (each different from the current one); name and length stay. */
export function randomStory(form: StoryForm, rand: () => number = Math.random): StoryForm {
  return {
    ...form,
    hero: pick(HERO_PRESETS, rand, form.hero as (typeof HERO_PRESETS)[number]),
    place: pick(PLACE_PRESETS, rand, form.place as (typeof PLACE_PRESETS)[number]),
    theme: pick(THEME_PRESETS, rand, form.theme as (typeof THEME_PRESETS)[number]),
  };
}

export type StoryPhase = 'idle' | 'writing' | 'reading' | 'lullaby' | 'error';

export interface StoryState {
  phase: StoryPhase;
  title: string;
  error: string;
  /** Wall-clock ms when the sleep fade starts; null without a sleep timer. */
  sleepAt: number | null;
}

export const INITIAL_STATE: StoryState = { phase: 'idle', title: '', error: '', sleepAt: null };

export type StoryEvent =
  | { type: 'start' }
  | { type: 'generated'; title: string }
  | { type: 'finished'; lullaby: boolean; now: number; sleepMinutes: number }
  | { type: 'failed'; error: string }
  | { type: 'stop' };

export function storyReducer(state: StoryState, event: StoryEvent): StoryState {
  switch (event.type) {
    case 'start':
      return state.phase === 'writing' ? state : { ...INITIAL_STATE, phase: 'writing' };
    case 'generated':
      return state.phase === 'writing' ? { ...state, phase: 'reading', title: event.title } : state;
    case 'finished':
      if (state.phase !== 'reading') return state;
      return event.lullaby
        ? { ...state, phase: 'lullaby', sleepAt: event.now + Math.max(1, event.sleepMinutes) * 60_000 }
        : { ...INITIAL_STATE };
    case 'failed':
      return { ...INITIAL_STATE, phase: 'error', error: event.error || 'Nie udało się napisać bajki.' };
    case 'stop':
      return { ...INITIAL_STATE };
    default:
      return state;
  }
}

/** One line for the card's status area. */
export function phaseLabel(state: StoryState, now = Date.now()): string {
  switch (state.phase) {
    case 'writing':
      return 'Piszę bajkę…';
    case 'reading':
      return state.title ? `Czytam: ${state.title}…` : 'Czytam…';
    case 'lullaby': {
      if (state.sleepAt === null) return 'Gra usypianka.';
      const left = state.sleepAt - now;
      if (left <= 0) return 'Ściszam powoli. Dobranoc.';
      return `Gra usypianka. Ściszę radio za ${Math.max(1, Math.ceil(left / 60_000))} min.`;
    }
    case 'error':
      return state.error;
    default:
      return 'Wybierz bohatera, miejsce i temat albo wylosuj bajkę.';
  }
}

/** True while a request or playback is running (the main button turns into "Zatrzymaj"). */
export const isBusy = (state: StoryState): boolean => state.phase === 'writing' || state.phase === 'reading' || state.phase === 'lullaby';

/**
 * Master volume during the sleep timer: unchanged until `sleepAt`, then a linear fade to 0 over
 * SLEEP_FADE_MS. Returns null once the fade is over (time to stop the radio).
 */
export function sleepFadeVolume(now: number, sleepAt: number, startVolume: number, fadeMs = SLEEP_FADE_MS): number | null {
  if (now < sleepAt) return startVolume;
  const progress = (now - sleepAt) / fadeMs;
  if (progress >= 1) return null;
  return Math.max(0, startVolume * (1 - progress));
}
