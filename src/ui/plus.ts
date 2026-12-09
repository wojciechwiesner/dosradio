/**
 * AmbiRadio Plus panel: "Twoje źródła" (own keywords + RSS feeds), the duet podcast
 * generator (with radio bumpers) and the YouTube pill form from pill.ts. Always visible:
 * without Plus the panel and "Moje podcasty" stay on the page and every action shows the
 * Plus notice (#plusLock) instead; the server gates every /radio-api/plus route anyway.
 */
import { getSharedAudioContext } from '../audio/iosAudioUnlock';
import { radioApi, type DigestStory, type PodcastListItem, type PodcastManifest, type SharedPodcast } from '../radio/radioApi';
import { initPill } from './pill';
import { renderPodcastList, renderSharedList } from './podcastList';
import { planPodcastChapters, type ChapterPart } from '../radio/podcastProgramme';

const MAX_KEYWORDS = 20;
const MAX_RSS_FEEDS = 10;
const MAX_DIGEST_PLAYS = 8;

const PLAY_SVG = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';
const STOP_SVG = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h12v12H6z"/></svg>';
const MIC_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>';

export interface PlusOptions {
  onStatus: (text: string, isError?: boolean) => void;
  /** Radio must yield its audio output while a digest is playing. */
  stopRadio: () => void;
  /** Ensures the live radio music bed is running and ducked while spoken Plus podcasts play. */
  setVoiceBed?: (active: boolean, keepLock?: boolean) => Promise<void>;
  /** Puts a finished YouTube pill into the radio programme; the radio keeps playing. */
  enqueuePill: (pill: { id: string; title: string; parts: AudioPart[] }) => Promise<void>;
}

/** One audio file of a sequence; `kind` decides whether its edges are faded (music and bumpers). */
export interface AudioPart {
  kind: string;
  url: string;
}

const FADE_SECONDS = 1.5;
const FADED_KINDS = new Set(['music', 'bumper']);
const SCHEDULE_PAD_S = 0.05;
const SCHEDULE_AHEAD_S = 0.4;
const POLL_MS = 100;

/**
 * Plays audio parts back to back through the shared Web Audio graph. The next part is decoded
 * while the current one plays and scheduled on the audio clock, so there are no gaps; music
 * and bumper parts get a 1.5 s fade on both edges.
 */
export class SequencePlayer {
  private generation = 0;
  private active = false;
  private readonly ctx = getSharedAudioContext();
  private readonly sources = new Set<AudioBufferSourceNode>();

  get isPlaying(): boolean {
    return this.active;
  }

  stop(): void {
    this.generation++;
    this.active = false;
    for (const source of this.sources) {
      try { source.stop(); } catch { /* already ended */ }
    }
    this.sources.clear();
  }

  async play(title: string, parts: AudioPart[], onStatus: (text: string) => void): Promise<void> {
    this.active = true;
    const generation = ++this.generation;
    try {
      let cursor = 0;
      let pending = parts.length ? this.load(parts[0].url) : null;
      for (let index = 0; index < parts.length; index++) {
        const buffer = await pending;
        if (generation !== this.generation || !buffer) return;
        pending = index + 1 < parts.length ? this.load(parts[index + 1].url) : null; // decode ahead
        onStatus(`Odtwarzam: ${title} (${index + 1}/${parts.length})`);
        const startAt = Math.max(this.ctx.currentTime + SCHEDULE_PAD_S, cursor);
        cursor = startAt + buffer.duration;
        this.schedule(buffer, parts[index].kind, startAt);
        await this.waitUntil(cursor - SCHEDULE_AHEAD_S, generation);
      }
      await this.waitUntil(cursor, generation);
      if (generation === this.generation) onStatus(`${title} — zakończone. Kliknij Graj, żeby wrócić do radia.`);
    } finally {
      if (generation === this.generation) this.active = false;
    }
  }

  private load(url: string): Promise<AudioBuffer> {
    const decoded = radioApi.audio(url).then((data) => this.ctx.decodeAudioData(data));
    decoded.catch(() => undefined); // surfaced by the await in play(); avoids an unhandled rejection after stop()
    return decoded;
  }

  private schedule(buffer: AudioBuffer, kind: string, startAt: number): void {
    const source = this.ctx.createBufferSource();
    source.buffer = buffer;
    const gain = this.ctx.createGain();
    const peak = 0.42; // matches VOICE_GAIN so spoken turns sit cleanly over the 0.24 ducked radio bed
    if (FADED_KINDS.has(kind)) {
      const fade = Math.min(FADE_SECONDS, buffer.duration / 2);
      gain.gain.setValueAtTime(0, startAt);
      gain.gain.linearRampToValueAtTime(peak, startAt + fade);
      gain.gain.setValueAtTime(peak, startAt + buffer.duration - fade);
      gain.gain.linearRampToValueAtTime(0, startAt + buffer.duration);
    } else {
      gain.gain.setValueAtTime(peak, startAt);
    }
    source.connect(gain);
    gain.connect(this.ctx.destination);
    this.sources.add(source);
    source.onended = () => {
      this.sources.delete(source);
      try { gain.disconnect(); } catch { /* already disconnected */ }
    };
    source.start(startAt);
  }

  private async waitUntil(time: number, generation: number): Promise<void> {
    while (generation === this.generation && this.ctx.currentTime < time) {
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
    }
  }
}

/**
 * A whole podcast run (chapters + music breaks). `active` stays true during the breaks, so the
 * Stop buttons keep working while the station music plays between parts.
 */
class PodcastRun {
  private generation = 0;
  private running = false;
  private skip: (() => void) | null = null;

  get isActive(): boolean {
    return this.running;
  }

  begin(): number {
    this.running = true;
    return ++this.generation;
  }

  isCurrent(generation: number): boolean {
    return generation === this.generation && this.running;
  }

  end(generation: number): void {
    if (generation === this.generation) {
      this.running = false;
      this.skip = null;
    }
  }

  stop(): void {
    this.generation++;
    this.running = false;
    this.skip?.();
    this.skip = null;
  }

  /** Waits `ms` (station music plays); resolves early on skipBreak() or stop(). Ticks once a second. */
  async musicBreak(ms: number, generation: number, onTick: (leftS: number) => void): Promise<void> {
    const until = Date.now() + ms;
    await new Promise<void>((resolve) => {
      const timer = setInterval(() => {
        const left = Math.max(0, Math.round((until - Date.now()) / 1000));
        if (!this.isCurrent(generation) || left <= 0) { clearInterval(timer); this.skip = null; resolve(); return; }
        onTick(left);
      }, 1000);
      this.skip = () => { clearInterval(timer); this.skip = null; resolve(); };
      onTick(Math.round(ms / 1000));
    });
  }

  skipBreak(): boolean {
    if (!this.skip) return false;
    this.skip();
    return true;
  }
}

const player = new SequencePlayer();
const podcastRun = new PodcastRun();

/** Skips the music break of the running podcast (button in the status line / panel). */
export function skipPodcastBreak(): boolean {
  return podcastRun.skipBreak();
}

function podcastBusy(): boolean {
  return player.isPlaying || podcastRun.isActive;
}

function stopPodcast(): void {
  podcastRun.stop();
  player.stop();
}

const $ = <T extends HTMLElement>(id: string): T => {
  const element = document.getElementById(id);
  if (!element) throw new Error(`missing #${id}`); // autocheck spot: page and script must match
  return element as T;
};

let options: PlusOptions;
let digestParts: AudioPart[] = [];
/** Last known Plus state from /radio-api/me; the panel stays visible either way. */
let hasPlus = false;

export const PLUS_LOCK_TEXT = 'Ta funkcja jest częścią AmbiRadio Plus. Twoje podcasty czekają: wróć do Plus, żeby je generować i odtwarzać.';

/** Opens the Plus plans modal owned by billing.ts (separate module: we click its badge). */
function openPlans(): void {
  document.getElementById('drplus-badge')?.click();
}

/**
 * Gate for every Plus action. Without Plus it shows the notice next to the panel, flashes it
 * and returns false; the server still answers 402 on its own.
 */
function requirePlus(): boolean {
  if (hasPlus) return true;
  showLock(true);
  const lock = document.getElementById('plusLock');
  if (lock) {
    lock.classList.remove('nudge');
    void lock.offsetWidth; // restart the animation
    lock.classList.add('nudge');
    lock.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  options?.onStatus(PLUS_LOCK_TEXT, true);
  return false;
}

function showLock(visible: boolean): void {
  const lock = document.getElementById('plusLock');
  if (lock) lock.hidden = !visible;
}

/** A 402 from /radio-api/plus/* means Plus ran out mid-session: switch to the locked state. */
function isPlusRequired(error: unknown): boolean {
  return error instanceof Error && error.message.includes('AmbiRadio Plus');
}

export function isPlusAudioPlaying(): boolean {
  return podcastBusy();
}

export function stopPlusAudio(): void {
  stopPodcast();
}

export function initPlus(events: PlusOptions): void {
  options = events;
  $<HTMLButtonElement>('podcastBtn').innerHTML = `${MIC_SVG} Wygeneruj podcast`;
  $('plusPrefsForm').addEventListener('submit', (event) => { event.preventDefault(); if (requirePlus()) void savePreferences(); });
  $('podcastForm').addEventListener('submit', (event) => { event.preventDefault(); if (requirePlus()) void handlePodcast(); });
  $('plusDigestPlay').addEventListener('click', () => { if (requirePlus()) void playDigest(); });
  document.getElementById('plusLockBtn')?.addEventListener('click', openPlans);
  initPill({ onStatus: events.onStatus, enqueue: events.enqueuePill, requirePlus });
  initSharing();
}

/**
 * Called by the page whenever /radio-api/me changes. The panel and "Moje podcasty" stay visible
 * without Plus; using them shows the Plus notice instead of hiding the section.
 */
export async function refreshPlusPanel(plus: boolean): Promise<void> {
  hasPlus = plus;
  $('plusPanel').hidden = false;
  showLock(!plus);
  if (!plus) {
    stopPlusAudio();
    $('plusDigestPlay').hidden = true;
    await refreshPodcastList(); // expired accounts still see their podcasts (play asks for Plus)
    return;
  }
  try {
    const prefs = await radioApi.newsPreferences();
    $<HTMLInputElement>('plusKeywords').value = prefs.keywords.join(', ');
    $<HTMLTextAreaElement>('plusFeeds').value = prefs.rss_feeds.join('\n');
    await renderDigest();
  } catch (error) {
    if (isPlusRequired(error)) { hasPlus = false; showLock(true); return; }
    options.onStatus((error as Error).message, true);
  }
  await refreshPodcastList();
}

// --- preferences ------------------------------------------------------------------

async function savePreferences(): Promise<void> {
  const info = $('plusPrefsInfo');
  const keywords = $<HTMLInputElement>('plusKeywords').value.split(/[,;\n]/).map((word) => word.trim()).filter(Boolean);
  const feeds = $<HTMLTextAreaElement>('plusFeeds').value.split('\n').map((feed) => feed.trim()).filter(Boolean);
  if (keywords.length > MAX_KEYWORDS) {
    info.textContent = `Maksymalnie ${MAX_KEYWORDS} słów kluczowych.`;
    return;
  }
  if (feeds.length > MAX_RSS_FEEDS) {
    info.textContent = `Maksymalnie ${MAX_RSS_FEEDS} kanałów RSS.`;
    return;
  }
  if (feeds.some((feed) => !/^https?:\/\//i.test(feed))) {
    info.textContent = 'Każdy kanał RSS musi zaczynać się od http:// albo https://.';
    return;
  }
  const save = $<HTMLButtonElement>('plusPrefsSave');
  save.disabled = true;
  try {
    await radioApi.saveNewsPreferences(keywords, feeds);
    info.textContent = 'Zapisano. Zaznacz temat "Moje źródła" w wiadomościach, a radio będzie je czytać.';
    await renderDigest();
  } catch (error) {
    info.textContent = (error as Error).message;
  } finally {
    save.disabled = false;
  }
}

// --- personalized digest ------------------------------------------------------------

async function renderDigest(): Promise<void> {
  const digest = await radioApi.newsDigest();
  if (!digest.personal) {
    $('plusDigestHead').textContent = digest.fallback
      ? 'Twoje kanały nie odpowiadają — na antenie globalne wydanie'
      : 'Dodaj słowa kluczowe albo kanały RSS, żeby słuchać własnych wiadomości';
    $('plusDigest').replaceChildren();
    $('plusDigestPlay').hidden = true;
    digestParts = [];
    return;
  }
  $('plusDigestHead').textContent = `Najświeższe z twoich źródeł (${digest.stories.length})`;
  $('plusDigestPlay').hidden = false;
  digestParts = digest.stories.slice(0, MAX_DIGEST_PLAYS)
    .map((story) => ({ kind: 'voice', url: `/radio-api/story/${story.id}.wav` }));
  $('plusDigest').replaceChildren(...digest.stories.map((story) => digestItem(story)));
}

function digestItem(story: DigestStory): HTMLLIElement {
  const item = document.createElement('li');
  const tag = document.createElement('span');
  tag.className = 'tag';
  tag.textContent = 'twoje';
  const link = document.createElement('a');
  link.href = story.source_url;
  link.target = '_blank';
  link.rel = 'noopener';
  link.textContent = story.title;
  item.append(tag, link);
  return item;
}

async function playDigest(): Promise<void> {
  if (!digestParts.length) return;
  if (podcastBusy()) {
    stopPodcast();
    options.onStatus('Zatrzymano.');
    return;
  }
  options.stopRadio();
  try {
    await player.play('Twoje wiadomości', digestParts, options.onStatus);
  } catch (error) {
    options.onStatus((error as Error).message, true);
  }
}

// --- duet podcast --------------------------------------------------------------------

async function handlePodcast(): Promise<void> {
  const button = $<HTMLButtonElement>('podcastBtn');
  if (podcastBusy()) {
    stopPodcast();
    await options.setVoiceBed?.(false, false);
    options.onStatus('Zatrzymano podcast — gra Twoja stacja.');
    return;
  }
  const topic = $<HTMLInputElement>('podcastTopic').value.trim();
  button.disabled = true;
  options.onStatus(topic ? `Generuję audycję w częściach: ${topic}...` : 'Generuję dzisiejszą audycję...');
  try {
    const manifest: PodcastManifest = await radioApi.podcast(topic || undefined);
    void refreshPodcastList();
    await playManifest(manifest, () => {
      button.disabled = false;
      button.innerHTML = `${STOP_SVG} Zatrzymaj`;
    });
  } catch (error) {
    options.onStatus((error as Error).message, true);
  } finally {
    button.disabled = false;
    button.innerHTML = `${MIC_SVG} Wygeneruj podcast`;
  }
}

/**
 * Plays a podcast as part of the programme: spoken chapters over the ducked station, then the
 * station music at full volume for a real break (PODCAST_BREAK_MS, ~3 min between parts), the
 * "Ciekawostka" spot after the first break, and so on until the outro. Stop ends it anywhere,
 * "Pomiń przerwę" (skipPodcastBreak) jumps to the next part. Used by the generator, "Moje
 * podcasty" and "Udostępnione". `onStarted` fires once the radio yielded and playback begins.
 */
async function playManifest(manifest: Pick<PodcastManifest, 'title' | 'parts'>, onStarted?: () => void): Promise<void> {
  const run = podcastRun.begin();
  let bedEngaged = false;
  try {
    const spokenParts = (manifest.parts as ChapterPart[]).filter((p) => p.kind !== 'music');
    if (options.setVoiceBed) {
      await options.setVoiceBed(true, true);
      bedEngaged = true;
      await new Promise((r) => setTimeout(r, 320));
    } else {
      options.stopRadio();
    }
    onStarted?.();
    const chapters = planPodcastChapters(spokenParts);
    for (const [index, chapter] of chapters.entries()) {
      if (!podcastRun.isCurrent(run)) return;
      await options.setVoiceBed?.(true, true);
      await player.play(`${manifest.title} · ${chapter.name}`, chapter.items, options.onStatus);
      if (!podcastRun.isCurrent(run) || chapter.breakMs <= 0) continue;
      const next = chapters[index + 1]?.name ?? 'dalej';
      await options.setVoiceBed?.(false, true); // music back to full volume, radio host stays quiet
      setBreakUi(true);
      await podcastRun.musicBreak(chapter.breakMs, run, (left) =>
        options.onStatus(`Przerwa muzyczna w audycji „${manifest.title}”. ${next} za ${formatLeft(left)}.`));
      setBreakUi(false);
      if (!podcastRun.isCurrent(run)) return;
      if (chapter.spot) await playSpot();
    }
  } finally {
    setBreakUi(false);
    podcastRun.end(run);
    if (bedEngaged) await options.setVoiceBed?.(false, false);
  }
}

async function playSpot(): Promise<void> {
  try {
    const sr = await fetch('/radio-api/social/spot', { credentials: 'include' });
    const sd = (await sr.json()) as { skip?: boolean; spot?: { title?: string; audio_url?: string } };
    if (!sd.skip && sd.spot?.audio_url) {
      await options.setVoiceBed?.(true, true);
      await player.play(sd.spot.title || 'Ciekawostka AmbiRadio', [{ kind: 'voice', url: sd.spot.audio_url }], options.onStatus);
    }
  } catch { /* non-fatal */ }
}

/** 185 -> "3:05". */
export function formatLeft(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function setBreakUi(onBreak: boolean): void {
  const skip = document.getElementById('podcastSkipBreak');
  if (skip) skip.hidden = !onBreak;
}

// --- "Moje podcasty" ---------------------------------------------------------------

const listActions = {
  share: (item: PodcastListItem) => void openShare(item),
  togglePublic: (item: PodcastListItem) => void togglePublic(item),
  remove: (item: PodcastListItem) => void removeShared(item),
};

async function refreshPodcastList(): Promise<void> {
  try {
    renderPodcastList($('myPodcasts'), await radioApi.myPodcasts(), (item) => void playListed(item), listActions);
  } catch (error) {
    if (isPlusRequired(error)) return; // anonymous without Plus: the empty list stays as is
    options.onStatus((error as Error).message, true);
  }
}

async function playListed(item: Pick<PodcastListItem, 'title' | 'parts'>): Promise<void> {
  if (podcastBusy()) {
    stopPodcast();
    await options.setVoiceBed?.(false, false);
    options.onStatus('Zatrzymano podcast — gra Twoja stacja.');
    return;
  }
  if (!requirePlus()) return;
  try {
    await playManifest(item, undefined);
  } catch (error) {
    options.onStatus((error as Error).message, true);
  }
}

// --- Sharing -------------------------------------------------------------------------

let shareItem: PodcastListItem | null = null;

function shareUrl(path: string): string {
  return new URL(path, window.location.origin).toString();
}

function loginNeeded(error: unknown): boolean {
  return error instanceof Error && error.message.includes('Zaloguj');
}

async function openShare(item: PodcastListItem): Promise<void> {
  shareItem = item;
  const form = $<HTMLFormElement>('podcastShareForm');
  $('podcastShareTitle').textContent = item.title || 'Podcast';
  $<HTMLInputElement>('podcastShareEmail').value = '';
  $('podcastShareInfo').textContent = '';
  form.hidden = false;
  try {
    const res = await radioApi.sharePodcast(item.id);
    $<HTMLInputElement>('podcastShareLink').value = shareUrl(res.share_path);
  } catch (error) {
    $('podcastShareInfo').textContent = (error as Error).message;
  }
  form.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function sendShare(): Promise<void> {
  if (!shareItem) return;
  const email = $<HTMLInputElement>('podcastShareEmail').value.trim();
  const info = $('podcastShareInfo');
  try {
    const res = await radioApi.sharePodcast(shareItem.id, email);
    $<HTMLInputElement>('podcastShareLink').value = shareUrl(res.share_path);
    info.textContent = !email
      ? 'Link gotowy. Wyślij go komuś, a podcast zapisze się na jego liście po otwarciu.'
      : res.delivered
        ? `Gotowe: podcast jest już na liście ${email}.`
        : 'Nie ma konta z tym adresem. Wyślij tej osobie link, podcast zapisze się po zalogowaniu.';
  } catch (error) {
    info.textContent = (error as Error).message;
  }
}

async function copyShare(): Promise<void> {
  const link = $<HTMLInputElement>('podcastShareLink').value;
  if (!link) return;
  try {
    await navigator.clipboard.writeText(link);
    $('podcastShareInfo').textContent = 'Skopiowano link.';
  } catch {
    $<HTMLInputElement>('podcastShareLink').select();
  }
}

async function togglePublic(item: PodcastListItem): Promise<void> {
  const isPublic = item.share_status === 'public' || item.share_status === 'review';
  try {
    if (isPublic) {
      await radioApi.unpublishPodcast(item.id);
      options.onStatus('Podcast wycofany z udostępnionych dla wszystkich.');
    } else {
      const res = await radioApi.publishPodcast(item.id);
      options.onStatus(res.message || 'Wysłano do udostępnionych.', res.status === 'rejected' || res.status === 'hidden');
    }
  } catch (error) {
    options.onStatus((error as Error).message, true);
  }
  await refreshPodcastList();
  await refreshShared();
}

async function removeShared(item: PodcastListItem): Promise<void> {
  try {
    await radioApi.removeSharedPodcast(item.id);
  } catch (error) {
    options.onStatus((error as Error).message, true);
  }
  await refreshPodcastList();
}

let sharedQuery = '';

async function refreshShared(): Promise<void> {
  const list = document.getElementById('sharedPodcasts');
  if (!list) return;
  try {
    renderSharedList(list, await radioApi.sharedPodcasts(sharedQuery),
      (item) => void playShared(item), (item) => void saveShared(item.token));
  } catch (error) {
    list.replaceChildren();
    const li = document.createElement('li');
    li.className = 'empty';
    li.textContent = (error as Error).message;
    list.append(li);
  }
}

async function playShared(item: SharedPodcast): Promise<void> {
  if (podcastBusy() || !requirePlus()) { await playListed({ title: item.title, parts: [] }); return; }
  try {
    await playListed(await radioApi.podcastManifest(item.id));
  } catch (error) {
    options.onStatus((error as Error).message, true);
  }
}

async function saveShared(token: string, quiet = false): Promise<boolean> {
  try {
    const res = await radioApi.claimSharedPodcast(token);
    if (!quiet || !res.own) options.onStatus(res.own ? 'To Twój podcast, jest już na Twojej liście.' : `Zapisano „${res.podcast.title}” na Twojej liście.`);
    await refreshPodcastList();
    return true;
  } catch (error) {
    options.onStatus(loginNeeded(error) ? 'Zaloguj się, żeby zapisać ten podcast na swojej liście.' : (error as Error).message, true);
    return false;
  }
}

/** ?podcast=sp_... link: shows what was shared and saves it on the list after login. */
async function openSharedLink(): Promise<void> {
  const token = new URLSearchParams(window.location.search).get('podcast');
  if (!token) return;
  try {
    const podcast = await radioApi.sharedPodcast(token);
    options.onStatus(`${podcast.owner_name || 'Ktoś'} udostępnił(a) Ci podcast „${podcast.title}”.`);
    if (await saveShared(token, true)) {
      const url = new URL(window.location.href);
      url.searchParams.delete('podcast');
      window.history.replaceState(null, '', url.toString());
    }
  } catch (error) {
    options.onStatus((error as Error).message, true);
  }
}

function initSharing(): void {
  if (!document.getElementById('podcastShareForm') || !document.getElementById('sharedSearchForm')) return; // older pages / tests
  $('podcastShareForm').addEventListener('submit', (event) => { event.preventDefault(); void sendShare(); });
  $('podcastShareCopy').addEventListener('click', () => void copyShare());
  $('podcastShareClose').addEventListener('click', () => { $('podcastShareForm').hidden = true; shareItem = null; });
  $('podcastSkipBreak').addEventListener('click', () => { if (skipPodcastBreak()) options.onStatus('Pomijam przerwę, wracamy do audycji.'); });
  $('sharedSearchForm').addEventListener('submit', (event) => {
    event.preventDefault();
    sharedQuery = $<HTMLInputElement>('sharedSearch').value.trim();
    void refreshShared();
  });
  void refreshShared();
  void openSharedLink();
}
