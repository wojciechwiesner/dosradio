# 2026-12-08: Sen, Masaż i Spa, ASMR whisper hosts

Owner requests: sleep music (hypnotic, slow, no drums, no vocals, optional delta/theta layer),
massage room (Kobido, Hot Stones, Relax, optional alpha off by default), ASMR stations with real
whispering hosts, no dissonance, rare host breaks, long crossfades, samples with measurements.

## Decisions

| Decision | Why | Alternatives |
|---|---|---|
| Lock each station to one Lyria `scale` + major-pentatonic prompt tail | Consonance by construction, not by luck of the prompt | Prompt-only key hint (Lyria drifts) |
| `muteDrums` + negative prompt banning drums/transients | Lyria has a hard switch for drums; negatives cover hits and leads | Negatives only |
| Isochronic pulse (not binaural) by default, carrier on the key root, octave 2-3 | Works on speakers in a salon; the root never clashes with the key; carrier < 300 Hz survives the tone notch (`BAND_LOW_HZ`) | Binaural (needs headphones), fixed 200 Hz carrier (could clash) |
| Pulse mixed server-side per recording session, before Opus | One phase-continuous layer per session; client stays untouched | Client WebAudio oscillator (also in the live fallback, but more code paths) |
| Whisper as DSP on the TTS WAV, keyed by host style | Gemini TTS never receives the style (it would be read aloud); keying by voice would whisper Ida too | Style prompt to Gemini (dropped by `speak`), new Gemini voice (none whispers) |
| Re-normalize the whisper to -19 LUFS | A quiet whisper (-25 LUFS) under ducked music is inaudible; the whisper character is "no voicing", not "low level" | Leave at -6 dB |
| `CALM_DUCK_LEVEL = 0.12` on calm stations | Measured: under 0.24 a -14 LUFS segment covered the whisper (-0.5 to -0.9 LU); at 0.12 it sits +5.1 to +5.6 LU above | Louder voice (VOICE_GAIN is shared with all hosts) |
| ASMR constants in `asmr_voice.py` | `hosts.py` imports `calm_hosts` at its bottom; `voice_pacing` importing `calm_hosts` caused a circular import | Lazy import inside a function |

## Evidence

- `cd server && /tmp/ambi-venv/bin/python -m pytest -q`: 454 passed.
- `npx vitest run`: 268 passed; `npx tsc --noEmit -p .`: exit 0; `npm run build:orbita`: 319.7 KB, contains `sen-delta`, `asmr-szept`.
- Music proxies in `~/Desktop/projects/files/ambiradio-sleep-spa/` (synthesized, NOT Lyria): 12 x 60 s, 0 clipped samples,
  peaks -8.6 to -11.1 dBFS, about -23 LUFS. Pulse rate measured independently on the WAVs: sen-delta 2.5, sen-theta 5.0,
  spa-kobido_pulse-on 9.0 Hz (exact), and also after the Opus round trip (worker run).
- Whisper samples in `~/Desktop/projects/files/ambiradio-asmr/` (local TTS proxies, NOT Gemini): voiced ratio 0.42-0.83
  before, 0.01-0.03 after; -18.9 to -19.3 LUFS; true peak <= -1.5 dBFS; 0 clipped samples after (espeak had 1-2 before).

## Lessons learned and gotchas

- `hosts.py` imports the per-group host modules at its bottom. Any module those import must not import them back,
  and tests must import `app.hosts` first (the same latent trap exists for `kids_hosts`).
- `LiveMusicHelper` merges configs: the client must send `scale`/`muteDrums` as `undefined` for regular stations,
  or a previous calm station's key and muted drums carry over.
- The pulse fades in per Lyria session. Archive chunks play in random order with a 6 s crossfade, so at a join of two
  non-consecutive chunks the pulse phase briefly smears. Inaudible at -32 dB, but not mathematically continuous.
- The live Lyria fallback in the browser has no pulse layer; only the recorded archive carries it.
- A rate measurement on an "off" station returns music envelope noise (0.5-6.6 Hz). That is expected, not a pulse.
- Not proven here: real Lyria output for these prompts (does `scale`/`muteDrums` sound right), real Gemini whisper
  voices, listening in the browser. The local Gemini/Lyria key is invalid and edge-tts answers 403.
