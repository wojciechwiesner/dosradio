# 2026-12-08 YouTube Live restream + moderated chat, admin audit

Branch `hermes/ambi-ytlive-admin-1208`. Not deployed (Hermes deploys after review).

## Decisions

| Decision | Why | Alternatives |
|---|---|---|
| Overlay as a Pillow PNG re-read by ffmpeg (`-f image2 -loop 1`), written atomically | The local ffmpeg build has no `drawtext` (no libfreetype) and prod is not guaranteed to; PNG also gives full control over Polish glyphs and layout | `drawtext` filter (not available), second video input from a browser capture (heavy) |
| One ffmpeg per station, fed from `StreamHub` Ogg subscription over stdin | Reuses the exact audio listeners hear, no second Lyria session, no transcoding hop | Pull the public HTTP stream (extra hop, CDN auth) |
| Chat moderation cascade: deterministic filter, then LLM judge (fail-open), then mandatory admin approval | Nothing from YouTube can reach air without a human click; the LLM only ranks, never approves | Auto-air on LLM pass (rejected: brand risk) |
| Approved messages reuse `listener_comments` with `source=youtube` and status `review` before approval | Host-break pipeline, dedupe and "aired" tracking already exist; `review` is invisible to `_best_pending` and to the public feed | Separate table + separate host path (duplication) |
| Approval moves `created_at` to approval time | The host picks fresh comments only; a message approved an hour later must still be eligible | Separate `approved_at` column read by the host (bigger change in shared code) |
| Quota spread until the Pacific reset, API key in `x-goog-api-key` header | 10 000 units/day, `list` costs 5; key never appears in URLs or logs | Fixed interval (burns quota by noon) |
| Replies behind `YOUTUBE_POST_REPLIES=1`, off by default | `insert` costs 50 units and needs OAuth; posting as the channel is outward-facing | On by default |
| YouTube tab in its own `public/admin-youtube.js` | `admin.html` is already over 300 lines | Inline in admin.html |
| Placeholders in `server/youtube.env.example` | Agent rules forbid reading `.env*`; Wojciech merges them into `server/.env.example` | Edit `.env.example` blind |

## Evidence

- Tests: `cd server && .venv-t/bin/python -m pytest -q` passes in full, including 46 new YouTube tests (moderation 17,
  chat 11, restream 8, store + admin router 10).
- Dry run `server/scripts/youtube_dry_run.py`: real `RestreamManager` writing to a local file. ffprobe result:
  `h264 1280x720 30/1`, `aac 44100 2ch`, duration 10.067 s. Final state `finished`, `last_exit 0`, 0 restarts.
- Overlay refresh while ffmpeg runs: `docs/ambiradio/shots/youtube-live/frame_early.png` (1 s, no comment) and
  `frame_late.png` (8 s, Kasia's approved comment on screen). Both were extracted from the same .flv.
- Local API with `X-Admin-Token`: `/status` 200 (401 without the token), dummy key never in the body
  (`grep -c` = 0), `dos-groove` key=set (channel), `lofi-nauka` key=missing, quota 0/10000, reserve 500.
- Browser (`admin_youtube_tab.png`, `admin_youtube_after_actions.png`): the queue was seeded through `ChatFilter`.
  - Three messages passed to review; PromoBot was blocked as a link and Ola as caps.
  - Approving Kasia moves the message to "Zaakceptowane" and the frame shows the comment.
  - Banning PromoBot adds a ban row.
  - The console shows no app errors.

## Lessons learned and gotchas

- **Comment id prefix:** `comments._token("yt")` yields `yt` + hex with no underscore. The router first checked
  `startswith("yt_")`, so every approve returned 404. A router test now covers the whole approve, reject and ban path.
- **zsh globs inside `&&` chains:** `rm frame_*.png` with no match aborts the whole chain. As a result, the tone file
  was never generated and ffmpeg exited 187 in a restart loop. Use `rm -f` without a glob, or `setopt nonomatch`.
- **Running the app locally without secrets:** use `env -i` with dummy `GEMINI_API_KEY` and `DOSRADIO_SECRET`
  values, because config reads only `os.environ`.
- **Cloudflare and Python's urllib:** prod rejects the default urllib User-Agent, so the audit script sends a custom one.
- **ffmpeg build:** the local ffmpeg has no libvorbis, so the dry-run tone is Opus-in-Ogg, which is also what
  StreamHub produces.
- **Not exercised:** a real RTMPS push to YouTube and a real chat poll. Both need Wojciech's key and OAuth
  (see below).

## What Wojciech must provide before go-live

1. A stream key from YouTube Studio for each channel: `YOUTUBE_STREAM_KEY_<STATION>` (for example
   `YOUTUBE_STREAM_KEY_DOS_GROOVE`), or one global `YOUTUBE_STREAM_KEY`.
2. Chat access. Choose one option:
   - **API key:** `YOUTUBE_API_KEY` from a Google Cloud project with YouTube Data API v3 enabled, plus
     `YOUTUBE_VIDEO_ID_<STATION>` or `YOUTUBE_LIVE_CHAT_ID_<STATION>` for each broadcast.
   - **OAuth:** `YOUTUBE_OAUTH_CLIENT_ID`, `YOUTUBE_OAUTH_CLIENT_SECRET` and `YOUTUBE_OAUTH_REFRESH_TOKEN`
     (refresh token issued with the `youtube.force-ssl` scope, which the Google docs require for liveChatMessages.insert). OAuth also finds the active broadcast by itself.
3. Replies (optional): set `YOUTUBE_POST_REPLIES=1`. This requires OAuth.
4. Merge `server/youtube.env.example` into `server/.env.example` and the prod env, then restart the server.
