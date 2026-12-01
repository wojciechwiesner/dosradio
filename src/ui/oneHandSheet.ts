/** Station bottom sheet for the one-hand layout: group chips, large rows, snap points 40% / 92%, drag to close. */
import { getActiveGroups, getActiveStations, stationsForGroup, type MusicGroupId, type Station } from '../radio/stations';
import { SHEET_SNAPS, sheetFractionWhileDragging, sheetSnapOnRelease, AXIS_LOCK_PX } from './oneHandGestures';

export interface OneHandHooks {
  currentStationId(): string;
  currentGroupId(): string | null;
  isPlaying(): boolean;
  chooseStation(station: Station): Promise<void>;
  chooseGroup(groupId: MusicGroupId): Promise<void>;
  togglePlay(): Promise<void>;
  stepStation(step: 1 | -1): Promise<void>;
}

const ALL = 'all';
const CLOSE_DELAY_MS = 180;
const SNAP_HALF = SHEET_SNAPS[1];
const SNAP_FULL = SHEET_SNAPS[2];
const FOCUSABLE = 'button:not([disabled]), [href], input, [tabindex]:not([tabindex="-1"])';

const vibrate = (ms: number): void => { try { navigator.vibrate?.(ms); } catch { /* unsupported */ } };

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

export interface Sheet {
  open(fraction?: number): void;
  close(): void;
  readonly isOpen: boolean;
}

export function createSheet(hooks: OneHandHooks, inertTargets: () => HTMLElement[]): Sheet {
  const scrim = el('div', 'os-scrim');
  const sheet = el('section', 'os-sheet');
  sheet.id = 'osSheet';
  sheet.setAttribute('role', 'dialog');
  sheet.setAttribute('aria-modal', 'true');
  sheet.setAttribute('aria-label', 'Stacje');
  sheet.setAttribute('aria-hidden', 'true');
  const head = el('div', 'os-sheet-head');
  const grip = el('button', 'os-grip-btn');
  grip.type = 'button';
  grip.setAttribute('aria-label', 'Zmień wysokość listy');
  grip.append(el('span', 'os-grip'));
  const chips = el('div', 'os-chips');
  chips.setAttribute('role', 'group');
  chips.setAttribute('aria-label', 'Grupy muzyczne');
  const list = el('div', 'os-list');
  head.append(grip, chips);
  sheet.append(head, list);
  document.body.append(scrim, sheet);

  let fraction = 0;
  let chip = ALL;
  let opener: HTMLElement | null = null;

  function setFraction(f: number): void {
    fraction = f;
    sheet.style.setProperty('--os-f', String(f));
    const open = f > 0;
    sheet.classList.toggle('open', open);
    sheet.setAttribute('aria-hidden', String(!open));
    scrim.classList.toggle('open', open);
    document.body.classList.toggle('os-sheet-open', open);
    for (const node of inertTargets()) node.toggleAttribute('inert', open);
    if (!open) opener?.focus({ preventScroll: true });
  }

  function stationsFor(id: string): Station[] {
    return id === ALL ? getActiveStations().filter((s) => s.enabled !== false) : stationsForGroup(id);
  }

  function renderChips(): void {
    chips.replaceChildren(
      ...[{ id: ALL, name: 'Wszystkie' }, ...getActiveGroups().map((g) => ({ id: g.id as string, name: g.name }))].map((g) => {
        const b = el('button', 'os-chip', g.name);
        b.type = 'button';
        b.setAttribute('aria-pressed', String(g.id === chip));
        b.addEventListener('click', () => { chip = g.id; vibrate(8); render(); });
        return b;
      }),
    );
  }

  function renderRows(): void {
    const current = hooks.currentStationId();
    const rows: HTMLElement[] = [];
    if (chip !== ALL) {
      const group = getActiveGroups().find((g) => g.id === chip);
      const playAll = el('button', 'os-row os-row-group', `Graj całą grupę: ${group?.name ?? ''}`);
      playAll.type = 'button';
      playAll.addEventListener('click', () => { vibrate(8); void hooks.chooseGroup(chip as MusicGroupId); closeSoon(); });
      rows.push(playAll);
    }
    for (const station of stationsFor(chip)) {
      const row = el('button', 'os-row');
      row.type = 'button';
      row.dataset.stationId = station.id;
      row.append(el('span', 'os-row-name', station.name), el('span', 'os-row-tag', station.tagline));
      if (station.id === current) row.setAttribute('aria-current', 'true');
      row.addEventListener('click', () => void pick(station));
      rows.push(row);
    }
    list.replaceChildren(...rows);
  }

  function render(): void {
    renderChips();
    renderRows();
  }

  async function pick(station: Station): Promise<void> {
    vibrate(8);
    closeSoon();
    await hooks.chooseStation(station);
    if (!hooks.isPlaying()) await hooks.togglePlay();
  }

  function closeSoon(): void {
    window.setTimeout(() => setFraction(0), CLOSE_DELAY_MS);
  }

  function open(f: number = SNAP_HALF): void {
    if (!sheet.classList.contains('open')) {
      opener = document.activeElement as HTMLElement | null;
      chip = hooks.currentGroupId() ?? ALL;
      render();
    }
    setFraction(f);
    (list.querySelector<HTMLElement>('[aria-current]') ?? chips.querySelector<HTMLElement>('[aria-pressed=true]'))?.focus({ preventScroll: true });
  }

  sheet.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { e.stopPropagation(); setFraction(0); return; }
    if (e.key !== 'Tab') return;
    const items = Array.from(sheet.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
  scrim.addEventListener('click', () => setFraction(0));
  new MutationObserver(() => { if (fraction > 0) renderRows(); })
    .observe(document.getElementById('nowStation') ?? document.body, { childList: true, characterData: true, subtree: true });
  bindDrag(head, grip, () => fraction, (f, dragging) => { sheet.classList.toggle('dragging', dragging); setFraction(f); });

  return { open, close: () => setFraction(0), get isOpen() { return fraction > 0; } };
}

/** Drag from the sheet header: follow the finger, snap on release. A tap on the grip toggles half / full. */
function bindDrag(
  head: HTMLElement,
  grip: HTMLElement,
  getFraction: () => number,
  apply: (fraction: number, dragging: boolean) => void,
): void {
  let startY = 0;
  let startF = 0;
  let lastY = 0;
  let lastT = 0;
  let velocity = 0;
  let dragging = false;
  let down = false;
  head.addEventListener('pointerdown', (e) => {
    down = true;
    dragging = false;
    startY = lastY = e.clientY;
    startF = getFraction();
    lastT = e.timeStamp;
    velocity = 0;
  });
  head.addEventListener('pointermove', (e) => {
    if (!down) return;
    if (!dragging && Math.abs(e.clientY - startY) < AXIS_LOCK_PX) return;
    if (!dragging) { dragging = true; head.setPointerCapture(e.pointerId); }
    const dt = Math.max(e.timeStamp - lastT, 1);
    velocity = (e.clientY - lastY) / dt;
    lastY = e.clientY;
    lastT = e.timeStamp;
    apply(sheetFractionWhileDragging(startF, e.clientY - startY, window.innerHeight), true);
  });
  const release = (e: PointerEvent): void => {
    if (!down) return;
    down = false;
    if (dragging) {
      apply(sheetSnapOnRelease(sheetFractionWhileDragging(startF, e.clientY - startY, window.innerHeight), velocity), false);
    } else if (e.target instanceof Node && grip.contains(e.target)) {
      apply(startF < SNAP_FULL - 0.01 ? SNAP_FULL : SNAP_HALF, false);
    }
    dragging = false;
  };
  head.addEventListener('pointerup', release);
  head.addEventListener('pointercancel', release);
}
