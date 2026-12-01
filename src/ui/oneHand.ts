/** One-hand mobile layout: thumb dock (play, prev/next, shuffle, volume), swipe gestures, station sheet. Classic only. */
import { GestureTracker, type SwipeDir } from './oneHandGestures';
import { createSheet, type OneHandHooks } from './oneHandSheet';

export type { OneHandHooks } from './oneHandSheet';

const MOBILE_QUERY = '(max-width: 600px) and (orientation: portrait)';
const HAPTIC_MS = 8;

const ICON = {
  prev: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg>',
  next: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M16 5h2v14h-2zM4 5l10.5 7L4 19z"/></svg>',
  shuffle: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/></svg>',
  list: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h10"/></svg>',
  volume: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/></svg>',
} as const;

const vibrate = (): void => { try { navigator.vibrate?.(HAPTIC_MS); } catch { /* unsupported */ } };

/** Static, trusted SVG constants only. */
function button(id: string, label: string, icon: string, extra = ''): HTMLButtonElement {
  const b = document.createElement('button');
  b.type = 'button';
  b.id = id;
  b.className = `os-btn ${extra}`.trim();
  b.setAttribute('aria-label', label);
  b.innerHTML = icon;
  return b;
}

function buildDock(volumeSource: HTMLInputElement): { dock: HTMLElement; buttons: Record<'shuffle' | 'prev' | 'play' | 'next' | 'list' | 'grip', HTMLButtonElement> } {
  const dock = document.createElement('div');
  dock.className = 'os-dock';
  dock.id = 'osDock';
  dock.setAttribute('role', 'group');
  dock.setAttribute('aria-label', 'Sterowanie radiem');
  const grip = document.createElement('button');
  grip.type = 'button';
  grip.className = 'os-handle';
  grip.setAttribute('aria-label', 'Otwórz listę stacji');
  grip.setAttribute('aria-haspopup', 'dialog');
  grip.innerHTML = '<span class="os-grip"></span>';
  const row = document.createElement('div');
  row.className = 'os-row-btns';
  const buttons = {
    shuffle: button('osShuffle', 'Losuj stację', ICON.shuffle, 'os-sm'),
    prev: button('osPrev', 'Poprzednia stacja', ICON.prev),
    play: button('osPlay', 'Graj', '', 'os-play'),
    next: button('osNext', 'Następna stacja', ICON.next),
    list: button('osList', 'Lista stacji', ICON.list, 'os-sm'),
    grip,
  };
  row.append(buttons.shuffle, buttons.prev, buttons.play, buttons.next, buttons.list);
  const vol = document.createElement('label');
  vol.className = 'os-vol';
  vol.innerHTML = ICON.volume;
  const slider = document.createElement('input');
  slider.type = 'range';
  slider.min = '0';
  slider.max = '1';
  slider.step = '0.01';
  slider.value = volumeSource.value;
  slider.setAttribute('aria-label', 'Głośność');
  slider.addEventListener('input', () => {
    volumeSource.value = slider.value;
    volumeSource.dispatchEvent(new Event('input', { bubbles: true }));
  });
  volumeSource.addEventListener('input', () => { slider.value = volumeSource.value; });
  vol.append(slider);
  dock.append(grip, row, vol);
  return { dock, buttons };
}

/** Mirror the real #play button (icon, label, loading state) onto the dock play button. */
function mirrorPlay(source: HTMLElement, target: HTMLElement): void {
  const sync = (): void => {
    target.replaceChildren(...Array.from(source.childNodes).map((n) => n.cloneNode(true)));
    target.setAttribute('aria-label', source.getAttribute('aria-label') ?? 'Graj');
    target.classList.toggle('loading', source.classList.contains('loading'));
  };
  new MutationObserver(sync).observe(source, { childList: true, attributes: true, subtree: true });
  sync();
}

/** Swipes on the dock (all four directions) and on the hero (horizontal only; vertical stays native scroll). */
function bindSwipes(zone: HTMLElement, vertical: boolean, onSwipe: (dir: SwipeDir) => void): void {
  const tracker = new GestureTracker();
  let swiped = false;
  zone.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'mouse' || (e.target as HTMLElement).closest('input, a')) return;
    swiped = false;
    tracker.start(e.clientX, e.clientY, e.timeStamp);
  });
  zone.addEventListener('pointermove', (e) => { tracker.move(e.clientX, e.clientY); });
  zone.addEventListener('pointercancel', () => tracker.cancel());
  zone.addEventListener('pointerup', (e) => {
    const result = tracker.end(e.clientX, e.clientY, e.timeStamp);
    if (result.kind !== 'swipe') return;
    if (!vertical && (result.dir === 'up' || result.dir === 'down')) return;
    swiped = true;
    window.setTimeout(() => { swiped = false; }, 0);
    onSwipe(result.dir);
  });
  // A swipe that starts and ends on the same button must not also click it.
  zone.addEventListener('click', (e) => { if (swiped) { e.preventDefault(); e.stopPropagation(); } }, true);
}

export function initOneHand(hooks: OneHandHooks): void {
  const play = document.getElementById('play');
  const shuffle = document.getElementById('shuffleBtn');
  const volume = document.getElementById('volume') as HTMLInputElement | null;
  const hero = document.querySelector<HTMLElement>('.hero');
  if (!play || !volume || !hero) return; // autocheck spot: page and script must match

  const { dock, buttons } = buildDock(volume);
  document.body.append(dock);
  mirrorPlay(play, buttons.play);
  const sheet = createSheet(hooks, () => [document.querySelector<HTMLElement>('.shell'), dock].filter((n): n is HTMLElement => !!n));

  buttons.play.addEventListener('click', () => { vibrate(); play.click(); });
  buttons.shuffle.addEventListener('click', () => { vibrate(); shuffle?.click(); });
  buttons.prev.addEventListener('click', () => { vibrate(); void hooks.stepStation(-1); });
  buttons.next.addEventListener('click', () => { vibrate(); void hooks.stepStation(1); });
  for (const opener of [buttons.list, buttons.grip]) opener.addEventListener('click', () => { vibrate(); sheet.open(); });

  const onSwipe = (dir: SwipeDir): void => {
    vibrate();
    if (dir === 'left') void hooks.stepStation(1);
    else if (dir === 'right') void hooks.stepStation(-1);
    else if (dir === 'up') sheet.open();
  };
  bindSwipes(dock, true, onSwipe);
  bindSwipes(hero, false, onSwipe);

  const query = window.matchMedia(MOBILE_QUERY);
  const apply = (): void => {
    document.body.classList.toggle('onehand', query.matches);
    if (!query.matches) sheet.close();
  };
  query.addEventListener('change', apply);
  apply();
}
