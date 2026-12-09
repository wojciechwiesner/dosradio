/**
 * "Moje podcasty" list inside the Plus panel: pure rendering of the rows returned by
 * GET /radio-api/plus/podcasts. Playback is injected, so this file never touches audio.
 */
import type { PodcastListItem, SharedPodcast } from '../radio/radioApi';

export const EMPTY_TEXT = 'Tu pojawią się Twoje podcasty.';
export const STATUS_TEXT = { generating: 'w przygotowaniu', failed: 'nie udało się' } as const;

const PLAY_ICON = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
const PENDING_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>';
const FAILED_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></svg>';

const dateFormat = new Intl.DateTimeFormat('pl-PL', { day: 'numeric', month: 'long', year: 'numeric' });

/** Unix seconds -> "23 listopada 2026". */
export const formatPolishDate = (seconds: number): string => dateFormat.format(new Date(seconds * 1000));

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** Optional row actions; without them the list is read-only (older callers, tests). */
export interface PodcastRowActions {
  share?: (item: PodcastListItem) => void;
  togglePublic?: (item: PodcastListItem) => void;
  remove?: (item: PodcastListItem) => void;
}

export const SHARE_STATUS_TEXT: Record<string, string> = {
  public: 'udostępniony wszystkim',
  review: 'czeka na akceptację',
  rejected: 'nie przeszedł filtra',
  hidden: 'ukryty przez moderację',
};

function action(label: string, onClick: () => void, pressed?: boolean): HTMLButtonElement {
  const button = el('button', 'plus-podcast-action', label);
  button.type = 'button';
  if (pressed !== undefined) button.setAttribute('aria-pressed', String(pressed));
  button.addEventListener('click', onClick);
  return button;
}

function buildRow(item: PodcastListItem, onPlay: (item: PodcastListItem) => void, actions: PodcastRowActions = {}): HTMLLIElement {
  const row = document.createElement('li');
  row.className = 'plus-podcast-row';
  row.dataset.status = item.status;
  row.dataset.source = item.source;
  const title = item.title || item.site_title || 'Podcast';
  if (item.status === 'ready') {
    const play = el('button', 'plus-podcast-play');
    play.type = 'button';
    play.innerHTML = PLAY_ICON;
    play.setAttribute('aria-label', `Odtwórz: ${title}`);
    play.addEventListener('click', () => onPlay(item));
    row.append(play);
  } else {
    const state = el('span', 'plus-podcast-state');
    state.innerHTML = item.status === 'failed' ? FAILED_ICON : PENDING_ICON;
    row.append(state);
  }
  const body = el('div', 'plus-podcast-body');
  body.append(el('div', 'plus-podcast-title', title));
  const meta = el('div', 'plus-podcast-meta');
  meta.append(el('span', 'plus-podcast-date', formatPolishDate(item.created_at)));
  if (item.status !== 'ready') meta.append(el('span', 'plus-podcast-status', STATUS_TEXT[item.status]));
  if (item.source === 'shared') meta.append(el('span', 'plus-podcast-badge', `udostępnił(a): ${item.from_name || 'znajomy'}`));
  const shareText = item.share_status ? SHARE_STATUS_TEXT[item.share_status] : '';
  if (shareText) meta.append(el('span', `plus-podcast-badge share-${item.share_status}`, shareText));
  if (item.source === 'link' && item.share_path) {
    const link = el('a', 'plus-podcast-share', 'Link do udostępnienia');
    link.href = item.share_path;
    link.target = '_blank';
    link.rel = 'noopener';
    meta.append(link);
  }
  body.append(meta);
  if (item.summary) body.append(el('div', 'plus-podcast-summary', item.summary));
  if (item.status === 'ready') {
    const bar = el('div', 'plus-podcast-actions');
    if (item.source === 'shared') {
      if (actions.remove) bar.append(action('Usuń z listy', () => actions.remove!(item)));
    } else {
      if (actions.share) bar.append(action('Udostępnij', () => actions.share!(item)));
      if (actions.togglePublic && item.share_status !== 'hidden') {
        const isPublic = item.share_status === 'public' || item.share_status === 'review';
        bar.append(action(isPublic ? 'Wycofaj ze wszystkich' : 'Udostępnij wszystkim', () => actions.togglePublic!(item), isPublic));
      }
    }
    if (bar.childElementCount) body.append(bar);
  }
  row.append(body);
  return row;
}

export function renderPodcastList(
  list: HTMLElement,
  items: PodcastListItem[],
  onPlay: (item: PodcastListItem) => void,
  actions: PodcastRowActions = {},
): void {
  list.replaceChildren();
  if (!items.length) {
    list.append(el('li', 'empty', EMPTY_TEXT));
    return;
  }
  for (const item of items) list.append(buildRow(item, onPlay, actions));
}

export const SHARED_EMPTY_TEXT = 'Brak udostępnionych podcastów. Udostępnij swój przyciskiem „Udostępnij wszystkim”.';

/** "Udostępnione" list: public podcasts from other listeners (search results). */
export function renderSharedList(
  list: HTMLElement,
  items: SharedPodcast[],
  onPlay: (item: SharedPodcast) => void,
  onSave?: (item: SharedPodcast) => void,
): void {
  list.replaceChildren();
  if (!items.length) {
    list.append(el('li', 'empty', SHARED_EMPTY_TEXT));
    return;
  }
  for (const item of items) {
    const row = document.createElement('li');
    row.className = 'plus-podcast-row';
    row.dataset.source = 'public';
    const play = el('button', 'plus-podcast-play');
    play.type = 'button';
    play.innerHTML = PLAY_ICON;
    play.setAttribute('aria-label', `Odtwórz: ${item.title}`);
    play.addEventListener('click', () => onPlay(item));
    const body = el('div', 'plus-podcast-body');
    body.append(el('div', 'plus-podcast-title', item.title || 'Podcast'));
    const meta = el('div', 'plus-podcast-meta');
    meta.append(el('span', 'plus-podcast-date', formatPolishDate(item.published_at)));
    meta.append(el('span', 'plus-podcast-badge', `od: ${item.owner_name || 'słuchacz'}`));
    body.append(meta);
    if (item.summary) body.append(el('div', 'plus-podcast-summary', item.summary));
    if (onSave) {
      const bar = el('div', 'plus-podcast-actions');
      bar.append(action('Zapisz na mojej liście', () => onSave(item)));
      body.append(bar);
    }
    row.append(play, body);
    list.append(row);
  }
}
