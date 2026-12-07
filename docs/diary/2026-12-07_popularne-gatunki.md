# 2026-12-07 — "Popularne Gatunki": 11 mainstream genres

## Decisions
| Decision | Why | Alternative rejected |
|---|---|---|
| 11 stations in a new first group `popularne` | 80/20 of listening: pop, hip-hop/trap/R&B, rock, Latin, Afrobeats, soul/disco, reggae, indie | Spread across old groups (hard to find) |
| Country and metal dropped | Blind judge heard "latin jazz"/"chillhop" for country twice; metal guitars smear | Ship anyway (fake genre) |
| VOCALIZATION only on trap/R&B and nu-disco | Judge: wordless vocals clean there; pop/reggaeton/soul vocals robotic gibberish | Vocals everywhere |
| Own negative prompt per station | Default "vocals, singing" fights vocal stations; genre exclusions stop drift | Global negative |
| No donor-archive fallback for popular stations | Donor is another genre (rock would play raw techno) | Borrow until recorded |

## Evidence
- 28 Lyria RT takes x 40 s recorded on borg (`~/Desktop/projects/files/dosradio-popular-genres/`), blind-judged by gemini-4-hydrogen-medium.
- pytest 408 passed, vitest 255 passed, tsc 0, build 0. Deploy `f179053` OK, `/radio-api/catalog` lists 10 groups, `popularne` first with 11 stations; Classic DOM shows all 11 names; recorder logged `Recording station afrobeats-slonce`.

## Gotchas
- Gemini/OpenRouter keys were rate-limited; the working audio judge route was cli-proxy-api :8317 `gemini-4-hydrogen-medium` (others 429/503, argon retired).
- Lyria ignores genre words it does not know well; "country" needs the word repeated at the start of the prompt and still fails.
