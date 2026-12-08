/**
 * Calm stations: "Sen" (sleep) and "Masaż i Spa" (massage room), including the two ASMR stations.
 * Mirrors server/app/calm_stations.py. Everything stays consonant: one Lyria `scale` per station,
 * major pentatonic prompts, drums muted in Lyria (`muteDrums`) and a negative prompt that bans vocals,
 * dissonance and sudden transients. The DJ stays out of the way (see PublicRadioEngine.onCalmStation).
 */
import type { MusicGroup, Station } from './stations';

export const SLEEP_GROUP_ID = 'sen' as const;
export const SPA_GROUP_ID = 'spa' as const;
export const CALM_GROUP_IDS: readonly string[] = [SLEEP_GROUP_ID, SPA_GROUP_ID];

export const CALM_NEGATIVE =
  'vocals, singing, voice, lyrics, choir, drums, percussion, beat, kick, snare, hi-hats, ' +
  'dissonance, out of tune notes, atonal, clashing chords, sudden transients, loud hits, ' +
  'distortion, harsh noise, bright leads, tempo changes';

export const CONSONANT_TAIL =
  'strictly in one key, consonant major pentatonic harmony only, no dissonance, no sudden transients, ' +
  'very soft attack, long smooth fades, no drums, no vocals, instrumental';

export const SLEEP_GROUP: MusicGroup = {
  id: SLEEP_GROUP_ID,
  name: 'Sen',
  tagline: 'Hipnotyczne drony, powolne pady i szept na dobranoc',
  color: '#4f46e5',
  stations: ['sen-delta', 'sen-theta', 'asmr-sen'],
};

export const SPA_GROUP: MusicGroup = {
  id: SPA_GROUP_ID,
  name: 'Masaż i Spa',
  tagline: 'Kobido, gorące kamienie, relaks i szept ASMR do gabinetu',
  color: '#0d9488',
  stations: ['spa-kobido', 'spa-gorace-kamienie', 'spa-relaks', 'asmr-szept'],
};

type CalmSpec = Pick<Station, 'id' | 'name' | 'tagline' | 'host' | 'group' | 'scale' | 'bpm' | 'density' | 'brightness'> & {
  prompt: string;
};

function calmStation(spec: CalmSpec): Station {
  return {
    ...spec,
    prompt: `${spec.prompt}, ${CONSONANT_TAIL}`,
    negative: CALM_NEGATIVE,
    vocal: false,
    category: 'chill',
    muteDrums: true,
  };
}

export const CALM_STATIONS: Station[] = [
  calmStation({
    id: 'sen-delta', name: 'Głęboki Sen', tagline: 'Drony i powolne pady, delikatny puls delta 2,5 Hz',
    host: 'Tymon', group: SLEEP_GROUP_ID, scale: 'A_MAJOR_G_FLAT_MINOR', bpm: 60, density: 0.1, brightness: 0.2,
    prompt:
      'Hypnotic deep sleep ambient drone in A major, warm sustained low drone on A, slowly evolving soft pads breathing in and out, sparse distant felt piano notes from the A major pentatonic, endless reverb tail',
  }),
  calmStation({
    id: 'sen-theta', name: 'Senne Fale', tagline: 'Miękkie fale padów i spokojny puls theta 5 Hz',
    host: 'Tymon', group: SLEEP_GROUP_ID, scale: 'D_MAJOR_B_MINOR', bpm: 60, density: 0.14, brightness: 0.24,
    prompt:
      'Slow dreamy sleep ambient in D major, gentle wave-like swells of warm analog pads, soft sine bass on D, delicate glass-like chimes far away playing the D major pentatonic, floating weightless calm',
  }),
  calmStation({
    id: 'asmr-sen', name: 'ASMR Sen', tagline: 'Szept na dobranoc, ciepłe pady i cichy deszcz',
    host: 'Tymon', group: SLEEP_GROUP_ID, scale: 'F_MAJOR_D_MINOR', bpm: 60, density: 0.08, brightness: 0.18,
    prompt:
      'Very quiet ASMR sleep soundscape in F major, soft gentle rain on a window, warm muffled pads, tiny soft music box notes from the F major pentatonic, cosy blanket intimacy, extremely calm and low volume',
  }),
  calmStation({
    id: 'spa-kobido', name: 'Kobido', tagline: 'Japoński masaż twarzy: miękkie koto, shakuhachi i woda',
    host: 'Nina', group: SPA_GROUP_ID, scale: 'D_MAJOR_B_MINOR', bpm: 62, density: 0.2, brightness: 0.3,
    prompt:
      'Japanese spa music for a Kobido facial massage, soft gently plucked koto in the D major pentatonic, breathy calm shakuhachi-like flute phrases, quiet flowing water, warm pads, zen tea garden serenity',
  }),
  calmStation({
    id: 'spa-gorace-kamienie', name: 'Gorące Kamienie', tagline: 'Ciepłe pady, misy i powolny oddech do masażu',
    host: 'Nina', group: SPA_GROUP_ID, scale: 'C_MAJOR_A_MINOR', bpm: 60, density: 0.18, brightness: 0.28,
    prompt:
      'Warm spa music for a hot stone massage in C major, deep warm sustained pads, soft singing bowl tones tuned to C, gentle harp arpeggios in the C major pentatonic, slow breathing rhythm, earthy cosy warmth',
  }),
  calmStation({
    id: 'spa-relaks', name: 'Spa Relaks', tagline: 'Spokojny fortepian, pady i szum fal w gabinecie',
    host: 'Nina', group: SPA_GROUP_ID, scale: 'G_MAJOR_E_MINOR', bpm: 64, density: 0.22, brightness: 0.32,
    prompt:
      'Relaxing spa massage music in G major, soft slow felt piano melody in the G major pentatonic, warm string pads, distant gentle ocean waves, airy and clean, peaceful wellness salon atmosphere',
  }),
  calmStation({
    id: 'asmr-szept', name: 'ASMR Szept', tagline: 'Szept z bliska, deszcz i delikatne tekstury',
    host: 'Nina', group: SPA_GROUP_ID, scale: 'B_FLAT_MAJOR_G_MINOR', bpm: 60, density: 0.1, brightness: 0.2,
    prompt:
      'Gentle ASMR soundscape in B flat major, very soft close textures, light rain, soft brushing and rustling textures, warm low pads, rare tiny bell notes from the B flat major pentatonic, quiet and intimate',
  }),
];

/** True for the "Sen" and "Masaż i Spa" stations: no DJ interruptions, long crossfades. */
export function isCalmStation(station: Pick<Station, 'id' | 'group'> | string | null | undefined): boolean {
  if (!station) return false;
  if (typeof station === 'string') return CALM_STATIONS.some((s) => s.id === station);
  return CALM_GROUP_IDS.includes(station.group ?? '') || CALM_STATIONS.some((s) => s.id === station.id);
}

/** Calm stations get a host filler at most this often (minutes), whatever interval the listener picked. */
export const CALM_MIN_BREAK_MINUTES = 60;

export function effectiveBreakInterval(interval: number, calm: boolean): number {
  return calm ? Math.max(interval, CALM_MIN_BREAK_MINUTES) : interval;
}

/**
 * Music gain under a whispering host on calm stations (-18.4 dB instead of -12.4 dB).
 * Measured 2026-12-08: the whisper sits at -19 LUFS, so under the regular 0.24 duck a loud
 * -14 LUFS music segment would cover it (-0.5 LU); at 0.12 it stays about +5.5 LU above the music.
 */
export const CALM_DUCK_LEVEL = 0.12;

/** Ducked music level: never louder than CALM_DUCK_LEVEL on calm stations; un-ducking (1) is untouched. */
export function effectiveDuckLevel(level: number, calm: boolean): number {
  return calm && level < 1 ? Math.min(level, CALM_DUCK_LEVEL) : level;
}

const MS_PER_MINUTE = 60_000;

/** The first filler after pressing play also waits at least CALM_MIN_BREAK_MINUTES on calm stations. */
export function effectiveFirstBreakDelayMs(delayMs: number, calm: boolean): number {
  return calm ? Math.max(delayMs, CALM_MIN_BREAK_MINUTES * MS_PER_MINUTE) : delayMs;
}
