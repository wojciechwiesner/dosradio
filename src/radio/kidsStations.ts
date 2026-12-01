/**
 * "Dla dzieci": three gentle instrumental stations. Mirrors server/app/kids.py.
 * News breaks, ads/spots and comment readouts are off on these stations (see isKidsStation).
 */
import type { MusicGroup, Station } from './stations';

export const KIDS_GROUP_ID = 'dzieci' as const;
export const LULLABY_STATION_ID = 'dzieci-usypianki';
export const KIDS_NEGATIVE = 'vocals, singing, harsh noise, distortion, aggressive drums, scary';

export const KIDS_GROUP: MusicGroup = {
  id: KIDS_GROUP_ID,
  name: 'Dla dzieci',
  tagline: 'Wesoła zabawa, bajkowe przygody i usypianki',
  color: '#f6a5c0',
  stations: ['dzieci-zabawa', 'dzieci-przygoda', LULLABY_STATION_ID],
};

export const KIDS_STATIONS: Station[] = [
  {
    id: 'dzieci-zabawa',
    host: 'Zosia',
    name: 'Wesoła zabawa',
    tagline: 'Ukulele, dzwonki i marimba do wspólnej zabawy',
    prompt:
      "bright playful children's music, cheerful ukulele strumming, sparkling glockenspiel melody, bouncy wooden marimba, light hand claps, happy sunny playground mood, gentle and friendly, instrumental",
    negative: KIDS_NEGATIVE,
    bpm: 110,
    density: 0.45,
    brightness: 0.7,
    category: 'energia',
    group: KIDS_GROUP_ID,
  },
  {
    id: 'dzieci-przygoda',
    host: 'Zosia',
    name: 'Bajkowa przygoda',
    tagline: 'Pizzicato, flet i klarnet jak z baśni',
    prompt:
      'whimsical fairy tale orchestral music for children, playful string pizzicato, light flute and clarinet melodies, soft harp, curious magical adventure mood, warm and gentle, instrumental',
    negative: KIDS_NEGATIVE,
    bpm: 96,
    density: 0.4,
    brightness: 0.55,
    category: 'chill',
    group: KIDS_GROUP_ID,
  },
  {
    id: LULLABY_STATION_ID,
    host: 'Zosia',
    name: 'Usypianki',
    tagline: 'Pozytywka, celesta i ciepłe plamy na dobranoc',
    prompt:
      'soft lullaby for children falling asleep, delicate music box melody, gentle celesta, warm soft pads, slow and calm, no percussion, soothing bedtime, instrumental',
    negative: `${KIDS_NEGATIVE}, drums, percussion`,
    bpm: 62,
    density: 0.2,
    brightness: 0.3,
    category: 'noc',
    group: KIDS_GROUP_ID,
  },
];

const KIDS_IDS = new Set(KIDS_STATIONS.map((s) => s.id));

/** True for the kids stations (by id or by group, so a catalog override keeps the gate). */
export function isKidsStation(station: Pick<Station, 'id' | 'group'> | string | null | undefined): boolean {
  if (!station) return false;
  if (typeof station === 'string') return KIDS_IDS.has(station);
  return KIDS_IDS.has(station.id) || station.group === KIDS_GROUP_ID;
}
