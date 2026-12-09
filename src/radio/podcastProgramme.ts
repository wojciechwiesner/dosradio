/**
 * Podcast inside the programme: spoken chapters with real music breaks from the station
 * between them, so a podcast never plays as one uninterrupted talk block.
 *
 * Mirrors orbita/src/engine.js (PODCAST_BREAKS_MS); keep both in sync.
 */
export const PODCAST_BREAK_MS = {
  /** After the opening: short music bridge into the first part. */
  afterIntro: 45_000,
  /** Between spoken parts: a proper radio music block. */
  betweenParts: 180_000,
} as const;

export interface ChapterPart {
  kind: string;
  url: string;
  section?: string;
}

export interface PodcastChapter<P extends ChapterPart = ChapterPart> {
  name: string;
  items: P[];
  /** Music from the station after this chapter (0 = none, the podcast ends). */
  breakMs: number;
  /** Plays the short "Ciekawostka" spot after the break. */
  spot?: boolean;
}

const PART_SECTIONS = ['part_1', 'part_2', 'part_3'];

/**
 * Splits spoken parts into chapters. Manifests v4 tag every part with a section
 * (intro, part_1..3, outro); older ones are split evenly into three parts.
 */
export function planPodcastChapters<P extends ChapterPart>(spoken: P[]): PodcastChapter<P>[] {
  if (spoken.length <= 3) return [{ name: 'Audycja', items: spoken, breakMs: 0 }];
  const tagged = spoken.some((p) => p.section && p.section !== 'part_1');
  let intro: P[];
  let parts: P[][];
  let outro: P[];
  if (tagged) {
    intro = spoken.filter((p) => p.section === 'intro');
    outro = spoken.filter((p) => p.section === 'outro');
    parts = PART_SECTIONS.map((s) => spoken.filter((p) => p.section === s || (s === 'part_1' && !p.section)))
      .filter((items) => items.length > 0);
  } else {
    intro = [spoken[0]];
    outro = [spoken[spoken.length - 1]];
    const body = spoken.slice(1, -1);
    const size = Math.max(1, Math.ceil(body.length / 3));
    parts = [body.slice(0, size), body.slice(size, size * 2), body.slice(size * 2)].filter((items) => items.length > 0);
  }
  const chapters: PodcastChapter<P>[] = [];
  if (intro.length) chapters.push({ name: 'Wejście', items: intro, breakMs: parts.length ? PODCAST_BREAK_MS.afterIntro : 0 });
  parts.forEach((items, index) => {
    const last = index === parts.length - 1;
    chapters.push({
      name: `Część ${index + 1} z ${parts.length}`,
      items: last ? [...items, ...outro] : items,
      breakMs: last ? 0 : PODCAST_BREAK_MS.betweenParts,
      spot: index === 0 && !last,
    });
  });
  if (!parts.length && outro.length) chapters.push({ name: 'Wyjście', items: outro, breakMs: 0 });
  return chapters;
}
