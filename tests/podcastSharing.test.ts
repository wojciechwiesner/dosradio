// @vitest-environment jsdom
import { describe, it, expect, vi } from 'vitest';
import { planPodcastChapters, PODCAST_BREAK_MS } from '../src/radio/podcastProgramme';
import { renderPodcastList, renderSharedList } from '../src/ui/podcastList';
import type { PodcastListItem } from '../src/radio/radioApi';

const part = (section: string, n: number) => ({ kind: 'voice', url: `/${section}-${n}.wav`, section });

describe('podcast programme: chapters with music breaks', () => {
  it('splits a tagged podcast into intro, three parts and outro with breaks between', () => {
    const spoken = [
      part('intro', 1), part('intro', 2),
      part('part_1', 1), part('part_1', 2),
      part('part_2', 1), part('part_2', 2),
      part('part_3', 1), part('outro', 1),
    ];
    const chapters = planPodcastChapters(spoken);
    expect(chapters.map((c) => c.name)).toEqual(['Wejście', 'Część 1 z 3', 'Część 2 z 3', 'Część 3 z 3']);
    expect(chapters.map((c) => c.breakMs)).toEqual([
      PODCAST_BREAK_MS.afterIntro, PODCAST_BREAK_MS.betweenParts, PODCAST_BREAK_MS.betweenParts, 0,
    ]);
    expect(chapters[3].items.map((p) => p.section)).toEqual(['part_3', 'outro']); // outro closes the last part
    expect(chapters.filter((c) => c.spot).length).toBe(1);
    // every spoken part plays exactly once
    expect(chapters.flatMap((c) => c.items)).toHaveLength(spoken.length);
  });

  it('real music breaks: at least 2 minutes between parts', () => {
    expect(PODCAST_BREAK_MS.betweenParts).toBeGreaterThanOrEqual(120_000);
  });

  it('splits an older untagged podcast evenly', () => {
    const spoken = Array.from({ length: 11 }, (_, i) => ({ kind: 'voice', url: `/${i}.wav` }));
    const chapters = planPodcastChapters(spoken);
    expect(chapters[0].items).toHaveLength(1);
    expect(chapters.length).toBe(4);
    expect(chapters.flatMap((c) => c.items)).toHaveLength(11);
    expect(chapters.at(-1)!.breakMs).toBe(0);
  });

  it('a very short podcast plays in one go', () => {
    const chapters = planPodcastChapters([{ kind: 'voice', url: '/a.wav' }]);
    expect(chapters).toEqual([{ name: 'Audycja', items: [{ kind: 'voice', url: '/a.wav' }], breakMs: 0 }]);
  });
});

const item = (over: Partial<PodcastListItem>): PodcastListItem => ({
  id: 'ep1', title: 'Sen', summary: '', created_at: 1_796_000_000, parts: [], source: 'plus', status: 'ready', ...over,
});

describe('podcast list: share actions and badges', () => {
  it('own podcast offers Udostępnij + Udostępnij wszystkim, shared one shows who sent it', () => {
    const list = document.createElement('ul');
    const share = vi.fn();
    const togglePublic = vi.fn();
    const remove = vi.fn();
    renderPodcastList(list, [
      item({ id: 'mine' }),
      item({ id: 'pub', share_status: 'public' }),
      item({ id: 'from', source: 'shared', from_name: 'ola' }),
    ], vi.fn(), { share, togglePublic, remove });
    const rows = [...list.querySelectorAll('li')];
    const labels = (row: Element) => [...row.querySelectorAll('.plus-podcast-action')].map((b) => b.textContent);
    expect(labels(rows[0])).toEqual(['Udostępnij', 'Udostępnij wszystkim']);
    expect(labels(rows[1])).toEqual(['Udostępnij', 'Wycofaj ze wszystkich']);
    expect(rows[1].textContent).toContain('udostępniony wszystkim');
    expect(labels(rows[2])).toEqual(['Usuń z listy']);
    expect(rows[2].textContent).toContain('udostępnił(a): ola');
    (rows[0].querySelector('.plus-podcast-action') as HTMLButtonElement).click();
    expect(share).toHaveBeenCalledWith(expect.objectContaining({ id: 'mine' }));
  });

  it('hidden by moderation: no way to publish again', () => {
    const list = document.createElement('ul');
    renderPodcastList(list, [item({ share_status: 'hidden' })], vi.fn(), { share: vi.fn(), togglePublic: vi.fn() });
    expect(list.textContent).toContain('ukryty przez moderację');
    expect(list.textContent).not.toContain('Udostępnij wszystkim');
  });

  it('public list shows the author and an empty search message', () => {
    const list = document.createElement('ul');
    renderSharedList(list, [{ id: 'e', title: 'Kawa', summary: 's', owner_name: 'bob', token: 'sp_x', plays: 0, published_at: 1_796_000_000 }], vi.fn(), vi.fn());
    expect(list.textContent).toContain('od: bob');
    expect(list.textContent).toContain('Zapisz na mojej liście');
    renderSharedList(list, [], vi.fn());
    expect(list.textContent).toContain('Brak udostępnionych podcastów');
  });
});

describe('Classic page has the sharing UI', () => {
  it('index.html carries every id plus.ts binds', async () => {
    const { readFileSync } = await import('node:fs');
    const html = readFileSync('index.html', 'utf8');
    for (const id of ['podcastShareForm', 'podcastShareEmail', 'podcastShareLink', 'podcastShareCopy', 'podcastShareClose',
      'podcastShareInfo', 'podcastShareTitle', 'podcastSkipBreak', 'sharedSearchForm', 'sharedSearch', 'sharedPodcasts']) {
      expect(html).toContain(`id="${id}"`);
    }
  });
});
