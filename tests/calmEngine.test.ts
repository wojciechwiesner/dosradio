/**
 * Calm stations (Sen, Masaż i Spa): rare host filler, no news, no ad spots, long crossfade. Same fake audio graph as kidsEngine.test.ts.
 *
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { stationById } from '../src/radio/stations';
import { CALM_MIN_BREAK_MINUTES } from '../src/radio/calmStations';
import type { HostClips } from '../src/radio/radioApi';

const fetched: string[] = [];
const breaks: Array<Date | null> = [];

class FakeAudioParam {
  value = 1;
  cancelScheduledValues = vi.fn();
  setValueAtTime = vi.fn();
  linearRampToValueAtTime = vi.fn();
  setTargetAtTime = vi.fn((value: number) => { this.value = value; });
}

function fakeNode() {
  return { connect: vi.fn(), disconnect: vi.fn(), gain: new FakeAudioParam() };
}

const elements: FakeAudio[] = [];
const mediaSources: { connected: boolean }[] = [];
const sources: { started: boolean }[] = [];
let clips: HostClips = { jingles: [], chatter: [] };

class FakeAudio {
  src: string;
  paused = true;
  preload = '';
  crossOrigin: string | null = null;
  constructor(src?: string) {
    this.src = src ?? '';
    elements.push(this);
  }
  setAttribute = vi.fn();
  removeAttribute = vi.fn();
  load = vi.fn();
  pause = vi.fn(() => { this.paused = true; });
  play() { this.paused = false; return Promise.resolve(); }
  addEventListener = vi.fn();
}

function installDom() {
  vi.stubGlobal('Audio', FakeAudio);
  vi.stubGlobal('navigator', { userAgent: 'vitest', maxTouchPoints: 0, mediaSession: { playbackState: 'none' } });
  vi.stubGlobal('AudioContext', class {
    currentTime = 0;
    sampleRate = 48000;
    destination = {};
    state = 'running';
    resume = vi.fn(async () => {});
    createGain() { return fakeNode(); }
    createDynamicsCompressor() { return { ...fakeNode(), threshold: { value: 0 }, ratio: { value: 1 } }; }
    createAnalyser() {
      return { ...fakeNode(), fftSize: 0, smoothingTimeConstant: 0, getFloatFrequencyData: vi.fn(), getFloatTimeDomainData: vi.fn() };
    }
    createChannelSplitter() { return fakeNode(); }
    createBiquadFilter() { return { ...fakeNode(), type: '', frequency: { value: 0 }, Q: { value: 0 }, gain: new FakeAudioParam() }; }
    createBufferSource() {
      const source = { started: false, connect: vi.fn(), buffer: null as unknown, onended: null as (() => void) | null, start() { this.started = true; sources.push(this); queueMicrotask(() => this.onended?.()); } };
      return source;
    }
    createMediaElementSource() {
      const node = { connected: true, connect: vi.fn(), disconnect: vi.fn(() => { node.connected = false; }) };
      mediaSources.push(node);
      return node;
    }
    decodeAudioData = vi.fn(async () => ({ duration: 1 }));
  });
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {}, removeItem: () => {} });
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    fetched.push(String(url));
    if (String(url).includes('/host-clips/')) return { ok: true, json: async () => clips, arrayBuffer: async () => new ArrayBuffer(8) };
    return { ok: true, json: async () => ({ categories: [] }), arrayBuffer: async () => new ArrayBuffer(8) };
  }));
}

beforeEach(() => {
  fetched.length = 0;
  breaks.length = 0;
  elements.length = 0;
  mediaSources.length = 0;
  sources.length = 0;
  clips = { jingles: [], chatter: [] };
  installDom();
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function engine(startId = 'dos-groove') {
  const { PublicRadioEngine } = await import('../src/radio/publicRadioEngine');
  const created = new PublicRadioEngine(stationById(startId), [], {
    onState: () => {}, onStatus: () => {}, onError: () => {}, onQueue: () => {},
    onOnAir: () => {}, onNextBreak: (at) => breaks.push(at), onTrialEnded: () => {}, onLevel: () => {},
  });
  await created.start();
  return created;
}

const newsFetches = () => fetched.filter((url) => /intro\.wav|teaser\.wav|weather\.wav|\/story\/|ramowka\/spot/.test(url));

const MS_PER_MINUTE = 60_000;

describe('calm stations (rare filler, no news, no ads)', () => {
  it('flags calm stations and schedules the first filler at least an hour out', async () => {
    const radio = await engine('sen-delta');
    expect(radio.onCalmStation).toBe(true);
    expect(radio.onKidsStation).toBe(false);
    radio.setInterval(5);
    const slot = (radio as unknown as { nextSlot: Date | null }).nextSlot;
    expect(slot).toBeInstanceOf(Date);
    const gapMin = ((slot as Date).getTime() - Date.now()) / MS_PER_MINUTE;
    expect(gapMin).toBeGreaterThanOrEqual(CALM_MIN_BREAK_MINUTES - 1);
  });

  it('airs no news, weather or ad spot on a calm station', async () => {
    const radio = await engine('spa-kobido');
    radio.setAutoRamowka(true);
    await radio.playRamowkaSpot('any');
    await (radio as unknown as { airBreak: (slot: Date) => Promise<void> }).airBreak(new Date());
    expect(newsFetches()).toEqual([]);
  });

  it('reschedules when moving between regular, kids and calm stations', async () => {
    const radio = await engine('dos-groove');
    expect(radio.onCalmStation).toBe(false);
    await radio.setStation(stationById('asmr-sen'));
    expect(radio.onCalmStation).toBe(true);
    expect(breaks.at(-1)).toBeInstanceOf(Date);
    await radio.setStation(stationById('dzieci-zabawa'));
    expect(breaks.at(-1)).toBeNull();
    await radio.setStation(stationById('spa-relaks'));
    expect(breaks.at(-1)).toBeInstanceOf(Date);
    await radio.setStation(stationById('lofi-nauka'));
    expect(radio.onCalmStation).toBe(false);
  });
});
