# Admin audit 2026-12-08 (`public/admin.html` + `server/app/admin_api.py`)

Scope: every tab of https://ambiradio.com/admin.html against the real API responses on prod (read-only GETs with
the admin token; no mutations on prod). Field names were compared one by one between the JSON and the renderer.

## Method and evidence

- All admin GETs on prod answered 200 with the token and 401 without it.
- Each tab renderer was replayed against the dumped JSON; a field was flagged when the renderer read a key that the
  response never contains (the tab showed `0`, `-` or 1970 dates instead of real values).
- After the fixes the panel was served locally (static + API proxy) and clicked through in Chrome; the console showed
  only the favicon 404 and the expected 401 before login.

## Fixed in this branch (small, frontend only)

| Area | Problem | Fix |
|---|---|---|
| Dashboard KPIs | Read `u.total`, `u.plus`, `a.total_mb`; API sends `registered`, `active_plus`, `total_disk_mb` | `pick()` with real names first, old names as fallback; added "Nowe leady" |
| Dashboard KPIs | "Online teraz" / "Aktywni 24h" keys do not exist in `/admin/overview` | Removed (listener KPIs already cover it) |
| Archive by station | Expected an array `by_station`; API returns object `per_station` | Build rows from `per_station`, sorted by hours; `disk_mb` |
| Archive header | `current_recording_station` vs real `current_station` | Read both |
| Dates everywhere | `fdate()` treated unix seconds as milliseconds (1970) | Numbers < 1e12 are seconds |
| AI costs | Cost read `cost_usd`; API sends `estimated_cost_usd` | Read it first |
| Groups form | POST sent `{name, parent_id}`; `GroupCreateRequest` requires `id` (422) and has no `parent_id` | Sends `id` (slug from name, editable) + `tagline`; id read-only on edit |
| Users | "Free" kept leftover `plus_days` | Sends `plus_days: 0` |
| Users list | View detection ignored `view_mode` / `ramowka` | Checks both |
| Leads | Second line showed a non-existent `contact` | Shows `industry · team_size` |
| Errors | FastAPI 422 arrays rendered as raw JSON | `loc: msg; ...` text |

## Bigger issues (not fixed here, need a decision)

1. **Subgroups are a placeholder.** The UI says "Dodaj grupę / podgrupę", but the catalog has no parent groups
   (`GroupCreateRequest` has no `parent_id`). Either add `parent_id` to the backend + catalog tree, or drop the word
   "podgrupa" from the UI.
2. **Spots `audio_ready: false` is invisible.** A spot whose TTS failed looks identical to a ready one and silently
   never airs. Needs a pill and a "regenerate" action.
3. **Station form posts `on_air`, the API ignores it.** Toggling it does nothing. Either wire it to the scheduler or
   remove the control.
4. **`admin.html` lives in `public/`** and ships with every frontend build to the CDN. It is protected by the API
   token, so no data leaks, but the page itself is public and indexable. Move it behind the backend or add
   `noindex` + a separate path.
5. **`admin.html` is ~505 lines**, over the 300-line house rule. New tabs should go to separate files (the YouTube
   Live tab already does: `public/admin-youtube.js`); the existing tabs should be split the same way.
6. **Mutations were not exercised on prod** (by design: no writes on prod during an audit). Create/patch/delete for
   groups, stations, spots, users and leads were checked only locally and by reading the request models.
