# R2 live capture (M4a)

I ran Memos 0.31.0 (`neosmemo/memos:0.31.0`) in two throwaway containers, `pbl-r2-pub` on 5261 and `pbl-r2-priv` on 5262, with no volume. Same seed, same probe list and same crawl as R1 (`live_r1.md`), same command: `python -m brain.cli build --release R2 --stage live`. No LLM calls. Counts are read back from `brain.db`. Both containers were removed at the end of each of the three runs I made; `docker ps -a` showed no `pbl-` container afterwards.

## Counts

| What | R1 | R2 |
|---|---|---|
| Observations | 244 | 254 |
| By mode | pub 126, priv 118 | pub 131, priv 123 |
| Of which browser file lists | 38 | 40 |
| Screenshots (image rows, release R2) | 77 | 77 |
| Screenshots by role | guest 26, alice 26, admin 20, bob 5 | guest 26, alice 26, admin 20, bob 5 |
| Probes | 23 | 16 (10 found, 6 not_found) |
| Crawl captures skipped | 0 | 0 |

Screenshots: 800 px JPEG under `out/screens/R2/`, 1,175,025 bytes in total, largest 35,645 bytes. Full size under `data/shots_full/R2/` (ignored). Ids are `ui:R2:<mode>:<actor>:<label>` for observations and `ui:R2:<mode>:<role>:<name>` for screenshots. Wall time of the stage: 187.8 s, 194.4 s and 193.9 s over three runs (the last one is stored).

The probe count is lower than R1's because the R2 probes do not include the seven doc-vs-app conflict rows; those rules are written against the R1 evidence ids, so at R2 they find nothing and fire nothing. Doc conflicts at R2 are a later step.

## Public mode at R2

R1's public mode was `MEMOS_INSTANCE_URL`. R2 stores the access mode as the `ACCESS` instance setting. I found the call in `proto/api/v1/instance_service.proto` at v0.31.0 and the admin docs page: `PATCH /api/v1/instance/settings/ACCESS` with the body `{"name": "instance/settings/ACCESS", "accessSetting": {"accessMode": "INSTANCE_ACCESS_MODE_PUBLIC"}}` as admin (the server ignores the update mask). The seed does this for the pub container after creating the users, and records the profile `accessMode` before and after in `data/raw/seed_R2.json`: `INSTANCE_ACCESS_MODE_PRIVATE` then `INSTANCE_ACCESS_MODE_PUBLIC`, status 200. The priv container keeps the default.

The pub container has no `MEMOS_INSTANCE_URL`. In my first R2 run I still had it set, and the profile already said PUBLIC before my PATCH, so on a fresh data dir the URL alone seeds the public mode. I dropped the variable so the flip does the work. That first-run reading is from my terminal output; it is not stored anywhere, because the seed file is overwritten by each run.

## What R2 looks like

- RSS is gone: `/explore/rss.xml`, `/u/alice/rss.xml`, `/u/bob/rss.xml` and `/u/nobody/rss.xml` return 404 `{"message":"Not Found"}` in both modes, for guest and signed-in. At R1 the pub container served them.
- `GET /api/v1/instance/profile` has `accessMode` (stored as its own observation, `instance_profile_access_mode`, because the 300 character excerpt of the profile ends before the field). Guests can read `GET /api/v1/instance/settings/ACCESS` in both modes (200).
- The spaces API exists: `GET /api/v1/spaces` and `/spaces/default` return 401 for guests in both modes. `/api/v1/users/alice/spaces` is 404, `/api/v1/instance/settings/ACCESS_MODE` is 400.
- A fresh R2 instance has no space. The spaces list is empty for alice, bob and admin, and so are alice's space invitations.
- Anonymous sign-up still works on the private container (200).
- The probe list is R1's list. My additions are the R2 equivalents only: the `ACCESS` setting read, bob's spaces list, and alice's `spaceInvitations` route, plus the `accessMode` field observation.

## Changes to the R1 code, and a fix

- The share and visibility buttons moved. R1 had one button per action; R2 has one **Share** button whose menu lists Copy Link, Share as image and Manage share links. The first R2 run skipped 8 captures because of that (4 per mode: `memo_visibility_menu`, `share_panel`, `share_panel_created`, `share_image_dialog`). The crawler now tries the R1 selectors and falls back to the R2 menu; the visibility icon is found by its aria-label. After that, 0 skipped.
- Probe times. R1 gave every probe the time of the batch insert (1 distinct value across 23 probes). A probe now takes the time of its newest evidence: 9 distinct values across the 16 R2 probes. R1's rows are unchanged.
- `image.dom_hash` and `source_version` hashes drop relative times, ISO timestamps and random ids first (D7). R1's `image.dom_hash` values were left as they were.
- The R2 probe "instance profile exposes accessMode" first reported `not_found` because it looked in the cut excerpt. That was my bug, fixed by the separate observation above.

## What I cut or left rough

- One seed per container, as at R1. No second run to check determinism.
- Relations and invitations were not seeded. No space was created, so the space screens show the empty state only. A space with members would be a new scenario, which I did not add.
- The bob role still has 5 screenshots.
- The stored observation bodies are raw excerpts as at R1; only what I print goes through `brain.redact.mask`.
