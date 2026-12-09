/**
 * Thin client for the AmbiRadio API (same origin). The Gemini key lives only on the server.
 */
import type { CategoryNews, NewsCategory } from './newsQueue';
import type { AiredRemote } from './airedStore';
import type { AutoRamowkaSlot, CatalogPayload, MusicGroupId } from './stations';

export interface AccessState {
  allowed: boolean;
  registered: boolean;
  email: string | null;
  trial_started: boolean;
  trial_remaining: number;
  /** Plus features on (subscription or the running 6 h trial). */
  plus: boolean;
  /** Plus comes from the anonymous trial; older servers omit it. */
  trial_plus?: boolean;
  /** Registered but the e-mail is not confirmed yet (account works; the 30-day Plus waits). */
  email_verified?: boolean;
}

export interface NewsPreferences {
  keywords: string[];
  rss_feeds: string[];
  updated_at: number;
}

export interface DigestStory {
  id: string;
  title: string;
  radio_text: string;
  source_url: string;
  confirmed: boolean;
  category: string;
  audio_ready: boolean;
}

export interface NewsDigest {
  personal: boolean;
  fallback: boolean;
  stories: DigestStory[];
}

export interface PodcastPart {
  kind: 'voice' | 'music' | 'bumper';
  url: string;
  section?: string;
}

export interface PodcastManifest {
  id: string;
  topic: string;
  title: string;
  created_at: number;
  hosts: string[];
  parts: PodcastPart[];
}

/** One row of "Moje podcasty": a Plus-panel podcast, a website-link podcast or one someone shared with me. */
export interface PodcastListItem {
  id: string;
  title: string;
  summary: string;
  created_at: number;
  parts: PodcastPart[];
  source: 'plus' | 'link' | 'shared';
  status: 'ready' | 'generating' | 'failed';
  site_title?: string;
  source_url?: string;
  share_path?: string;
  /** Own podcasts: private | public | review | rejected | hidden (absent = never shared). */
  share_status?: 'private' | 'public' | 'review' | 'rejected' | 'hidden';
  share_token?: string;
  /** source = shared: who sent it. */
  from_name?: string;
}

/** A podcast on the public "Udostępnione" list. */
export interface SharedPodcast {
  id: string;
  title: string;
  summary: string;
  owner_name: string;
  token: string;
  plays: number;
  published_at: number;
}

export interface ShareResult {
  token: string;
  share_path: string;
  delivered?: boolean;
  status: string;
  message?: string;
}

export interface HostClips {
  jingles: string[];
  chatter: string[];
}

/** A listener comment as the API returns it (already moderated on the server). */
export interface ListenerComment {
  id: string;
  station_id: string;
  host_name: string;
  nick: string;
  text: string;
  status: 'pending' | 'quiet' | 'aired' | 'skipped';
  on_air: boolean;
  created_at: number;
  aired_at: number | null;
  share_url: string;
  classic_share_url: string;
  clip_url?: string;
  message?: string;
}

/** Next live host moment: a persona link or a listener comment read on air. */
export interface HostBreak {
  id: string;
  kind: 'comment' | 'link';
  text: string;
  url: string;
  comment: ListenerComment | null;
}

export interface RamowkaStateResponse {
  slot?: Partial<AutoRamowkaSlot> & {
    id?: string;
    label?: string;
    hours?: string;
    group?: MusicGroupId;
    groupId?: MusicGroupId;
    station?: string;
    stationId?: string;
    host?: string;
  };
  spot?: {
    id?: string;
    title?: string;
    audio_url?: string;
    cta_label?: string;
    cta_url?: string;
  };
}

export interface KidsStoryBody {
  hero?: string;
  place?: string;
  theme?: string;
  child_name?: string;
  minutes: 3 | 5 | 8;
  lullaby: boolean;
}

export interface KidsStoryQuota {
  limit: number;
  used: number;
  remaining: number;
  plus: boolean;
  reset_at: number;
}

export interface KidsStoryManifest {
  id: string;
  title: string;
  summary: string;
  station: string;
  minutes: number;
  lullaby: boolean;
  parts: Array<{ kind: string; section: string; speaker: string; text: string; file: string; url: string }>;
  quota?: KidsStoryQuota;
}

/** Canonical heartbeat body; the server still accepts the old `station`/`view`/`group` names from stale tabs. */
export interface PresencePayload {
  client_id: string;
  station_id: string;
  group_id: string | null;
  view_mode: 'classic' | 'orbita';
  ramowka: boolean;
}

export class TrialEndedError extends Error {
  constructor(message = 'Darmowy czas słuchania minął. Załóż konto, żeby słuchać dalej.') { super(message); }
}

const isPlusPath = (path: string): boolean => path.includes('/radio-api/plus/');

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: 'same-origin', ...init });
  if (response.status === 402 && !isPlusPath(path)) throw new TrialEndedError();
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') detail = body.detail;
      else if (Array.isArray(body.detail)) detail = 'Sprawdź e-mail i hasło (min. 8 znaków).';
    } catch { /* non-JSON error body */ }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

const postJson = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });

const putJson = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });

async function fetchAudio(path: string): Promise<ArrayBuffer> {
  const response = await fetch(path, { credentials: 'same-origin' });
  if (response.status === 402 && !isPlusPath(path)) throw new TrialEndedError();
  if (!response.ok) {
    let detail = `Audio HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') detail = body.detail;
    } catch { /* non-JSON error body */ }
    throw new Error(detail);
  }
  return response.arrayBuffer();
}

/** Server-side "already aired today" set; registered users only, so any failure (401, 404, offline) means null. */
export const airedRemote: AiredRemote = {
  fetchIds: async (day) => {
    const response = await fetch(`/radio-api/aired?day=${encodeURIComponent(day)}`, { credentials: 'same-origin' });
    if (!response.ok) return null;
    return ((await response.json()) as { ids?: string[] }).ids ?? null;
  },
  pushIds: async (day, ids) => {
    const response = await fetch('/radio-api/aired', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ day, ids }),
    });
    if (!response.ok) return null;
    return ((await response.json()) as { ids?: string[] }).ids ?? null;
  },
};

export const radioApi = {
  me: () => request<AccessState>('/radio-api/me'),
  startTrial: () => postJson<AccessState>('/radio-api/trial/start'),
  register: (email: string, password: string) => postJson<{ email: string; pending_verification: boolean; verification_sent?: boolean }>('/radio-api/register', { email, password }),
  login: (email: string, password: string) => postJson<{ email: string; email_verified?: boolean }>('/radio-api/login', { email, password }),
  verify: (token: string) => postJson<{ email: string; verified: boolean }>('/radio-api/verify', { token }),
  resendVerification: (email: string, password: string) => postJson<{ ok: boolean; sent?: boolean }>('/radio-api/resend-verification', { email, password }),
  /** New confirmation link for the logged-in account (no password). */
  resendMyVerification: () => postJson<{ ok: boolean; sent?: boolean; already_verified?: boolean }>('/radio-api/verify/resend'),
  logout: () => postJson<{ ok: boolean }>('/radio-api/logout'),
  news: (categories: NewsCategory[]) =>
    request<{ categories: CategoryNews[] }>(`/radio-api/news?cats=${categories.join(',')}`),
  mood: (description: string) =>
    postJson<{ id: string; name: string; tagline: string; prompt: string; bpm: number; density: number; brightness: number }>('/radio-api/mood', { mood: description }),
  // --- AmbiRadio Plus ---
  newsPreferences: () => request<NewsPreferences>('/radio-api/plus/news-preferences'),
  saveNewsPreferences: (keywords: string[], rssFeeds: string[]) =>
    putJson<NewsPreferences>('/radio-api/plus/news-preferences', { keywords, rss_feeds: rssFeeds }),
  newsDigest: () => request<NewsDigest>('/radio-api/plus/news-digest'),
  podcast: (topic?: string, sourceUrl?: string) => postJson<PodcastManifest>('/radio-api/plus/podcast', {
    ...(topic ? { topic } : {}),
    ...(sourceUrl ? { source_url: sourceUrl } : {}),
  }),
  // --- "Bajka na dobranoc" (kids stations) ---
  kidsStory: (body: KidsStoryBody) => postJson<KidsStoryManifest>('/radio-api/kids/story', body),
  kidsQuota: () => request<KidsStoryQuota>('/radio-api/kids/quota'),
  myPodcasts: async () => (await request<{ podcasts: PodcastListItem[] }>('/radio-api/plus/podcasts')).podcasts,
  // --- podcast sharing ---
  sharePodcast: (episodeId: string, email = '') =>
    postJson<ShareResult>(`/radio-api/plus/podcast/${encodeURIComponent(episodeId)}/share`, email ? { email } : {}),
  publishPodcast: (episodeId: string) =>
    postJson<ShareResult>(`/radio-api/plus/podcast/${encodeURIComponent(episodeId)}/publish`, {}),
  unpublishPodcast: (episodeId: string) =>
    request<{ ok: boolean }>(`/radio-api/plus/podcast/${encodeURIComponent(episodeId)}/publish`, { method: 'DELETE' }),
  removeSharedPodcast: (episodeId: string) =>
    request<{ ok: boolean }>(`/radio-api/plus/podcasts/shared/${encodeURIComponent(episodeId)}`, { method: 'DELETE' }),
  sharedPodcasts: async (query = '') =>
    (await request<{ podcasts: SharedPodcast[] }>(`/radio-api/podcasts/shared?${new URLSearchParams({ q: query })}`)).podcasts,
  sharedPodcast: async (token: string) =>
    (await request<{ podcast: SharedPodcast }>(`/radio-api/podcasts/shared/${encodeURIComponent(token)}`)).podcast,
  claimSharedPodcast: (token: string) =>
    postJson<{ podcast: SharedPodcast; own: boolean }>(`/radio-api/podcasts/shared/${encodeURIComponent(token)}/claim`),
  podcastManifest: (episodeId: string) =>
    request<PodcastManifest>(`/radio-api/plus/podcast/${encodeURIComponent(episodeId)}`),
  /** Host jingles and chatter for a station; null when the endpoint is missing or fails. */
  hostClips: async (stationId: string): Promise<HostClips | null> => {
    try {
      const response = await fetch(`/radio-api/host-clips/${encodeURIComponent(stationId)}`, { credentials: 'same-origin' });
      if (!response.ok) return null;
      const body = (await response.json()) as Partial<HostClips>;
      return { jingles: body.jingles ?? [], chatter: body.chatter ?? [] };
    } catch {
      return null;
    }
  },
  /** Live host link or comment readout for the next break; null means "use the static clips". */
  hostBreak: async (stationId: string): Promise<HostBreak | null> => {
    try {
      const response = await fetch(`/radio-api/host-break/${encodeURIComponent(stationId)}`, { credentials: 'same-origin' });
      if (!response.ok) return null;
      const body = (await response.json()) as { break?: HostBreak | null };
      return body.break && typeof body.break.url === 'string' ? body.break : null;
    } catch {
      return null;
    }
  },
  catalog: async (): Promise<CatalogPayload | null> => {
    try {
      const response = await fetch('/radio-api/catalog', { credentials: 'same-origin' });
      if (!response.ok) return null;
      return (await response.json()) as CatalogPayload;
    } catch {
      return null;
    }
  },
  ramowkaState: async (): Promise<RamowkaStateResponse | null> => {
    try {
      const response = await fetch('/radio-api/ramowka/state', { credentials: 'same-origin' });
      if (!response.ok) return null;
      return (await response.json()) as RamowkaStateResponse;
    } catch {
      return null;
    }
  },
  ramowkaSpotAudio: async (spotId: string): Promise<ArrayBuffer | null> => {
    try {
      const response = await fetch(`/radio-api/ramowka/spot/${encodeURIComponent(spotId)}.wav`, { credentials: 'same-origin' });
      if (!response.ok) return null;
      return await response.arrayBuffer();
    } catch {
      return null;
    }
  },
  presence: async (payload: PresencePayload): Promise<void> => {
    try {
      await fetch('/radio-api/presence', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload),
      });
    } catch {
      // Telemetry is best-effort
    }
  },
  audio: fetchAudio,
};
