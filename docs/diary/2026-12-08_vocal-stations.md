# 2026-12-08: Vocal stations ("Wokale i Klimaty") and kids narrator voice

## Decisions
| Decision | Why | Alternatives |
|---|---|---|
| New group `vocal-moods` with 7 stations (Dreamy, Rap Flow, Eurodance 90s, Vocal House Diva, Vocal Trance Euforia, Soulful Deep House, Hard Dance Vocal) | Owner asked for Dreamy, Rap, 90s Eurodance plus 2-4 vocal genres and liked the Hard Dance vocals | Adding them to "Popularne Gatunki" (would mix vocal and instrumental intent) |
| All stations `vocal: True` (Lyria VOCALIZATION), no "vocals"/"singing" in negatives, prompts never end in "instrumental" | VOCALIZATION steers toward vocal regions; a "no vocals" negative would cancel it | Per-station vocal flag (all of them are vocal by definition) |
| `hard-dance-vocal` is a new id; `hard-dance` untouched | Owner rule: keep the existing id and its vocals | Editing hard-dance in place |
| Own-genre stations never stream a donor archive (main.py, stream.py) | Same rule as Popularne: a borrowed host must not mean borrowed music | Donor fallback (would play raw techno on Hard Dance Vocal before the first take) |
| Kids voice Gacrux + ffmpeg pacing (tempo 0.86, -1.5 st) in `voice_pacing.py` | `GeminiClient.speak` never sends `style` (it would be read aloud), so "slow, low storyteller" must be applied to the audio; Gacrux is unused by adults, so per-voice pacing never touches adult hosts | Sulafat/Algieba (used by adult hosts), Umbriel (male), Gemini speech_metadata annotation (unverifiable without a key, touches the shared TTS path) |

## Evidence
- `cd server && python -m pytest -q`: 419 passed (py3.12 venv in /tmp; the main checkout venv is py3.9 and cannot import `dedications.py`).
- `npx vitest run`: 38 files, 257 tests passed. `npx tsc --noEmit`: exit 0. `npm run build:orbita`: exit 0 (316.9 KB).
- Kids voice proxy samples (macOS "Zosia" voice through the real `apply_voice_pacing`): same text 8.94 s -> 10.38 s,
  127.6 -> 109.9 words/min (-14%), median pitch 203.4 -> 187.5 Hz. Files: `~/Desktop/projects/files/ambiradio-kids-voice/`.
- NOT proven: Lyria takes for the 7 vocal stations failed with "1007 API key not valid" (local GEMINI_API_KEY invalid);
  real Gemini Gacrux samples could not be rendered (OpenRouter TTS 401). Script `render_gemini_samples.py` is ready in
  the samples folder.

## Lessons / gotchas
- Gemini TTS never gets the host `style`: changing KIDS_STYLE alone is silent. Audible changes need voice choice or WAV post-processing.
- ffmpeg writing WAV to a pipe leaves the data size unknown (0xFFFFFFFF); write raw s16le and rebuild the header with `wave`.
- Import order: `kids_hosts` must be imported after `hosts` (hosts imports it at the bottom); `voice_pacing` imports `hosts` first.
- Lyria VOCALIZATION gives wordless vocals and chops, never real lyrics, so keep "lyrics" excluded where words would only be gibberish.
