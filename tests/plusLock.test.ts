// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

vi.mock('../src/ui/pill', () => ({ initPill: vi.fn() }));
vi.mock('../src/audio/iosAudioUnlock', () => ({ getSharedAudioContext: () => ({ currentTime: 0, state: 'running' }) }));

const PODCAST = {
  id: 'ep1', title: 'Sen i produktywność', site_title: null, source: 'plus', status: 'ready',
  created_at: 1_796_000_000, parts: [{ kind: 'voice', url: '/a.wav' }],
};

describe('Plus panel without Plus: stays visible, actions show the Plus notice', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.resetModules();
    document.body.innerHTML = `
      <section id="plusPanel" hidden>
        <div id="plusLock" hidden><span id="plusLockText"></span><button id="plusLockBtn"></button></div>
        <button id="podcastBtn"></button>
        <form id="plusPrefsForm"><input id="plusKeywords"><textarea id="plusFeeds"></textarea></form>
        <div id="plusDigestHead"></div><ul id="plusDigest"></ul><button id="plusDigestPlay"></button>
        <form id="podcastForm"><input id="podcastTopic" value="Sen"></form>
        <ul id="myPodcasts"></ul>
      </section>
      <button id="drplus-badge"></button>`;
    fetchMock = vi.fn(async (url: string) => {
      if (String(url).endsWith('/radio-api/plus/podcasts')) {
        return new Response(JSON.stringify({ podcasts: [PODCAST] }), { status: 200, headers: { 'content-type': 'application/json' } });
      }
      return new Response(JSON.stringify({ detail: 'Ta funkcja jest częścią AmbiRadio Plus.' }), { status: 402, headers: { 'content-type': 'application/json' } });
    });
    vi.stubGlobal('fetch', fetchMock);
    Element.prototype.scrollIntoView = vi.fn();
  });
  afterEach(() => vi.unstubAllGlobals());

  it('keeps the panel and the podcast list visible and shows the lock', async () => {
    const { initPlus, refreshPlusPanel } = await import('../src/ui/plus');
    initPlus({ onStatus: vi.fn(), stopRadio: vi.fn(), enqueuePill: vi.fn() });
    await refreshPlusPanel(false);
    expect(document.getElementById('plusPanel')!.hidden).toBe(false);
    expect(document.getElementById('plusLock')!.hidden).toBe(false);
    expect(document.getElementById('myPodcasts')!.textContent).toContain('Sen i produktywność');
  });

  it('generating a podcast without Plus shows the notice and sends no podcast request', async () => {
    const { initPlus, refreshPlusPanel, PLUS_LOCK_TEXT } = await import('../src/ui/plus');
    const onStatus = vi.fn();
    initPlus({ onStatus, stopRadio: vi.fn(), enqueuePill: vi.fn() });
    await refreshPlusPanel(false);
    fetchMock.mockClear();
    document.getElementById('podcastForm')!.dispatchEvent(new Event('submit', { cancelable: true }));
    expect(onStatus).toHaveBeenCalledWith(PLUS_LOCK_TEXT, true);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(document.getElementById('plusLock')!.classList.contains('nudge')).toBe(true);
  });

  it('the lock button opens the Plus plans (billing badge)', async () => {
    const { initPlus, refreshPlusPanel } = await import('../src/ui/plus');
    initPlus({ onStatus: vi.fn(), stopRadio: vi.fn(), enqueuePill: vi.fn() });
    await refreshPlusPanel(false);
    const badgeClick = vi.fn();
    document.getElementById('drplus-badge')!.addEventListener('click', badgeClick);
    (document.getElementById('plusLockBtn') as HTMLButtonElement).click();
    expect(badgeClick).toHaveBeenCalledTimes(1);
  });

  it('with Plus the lock is hidden', async () => {
    fetchMock.mockImplementation(async (url: string) => {
      const u = String(url);
      const body = u.endsWith('/podcasts') ? { podcasts: [] }
        : u.endsWith('/news-preferences') ? { keywords: [], rss_feeds: [] }
        : { personal: false, fallback: false, stories: [] };
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } });
    });
    const { initPlus, refreshPlusPanel } = await import('../src/ui/plus');
    initPlus({ onStatus: vi.fn(), stopRadio: vi.fn(), enqueuePill: vi.fn() });
    await refreshPlusPanel(true);
    expect(document.getElementById('plusLock')!.hidden).toBe(true);
  });
});
