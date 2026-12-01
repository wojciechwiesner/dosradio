/**
 * "Bajka na dobranoc" card (Classic), shown when the kids group is selected or a kids station plays.
 * Preset chips for hero / place / theme, "Losuj bajkę", optional child name, length 3/5/8 min and
 * "Po bajce usypianka" (sleep timer). The story plays over the Usypianki music bed through the same
 * voice-bed path as Plus podcasts. No emoji, SVG icons only, no external links.
 */
import './kidsStory.css';
import { radioApi } from '../radio/radioApi';
import {
  DEFAULT_FORM,
  FIELD_MAX,
  HERO_PRESETS,
  INITIAL_STATE,
  PLACE_PRESETS,
  SLEEP_OPTIONS,
  STORY_LENGTHS,
  THEME_PRESETS,
  isBusy,
  phaseLabel,
  randomStory,
  sleepFadeVolume,
  storyReducer,
  storyRequestBody,
  type StoryEvent,
  type StoryForm,
  type StoryLength,
  type StoryState,
} from '../radio/kidsStory';
import { SequencePlayer } from './plus';

export interface KidsStoryOptions {
  onStatus: (text: string, isError?: boolean) => void;
  /** Switch to the Usypianki station and make sure the radio plays (the music bed under the story). */
  playLullabyBed: () => Promise<void>;
  /** Duck the radio under the narration (same path as Plus podcasts). */
  setVoiceBed: (active: boolean, keepLock?: boolean) => Promise<void>;
  getVolume: () => number;
  setVolume: (value: number) => void;
  stopRadio: () => void;
}

const ICON = {
  moon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
  dice: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="8.5" cy="8.5" r="1" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1" fill="currentColor"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg>',
  book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16a2 2 0 0 0-2-2H2z"/><path d="M22 5a2 2 0 0 0-2-2h-6a2 2 0 0 0-2 2v16a2 2 0 0 1 2-2h8z"/></svg>',
  stop: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>',
  retry: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>',
  star: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="m12 3 2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z"/></svg>',
};

const HEADINGS = { hero: 'Bohater', place: 'Miejsce', theme: 'Temat' } as const;
type ChipField = keyof typeof HEADINGS;
const PRESETS: Record<ChipField, readonly string[]> = { hero: HERO_PRESETS, place: PLACE_PRESETS, theme: THEME_PRESETS };

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export interface KidsStoryCard {
  /** Show or hide the card (called after every station/group render). */
  setVisible: (visible: boolean) => void;
}

export function initKidsStory(root: HTMLElement, options: KidsStoryOptions): KidsStoryCard {
  const player = new SequencePlayer();
  let form: StoryForm = { ...DEFAULT_FORM };
  let state: StoryState = { ...INITIAL_STATE };
  let sleepTimer: ReturnType<typeof setInterval> | null = null;
  let fadeStartVolume = 1;
  let quotaLoaded = false;

  root.classList.add('kids-story');
  const head = el('div', 'kids-story-head');
  const icon = el('span', 'kids-story-icon');
  icon.innerHTML = ICON.moon; // static SVG constant
  const titleWrap = el('div');
  const title = el('h2', 'kids-story-title', 'Bajka na dobranoc');
  title.id = 'kidsStoryHead';
  const lead = el('p', 'kids-story-lead', 'Zosia przeczyta bajkę przy cichej usypiance. Bez reklam i bez wiadomości.');
  titleWrap.append(title, lead);
  const quotaLine = el('span', 'kids-story-quota');
  head.append(icon, titleWrap, quotaLine);

  const chipGroups = (Object.keys(HEADINGS) as ChipField[]).map((field) => {
    const group = el('div', 'kids-chip-group');
    group.setAttribute('role', 'radiogroup');
    group.setAttribute('aria-label', HEADINGS[field]);
    const label = el('span', 'kids-chip-label', HEADINGS[field]);
    const row = el('div', 'kids-chip-row');
    for (const value of PRESETS[field]) {
      const chip = el('button', 'kids-chip', value);
      chip.type = 'button';
      chip.dataset.field = field;
      chip.dataset.value = value;
      chip.setAttribute('role', 'radio');
      chip.addEventListener('click', () => {
        form = { ...form, [field]: form[field] === value ? '' : value };
        render();
      });
      row.append(chip);
    }
    group.append(label, row);
    return group;
  });

  const nameField = el('label', 'kids-field');
  nameField.append(el('span', 'kids-chip-label', 'Imię dziecka (opcjonalnie)'));
  const nameInput = el('input', 'kids-input');
  nameInput.type = 'text';
  nameInput.id = 'kidsChildName';
  nameInput.maxLength = FIELD_MAX;
  nameInput.autocomplete = 'off';
  nameInput.placeholder = 'np. Zuzia';
  nameInput.addEventListener('input', () => { form = { ...form, childName: nameInput.value }; });
  nameField.append(nameInput);

  const lengthGroup = el('div', 'kids-chip-group');
  lengthGroup.setAttribute('role', 'radiogroup');
  lengthGroup.setAttribute('aria-label', 'Długość bajki');
  const lengthRow = el('div', 'kids-chip-row');
  for (const minutes of STORY_LENGTHS) {
    const chip = el('button', 'kids-chip kids-length', `${minutes} min`);
    chip.type = 'button';
    chip.dataset.minutes = String(minutes);
    chip.setAttribute('role', 'radio');
    chip.addEventListener('click', () => { form = { ...form, minutes: minutes as StoryLength }; render(); });
    lengthRow.append(chip);
  }
  lengthGroup.append(el('span', 'kids-chip-label', 'Długość'), lengthRow);

  const lullabyRow = el('div', 'kids-lullaby');
  const lullabyToggle = el('button', 'kids-toggle');
  lullabyToggle.type = 'button';
  lullabyToggle.id = 'kidsLullaby';
  lullabyToggle.setAttribute('role', 'switch');
  lullabyToggle.append(el('span', 'kids-toggle-knob'), el('span', 'kids-toggle-text', 'Po bajce usypianka'));
  lullabyToggle.addEventListener('click', () => { form = { ...form, lullaby: !form.lullaby }; render(); });
  const sleepSelect = el('select', 'kids-select');
  sleepSelect.id = 'kidsSleep';
  sleepSelect.setAttribute('aria-label', 'Wycisz radio po');
  for (const minutes of SLEEP_OPTIONS) {
    const option = el('option', undefined, `wycisz po ${minutes} min`);
    option.value = String(minutes);
    sleepSelect.append(option);
  }
  sleepSelect.addEventListener('change', () => { form = { ...form, sleepMinutes: Number(sleepSelect.value) }; });
  lullabyRow.append(lullabyToggle, sleepSelect);

  const actions = el('div', 'kids-actions');
  const shuffleBtn = el('button', 'btn kids-shuffle');
  shuffleBtn.type = 'button';
  shuffleBtn.id = 'kidsShuffle';
  shuffleBtn.addEventListener('click', () => { form = randomStory(form); render(); });
  const goBtn = el('button', 'btn primary kids-go');
  goBtn.type = 'button';
  goBtn.id = 'kidsGo';
  goBtn.addEventListener('click', () => void (isBusy(state) ? stop() : tell()));
  const retryBtn = el('button', 'btn kids-retry');
  retryBtn.type = 'button';
  retryBtn.id = 'kidsRetry';
  retryBtn.innerHTML = `${ICON.retry}<span>Spróbuj ponownie</span>`; // static SVG constant
  retryBtn.addEventListener('click', () => void tell());
  actions.append(shuffleBtn, goBtn, retryBtn);

  const statusLine = el('p', 'kids-status');
  statusLine.setAttribute('role', 'status');
  statusLine.setAttribute('aria-live', 'polite');

  root.replaceChildren(head, ...chipGroups, nameField, lengthGroup, lullabyRow, actions, statusLine);

  const currentPhase = () => state.phase; // read through a call: dispatch() changes it behind TS's narrowing

  function dispatch(event: StoryEvent): void {
    state = storyReducer(state, event);
    render();
  }

  function render(): void {
    for (const chip of root.querySelectorAll<HTMLButtonElement>('.kids-chip[data-field]')) {
      const on = form[chip.dataset.field as ChipField] === chip.dataset.value;
      chip.classList.toggle('active', on);
      chip.setAttribute('aria-checked', String(on));
    }
    for (const chip of root.querySelectorAll<HTMLButtonElement>('.kids-length')) {
      const on = Number(chip.dataset.minutes) === form.minutes;
      chip.classList.toggle('active', on);
      chip.setAttribute('aria-checked', String(on));
    }
    if (nameInput.value !== form.childName) nameInput.value = form.childName;
    lullabyToggle.setAttribute('aria-checked', String(form.lullaby));
    lullabyToggle.classList.toggle('on', form.lullaby);
    sleepSelect.hidden = !form.lullaby;
    sleepSelect.value = String(form.sleepMinutes);
    const busy = isBusy(state);
    goBtn.innerHTML = busy ? `${ICON.stop}<span>Zatrzymaj</span>` : `${ICON.book}<span>Opowiedz bajkę</span>`; // static SVG
    goBtn.disabled = false;
    shuffleBtn.innerHTML = `${ICON.dice}<span>Losuj bajkę</span>`; // static SVG constant
    shuffleBtn.disabled = busy;
    retryBtn.hidden = state.phase !== 'error';
    root.dataset.phase = state.phase;
    statusLine.textContent = phaseLabel(state);
    statusLine.classList.toggle('error', state.phase === 'error');
  }

  async function refreshQuota(): Promise<void> {
    try {
      const quota = await radioApi.kidsQuota();
      quotaLine.innerHTML = `${ICON.star}`; // static SVG constant
      quotaLine.append(document.createTextNode(`Dziś: ${quota.remaining} z ${quota.limit}`));
      quotaLine.title = quota.plus ? 'Plus: 5 nowych bajek dziennie' : 'Za darmo: 1 nowa bajka dziennie, powtórki bez limitu';
    } catch {
      quotaLine.textContent = '';
    }
  }

  function clearSleep(restoreVolume: boolean): void {
    if (sleepTimer) clearInterval(sleepTimer);
    sleepTimer = null;
    if (restoreVolume) options.setVolume(fadeStartVolume);
  }

  function startSleepTimer(): void {
    clearSleep(false);
    fadeStartVolume = options.getVolume();
    sleepTimer = setInterval(() => {
      if (state.phase !== 'lullaby' || state.sleepAt === null) return clearSleep(true);
      const volume = sleepFadeVolume(Date.now(), state.sleepAt, fadeStartVolume);
      if (volume === null) {
        clearSleep(false);
        options.stopRadio();
        options.setVolume(fadeStartVolume); // next Play starts at the listener's own volume
        dispatch({ type: 'stop' });
        options.onStatus('Dobranoc. Radio wyciszone.');
        return;
      }
      options.setVolume(volume);
      statusLine.textContent = phaseLabel(state);
    }, 1000);
  }

  async function stop(): Promise<void> {
    player.stop();
    const wasLullaby = state.phase === 'lullaby';
    clearSleep(wasLullaby);
    dispatch({ type: 'stop' });
    await options.setVoiceBed(false, false);
    options.onStatus('Bajka zatrzymana. Gra usypianka.');
  }

  async function tell(): Promise<void> {
    if (state.phase === 'writing') return;
    dispatch({ type: 'start' });
    let bedEngaged = false;
    try {
      const manifest = await radioApi.kidsStory(storyRequestBody(form));
      if (currentPhase() !== 'writing') return; // stopped while writing
      void refreshQuota();
      dispatch({ type: 'generated', title: manifest.title });
      await options.playLullabyBed();
      await options.setVoiceBed(true, true);
      bedEngaged = true;
      await new Promise((resolve) => setTimeout(resolve, 320));
      await player.play(manifest.title, manifest.parts, () => { /* card status shows the phase */ });
      if (currentPhase() !== 'reading') return; // stopped while reading
      await options.setVoiceBed(false, false);
      bedEngaged = false;
      dispatch({ type: 'finished', lullaby: form.lullaby, now: Date.now(), sleepMinutes: form.sleepMinutes });
      if (currentPhase() === 'lullaby') startSleepTimer();
      options.onStatus(form.lullaby ? 'Koniec bajki. Gra usypianka.' : 'Koniec bajki. Dobranoc.');
    } catch (error) {
      if (bedEngaged) await options.setVoiceBed(false, false);
      dispatch({ type: 'failed', error: (error as Error).message });
    }
  }

  render();
  return {
    setVisible: (visible) => {
      root.hidden = !visible;
      if (visible && !quotaLoaded) {
        quotaLoaded = true;
        void refreshQuota();
      }
    },
  };
}
