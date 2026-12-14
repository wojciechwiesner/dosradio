// @vitest-environment jsdom
import { describe, it, expect, vi } from 'vitest';
import { podsPane } from '../orbita/src/panes.js';
import { PODCAST_BREAKS_MS } from '../orbita/src/engine.js';
import { PODCAST_BREAK_MS } from '../src/radio/podcastProgramme';

function fakeApp(over: Record<string, unknown> = {}) {
  return {
    api: { live: true },
    me: { registered: true, plus: true },
    engine: { pills: { progress: () => [] } },
    sales: { credit: 0, showcasePodcast: () => ({ title: 'Demo' }) },
    podState: { pills: [], current: null, mine: [], shared: [], sharedQuery: '' },
    podAction: vi.fn(),
    searchShared: vi.fn(),
    generatePodcast: vi.fn(),
    playShowcase: vi.fn(),
    ...over,
  };
}

function render(app: ReturnType<typeof fakeApp>) {
  const root = document.createElement('div');
  const pane = podsPane(app);
  root.innerHTML = pane.html;
  pane.bind(root);
  return root;
}

describe('Orbita: podcast sharing in the Podcasts pane', () => {
  it('breaks match Classic', () => {
    expect(PODCAST_BREAKS_MS).toEqual(PODCAST_BREAK_MS);
  });

  it('own podcast: play, share and share-with-everyone wired to app.podAction', () => {
    const app = fakeApp();
    app.podState.mine = [
      { id: 'ep1', title: 'Sen', status: 'ready', source: 'plus' },
      { id: 'ep2', title: 'Kawa', status: 'ready', source: 'shared', from_name: 'ola' },
      { id: 'ep3', title: 'Pub', status: 'ready', source: 'plus', share_status: 'public' },
    ] as never;
    const root = render(app);
    const acts = [...root.querySelectorAll('[data-podact]')].map((b) => `${(b as HTMLElement).dataset.podact}:${(b as HTMLElement).dataset.id ?? ''}`);
    expect(acts).toEqual(expect.arrayContaining(['play:ep1', 'share:ep1', 'publish:ep1', 'remove:ep2', 'unpublish:ep3']));
    expect(acts).not.toContain('share:ep2'); // someone else's podcast cannot be re-shared
    expect(root.textContent).toContain('ola');
    (root.querySelector('[data-podact="share"]') as HTMLButtonElement).click();
    expect(app.podAction).toHaveBeenCalledWith('share', 'ep1', undefined);
  });

  it('shared list: search submits the query, rows show the author and a save button', () => {
    const app = fakeApp();
    app.podState.shared = [{ id: 'e9', title: 'Stoicy', owner_name: 'bob', token: 'sp_abcdefgh12', summary: '', plays: 0, published_at: 1 }] as never;
    const root = render(app);
    expect(root.textContent).toContain('bob');
    (root.querySelector('#sharedQ') as HTMLInputElement).value = 'stoicy';
    (root.querySelector('#sharedForm') as HTMLFormElement).dispatchEvent(new Event('submit', { cancelable: true }));
    expect(app.searchShared).toHaveBeenCalledWith('stoicy');
    (root.querySelector('[data-podact="save"]') as HTMLButtonElement).click();
    expect(app.podAction).toHaveBeenCalledWith('save', undefined, 'sp_abcdefgh12');
  });

  it('anonymous listener sees the shared list but not "Moje podcasty" or save buttons', () => {
    const app = fakeApp({ me: { registered: false, plus: false } });
    app.podState.shared = [{ id: 'e9', title: 'Stoicy', owner_name: 'bob', token: 'sp_abcdefgh12', summary: '', plays: 0, published_at: 1 }] as never;
    const root = render(app);
    expect(root.querySelector('#sharedForm')).not.toBeNull();
    expect(root.querySelector('[data-podact="save"]')).toBeNull();
    expect(root.querySelector('[data-podact="share"]')).toBeNull();
  });

  it('escapes titles from other listeners', () => {
    const app = fakeApp();
    app.podState.shared = [{ id: 'x', title: '<img src=x onerror=alert(1)>', owner_name: '<b>', token: 'sp_abcdefgh12', summary: '', plays: 0, published_at: 1 }] as never;
    const root = render(app);
    expect(root.querySelector('img')).toBeNull();
    expect(root.querySelector('b')).toBeNull();
  });
});
