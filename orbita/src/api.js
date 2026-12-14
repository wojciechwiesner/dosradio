/* Backend access. LiveApi talks to the AmbiRadio backend (same origin). DemoApi mirrors the shapes with local content. */
import { getLang } from './i18n.js';
import { demoNews, gmailSample, demoPodcast, toParts } from './content.js';
import { byId } from './data.js';

export class TrialEnded extends Error { constructor() { super('trial-ended'); } }
const isPlus = u => u.includes('/radio-api/plus/');
async function req(url, init) {
  const r = await fetch(url, { credentials: 'same-origin', ...init });
  if (r.status === 402 && !isPlus(url)) throw new TrialEnded();
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try { const j = await r.json(); if (typeof j.detail === 'string') msg = j.detail; } catch { /* not json */ }
    const e = new Error(msg); e.status = r.status; throw e;
  }
  return r.json();
}
const post = (u, b) => req(u, { method: 'POST', headers: { 'content-type': 'application/json' }, body: b === undefined ? undefined : JSON.stringify(b) });
const put = (u, b) => req(u, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) });
const q = o => new URLSearchParams(o).toString();

export class LiveApi {
  live = true;
  me() { return req('/radio-api/me'); }
  startTrial() { return post('/radio-api/trial/start'); }
  register(email, password) { return post('/radio-api/register', { email, password }); }
  login(email, password) { return post('/radio-api/login', { email, password }); }
  logout() { return post('/radio-api/logout'); }
  news(cats) { return req(`/radio-api/news?${q({ cats: cats.join(','), lang: getLang() })}`); }
  mood(text) { return post('/radio-api/mood', { mood: text, lang: getLang() }); }
  newsPreferences() { return req('/radio-api/plus/news-preferences'); }
  saveNewsPreferences(keywords, rss_feeds) { return put('/radio-api/plus/news-preferences', { keywords, rss_feeds }); }
  newsDigest() { return req('/radio-api/plus/news-digest'); }
  podcast(topic) { return post('/radio-api/plus/podcast', { ...(topic ? { topic } : {}), lang: getLang() }); }
  pills() { return req('/radio-api/plus/pills'); }
  myPodcasts() { return req('/radio-api/plus/podcasts').then(j => j.podcasts || []); }
  podcastManifest(id) { return req(`/radio-api/plus/podcast/${encodeURIComponent(id)}`); }
  sharePodcast(id, email = '') { return post(`/radio-api/plus/podcast/${encodeURIComponent(id)}/share`, email ? { email } : {}); }
  publishPodcast(id) { return post(`/radio-api/plus/podcast/${encodeURIComponent(id)}/publish`, {}); }
  unpublishPodcast(id) { return req(`/radio-api/plus/podcast/${encodeURIComponent(id)}/publish`, { method: 'DELETE' }); }
  removeSharedPodcast(id) { return req(`/radio-api/plus/podcasts/shared/${encodeURIComponent(id)}`, { method: 'DELETE' }); }
  sharedPodcasts(query = '') { return req(`/radio-api/podcasts/shared?${q({ q: query })}`).then(j => j.podcasts || []); }
  sharedPodcast(token) { return req(`/radio-api/podcasts/shared/${encodeURIComponent(token)}`).then(j => j.podcast); }
  claimSharedPodcast(token) { return post(`/radio-api/podcasts/shared/${encodeURIComponent(token)}/claim`); }
  pill(url) { return post('/radio-api/plus/pill', { url }); }
  pillsBatch(text) { return post('/radio-api/plus/pills/batch', { text }); }
  pillStatus(id) { return req(`/radio-api/plus/pill/${encodeURIComponent(id)}`); }
  async hostClips(stationId) { try { const j = await req(`/radio-api/host-clips/${encodeURIComponent(stationId)}`); return { jingles: j.jingles ?? [], chatter: j.chatter ?? [] }; } catch { return null; } }
  billing() { return req('/radio-api/billing/status').catch(() => null); }
  /* listener comments on air + live host breaks (persona links, comment readouts) */
  async hostBreak(stationId) { try { const j = await req(`/radio-api/host-break/${encodeURIComponent(stationId)}`); return j && j.break && typeof j.break.url === 'string' ? j.break : null; } catch { return null; } }
  postComment(body) { return post('/radio-api/comments', body); }
  comments(stationId) { return req(`/radio-api/comments?${q({ station_id: stationId, limit: 3 })}`).then(j => j.comments || []).catch(() => []); }
  comment(id) { return req(`/radio-api/comments/${encodeURIComponent(id)}`).catch(() => null); }
  checkout(plan) { return post('/radio-api/billing/checkout', { plan }); }
  /* proposed endpoints (see BACKEND.md); the UI falls back gracefully when they are missing */
  showcase() { return req(`/radio-api/showcase?${q({ lang: getLang() })}`).catch(() => null); }
  orbitaIntroUrl(stationId, index) { return `/radio-api/orbita/intro/${encodeURIComponent(stationId)}/${index}.wav?${q({ lang: getLang() })}`; }
  orbitaNudgeUrl(slug, stationId) { return `/radio-api/orbita/nudge/${encodeURIComponent(slug)}.wav?${q({ station: stationId, lang: getLang() })}`; }
  createDedication(body) { return post('/radio-api/dedications', { ...body, lang: getLang() }); }
  getDedication(id) { return req(`/radio-api/dedications/${encodeURIComponent(id)}`).catch(() => null); }
  connectors() { return req('/radio-api/plus/connectors').catch(() => null); }
  catalog() { return req('/radio-api/catalog').catch(() => null); }
  ramowkaState() { return req('/radio-api/ramowka/state').catch(() => null); }
  ramowkaSpotAudio(spotId) { return this.audio(`/radio-api/ramowka/spot/${encodeURIComponent(spotId)}.wav`).catch(() => null); }
  presence(payload) { return post('/radio-api/presence', payload).catch(() => null); }
  aired = {
    fetchIds: async day => { const r = await fetch(`/radio-api/aired?day=${encodeURIComponent(day)}`, { credentials: 'same-origin' }); return r.ok ? (await r.json()).ids ?? null : null; },
    pushIds: async (day, ids) => { const r = await fetch('/radio-api/aired', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ day, ids }) }); return r.ok ? (await r.json()).ids ?? null : null; },
  };
  async audio(path) {
    const sep = path.includes('?') ? '&' : '?';
    const url = /\/(intro|teaser|weather)\.wav/.test(path) ? `${path}${sep}lang=${getLang()}` : path;
    const r = await fetch(url, { credentials: 'same-origin' });
    if (r.status === 402 && !isPlus(path)) throw new TrialEnded();
    if (!r.ok) throw new Error(`Audio HTTP ${r.status}`);
    return r.arrayBuffer();
  }
}

/* Demo: no server. Everything is generated locally and labelled as a sample. */
export class DemoApi {
  live = false;
  constructor() { this.trialRemaining = 3600; this.started = false; this.registered = false; this.prefs = { keywords: [], rss_feeds: [] }; this.gmail = false; this.podcastsMade = 0; }
  async myPodcasts() { return []; }
  async sharedPodcasts() { return []; }
  async me() { return { allowed: this.trialRemaining > 0 || this.registered, registered: this.registered, trial_started: this.started, trial_remaining: this.trialRemaining, plus: false, demo: true }; }
  async startTrial() { this.started = true; return this.me(); }
  async register() { const e = new Error('demo'); e.demo = true; throw e; }
  async login() { const e = new Error('demo'); e.demo = true; throw e; }
  async logout() { return {}; }
  async news(cats) {
    const n = demoNews(cats.filter(c => c !== 'mine'));
    if (cats.includes('mine') && this.gmail) n.categories.unshift({ category: 'mine', stories: gmailSample() });
    return n;
  }
  async mood() { return null; } // handled by the local matcher in ui
  async newsPreferences() { return this.prefs; }
  async saveNewsPreferences(keywords, rss_feeds) { this.prefs = { keywords, rss_feeds }; return this.prefs; }
  async newsDigest() { return this.gmail ? { personal: true, fallback: false, stories: gmailSample() } : { personal: false, fallback: false, stories: [] }; }
  async podcast(topic, hosts) {
    await new Promise(r => setTimeout(r, 1400));
    this.podcastsMade++;
    return { id: `demo-pod-${Date.now()}`, title: topic, parts: toParts(demoPodcast(topic, hosts[0], hosts[1])), demo: true };
  }
  async pills() { return { pills: [] }; }
  async pill() { const e = new Error('demo'); e.demo = true; throw e; }
  async pillsBatch() { const e = new Error('demo'); e.demo = true; throw e; }
  async pillStatus() { return { status: 'error' }; }
  async hostClips() { return null; }
  async hostBreak() { return null; }
  async postComment(body) { return { id: 'kdemo' + Math.random().toString(36).slice(2, 8), ...body, nick: body.nick || 'Ktoś ze słuchaczy', host_name: 'Kuba', status: 'pending', on_air: false, share_url: '', classic_share_url: '', demo: true }; }
  async comments() { return []; }
  async comment() { return null; }
  async billing() { return { registered: false, plus: false, checkout_available: false, plans: [{ id: 'plus', currency: 'usd', amount_cents: 299, yearly_cents: 2990 }, { id: 'plus_ai', currency: 'usd', amount_cents: 699, yearly_cents: 6990 }], demo: true }; }
  async checkout() { const e = new Error('demo'); e.demo = true; throw e; }
  async showcase() { return null; }
  orbitaIntroUrl() { return null; }
  orbitaNudgeUrl() { return null; }
  async createDedication(body) {
    const id = 'demo' + Math.random().toString(36).slice(2, 8);
    return { id, ...body, host_name: 'Kuba', script: `Cześć ${body.to_name}! Pozdrowienia od ${body.from_name}${body.message ? ': ' + body.message : ''}.`, audio_url: null, share_url: `?d=${id}` };
  }
  async getDedication() { return null; }
  async connectors() { return { gmail: { available: false, demo: true } }; }
  async catalog() { return null; }
  async ramowkaState() { return null; }
  async ramowkaSpotAudio() { return null; }
  async presence() { return null; }
  aired = null;
  async audio() { throw new Error('demo has no audio files'); }
}

export async function detectApi() {
  try {
    const r = await fetch('/radio-api/me', { credentials: 'same-origin' });
    if (r.status !== 404 && (r.headers.get('content-type') || '').includes('json')) return new LiveApi();
  } catch { /* offline or blocked */ }
  return new DemoApi();
}
export const stationFromMood = j => {
  if (!j) return null;
  const id = j.station?.id || j.station || j.id;
  if (typeof id === 'string' && byId[id]) return byId[id];
  if (j.name) return { id: j.id || 'mood', name: j.name, tagline: j.tagline || '', host: j.host || 'Kuba', bpm: j.bpm || 118, density: j.density ?? 0.5, brightness: j.brightness ?? 0.5, cat: 'chill', custom: true, freq: '—' };
  return null;
};
