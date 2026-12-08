/**
 * "Wokale i Klimaty": vocal-led genres (dreamy, rap, 90s Eurodance, vocal house/trance, hard dance vocal).
 * Mirrors server/app/vocal_stations.py. Every station runs Lyria in VOCALIZATION mode (vocal hooks, chops and
 * cadences as an instrument; Lyria never sings real lyrics), so no negative prompt here excludes vocals.
 */
import type { MusicGroup, Station } from './stations';

export const VOCAL_GROUP_ID = 'vocal-moods' as const;

export const VOCAL_GROUP: MusicGroup = {
  id: VOCAL_GROUP_ID,
  name: 'Wokale i Klimaty',
  tagline: 'Dreamy, rap, eurodance 90s, vocal house, trance i hard dance z wokalem',
  color: '#ec4899',
  stations: [
    'dreamy-chmury',
    'rap-flow',
    'eurodance-90s',
    'vocal-house-diva',
    'vocal-trance-euforia',
    'soulful-deep-house',
    'hard-dance-vocal',
  ],
};

export const VOCAL_STATIONS: Station[] = [
  {
    id: 'dreamy-chmury',
    host: 'Ida',
    name: 'Dreamy Chmury',
    tagline: 'Dream pop, mgliste pady i eteryczne wokale w pogłosie',
    prompt:
      'Dreamy dream pop and dreamwave, soft airy female vocals floating in lush reverb, ethereal breathy vocal harmonies and wordless oohs, shimmering chorus-drenched guitars, warm hazy reverb pads, gentle slow drum machine groove, soft analog synth bass, weightless nostalgic twilight mood, washed-out lo-fi shoegaze haze',
    negative: 'lyrics, rap, harsh distortion, aggressive drums, EDM drops, metal, screaming',
    vocal: true,
    bpm: 92,
    density: 0.4,
    brightness: 0.52,
    category: 'chill',
    group: VOCAL_GROUP_ID,
  },
  {
    id: 'rap-flow',
    host: 'Marta',
    name: 'Rap Flow',
    tagline: 'Rapowy flow, ciężki bit i wokalne chopy na pierwszym planie',
    prompt:
      'Hip hop track with a male rapper, rhythmic rap vocal delivery up front, confident rap cadence and flow over the beat, hype vocal ad-libs and chopped vocal hooks, hard-hitting punchy drums with crisp snare, deep bass, dark piano loop and sampled strings, modern rap production, head-nodding groove',
    negative: 'singing choir, opera, EDM drops, four-on-the-floor house kick, distorted guitars, ambient pads',
    vocal: true,
    bpm: 92,
    density: 0.6,
    brightness: 0.5,
    category: 'energia',
    group: VOCAL_GROUP_ID,
  },
  {
    id: 'eurodance-90s',
    host: 'Max',
    name: 'Eurodance 90s',
    tagline: 'Wielkie żeńskie refreny, rapowa zwrotka i syntezatory z lat 1993-1997',
    prompt:
      'Classic 1990s Eurodance hit, 1993-1997 European dance anthem, 136 BPM four-on-the-floor kick with offbeat open hi-hats, bouncy octave synth bass, big detuned Euro synth lead riffs and stabs, powerful female diva vocal hook in the chorus, energetic male rap verse vibe, euphoric minor key, bright 90s rave piano',
    negative: 'lo-fi, trap 808, distorted guitars, slow tempo, dark ambient',
    vocal: true,
    bpm: 136,
    density: 0.74,
    brightness: 0.72,
    category: 'energia',
    group: VOCAL_GROUP_ID,
  },
  {
    id: 'vocal-house-diva',
    host: 'Zosia',
    name: 'Vocal House Diva',
    tagline: 'Klubowy house z potężnym głosem diwy i pianinem',
    prompt:
      'Uplifting vocal house and 90s diva house, powerful soulful female diva vocals and gospel vocal hooks, classic house piano chords, four-on-the-floor kick with shuffled hi-hats and claps, rolling warm bass line, euphoric peak-time club energy, polished warm production',
    negative: 'rap, trap 808, distorted guitars, dark techno, harsh noise',
    vocal: true,
    bpm: 124,
    density: 0.66,
    brightness: 0.66,
    category: 'energia',
    group: VOCAL_GROUP_ID,
  },
  {
    id: 'vocal-trance-euforia',
    host: 'Lena',
    name: 'Vocal Trance Euforia',
    tagline: 'Anielski wokal, supersaw i wielki break o świcie',
    prompt:
      'Euphoric uplifting vocal trance, angelic ethereal female vocals soaring over the breakdown, emotional vocal melody, huge supersaw chords, rolling offbeat trance bass, driving four-on-the-floor kick, plucked arpeggios, big reverb, sunrise festival mood',
    negative: 'rap, trap 808, distorted guitars, lo-fi, dark industrial, harsh noise',
    vocal: true,
    bpm: 138,
    density: 0.7,
    brightness: 0.64,
    category: 'energia',
    group: VOCAL_GROUP_ID,
  },
  {
    id: 'soulful-deep-house',
    host: 'Helena',
    name: 'Soulful Deep House',
    tagline: 'Ciepły deep house, Rhodes i miękki soulowy wokal',
    prompt:
      'Soulful vocal deep house, warm smooth soulful female vocals and soft vocal harmonies, jazzy Rhodes electric piano chords, deep round bass line, steady swung four-on-the-floor groove with soft percussion, warm late-night lounge mood, smooth polished analog production',
    negative: 'rap, trap 808, distorted guitars, harsh EDM drops, aggressive techno',
    vocal: true,
    bpm: 120,
    density: 0.52,
    brightness: 0.5,
    category: 'chill',
    group: VOCAL_GROUP_ID,
  },
  {
    id: 'hard-dance-vocal',
    host: 'Wiktor',
    name: 'Hard Dance Vocal',
    tagline: 'Twardy wykop, reverse-bass i wokalne hooki na szczycie nocy',
    prompt:
      'High-energy European hard dance with vocals, 150 BPM, punchy reverse-bass and driving rave kick, anthemic female vocal hooks and chopped vocal shouts, euphoric hardstyle melody leads, energetic offbeat stabs, crisp open hi-hats, relentless peak-time club drive',
    negative: 'lo-fi, slow tempo, acoustic guitar, jazz, ambient, muddy mix',
    vocal: true,
    bpm: 150,
    density: 0.82,
    brightness: 0.58,
    category: 'energia',
    group: VOCAL_GROUP_ID,
  },
];
