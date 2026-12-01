/**
 * Kids stations: no news breaks, no ad spots ("Dla dzieci"). Same fake audio graph as stationSwitch.test.ts.
 *
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { stationById } from '../src/radio/stations';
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

describe('kids stations (no news, no ads)', () => {
  it('schedules no news break while a kids station plays', async () => {
    const radio = await engine('dzieci-usypianki');
    expect(radio.onKidsStation).toBe(true);
    expect(breaks.at(-1)).toBeNull();
    expect((radio as unknown as { nextSlot: Date | null }).nextSlot).toBeNull();
    // even a break that was already due airs nothing on a kids station
    await (radio as unknown as { airBreak: (slot: Date) => Promise<void> }).airBreak(new Date());
    expect(newsFetches()).toEqual([]);
  });

  it('drops the pending break when switching to kids and brings it back when leaving', async () => {
    const radio = await engine('dos-groove');
    expect(breaks.at(-1)).toBeInstanceOf(Date);
    await radio.setStation(stationById('dzieci-zabawa'));
    expect(breaks.at(-1)).toBeNull();
    await radio.setStation(stationById('lofi-nauka'));
    expect(breaks.at(-1)).toBeInstanceOf(Date);
  });

  it('ignores "news now" and ad spots on kids stations', async () => {
    const radio = await engine('dzieci-przygoda');
    await radio.newsNow();
    await radio.playRamowkaSpot('any');
    radio.setAutoRamowka(true);
    expect((radio as unknown as { ramowkaSpotTimer: unknown }).ramowkaSpotTimer).toBeNull();
    expect(newsFetches()).toEqual([]);
  });
});
