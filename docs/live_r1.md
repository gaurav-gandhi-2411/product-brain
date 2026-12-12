# R1 live capture (M1b)

I ran Memos 0.30.0 (`neosmemo/memos:0.30.0`) in two throwaway containers, `pbl-r1-pub` on 5251 with `MEMOS_INSTANCE_URL` set and `pbl-r1-priv` on 5252 without it. No volume, so the data dies with the container. I seeded both through the HTTP API, probed them as admin, alice, bob and guest, and crawled the slice screens with headless Chromium. No LLM calls anywhere. Everything below is read back from `brain.db` and `data/raw/`.

Command: `python -m brain.cli build --release R1 --stage live`. It takes about 3 minutes (191.2 s measured by the stage, containers up to containers removed) and is not part of `--stage all` unless I pass `--with-live`.

## Counts

| What | Count |
|---|---|
| Observations | 244 (206 HTTP, 38 browser /file/ request lists) |
| Observations by mode | pub 126, priv 118 |
| Screenshots (image rows) | 77: guest 26, alice 26, admin 20, bob 5 |
| Probes | 23: not_found 12, found 4, conflict 7 |
| Doc-vs-app conflict candidates | 7 rows, 5 distinct findings (one finding hits three pages) |

Screenshots: full size in `data/shots_full/R1/` (ignored, 3.5 MB), downscaled to 800 px wide JPEG under 150 KB in `out/screens/R1/` (committed, 1,384,495 bytes in total, largest 48 KB). The DOM text of each page is in `text_fts` with `kind='ui'`, trimmed to 4000 chars, with a `dom_hash` of the whitespace- and case-normalised text. Captions are page title plus first heading plus role plus route. OCR is not needed, the app renders real DOM text.

Ids: observations are `ui:R1:<pub|priv>:<actor>:<label>`, screenshots are `ui:R1:<mode>:<role>:<name>`. They are stable across reruns. Both are source type `ui`, see D4 in `decisions.md`: the `live:` prefix and the `live_observation` kind are kept for investigations run at query time. One label, `rss_explore`, exists as an HTTP probe and as a screenshot, so the observation carries a `~http` suffix (`ui:R1:pub:guest:rss_explore~http`). I first wrote these as `live:R1:...` and moved them with `brain retag --release R1` (244 nodes renamed).

## Five findings worth keeping

1. **The share page cannot load its own attachment.** On R1 the shared-memo page asks for `/file/attachments/.../private.png?thumbnail=true` with no `share_token`, and gets 401 (`ui:R1:pub:guest:ui_share_private_files`). The same file with `?share_token=` returns 200 (`ui:R1:pub:guest:file_private_with_own_share`). The screenshot shows a broken image (`ui:R1:pub:guest:share_private`). This lines up with R2's #6155.
2. **A share token ignores later visibility changes.** I flipped one memo PRIVATE, PUBLIC, PROTECTED, PRIVATE with the token held by a guest. The token answered 200 at every step (`ui:R1:pub:guest:flip_share_after_back_private`), while the direct memo URL went back to 401 (`...:flip_direct_after_back_private`). Revoking the link gives 404 (`...:revoke_after`), deleting the memo gives 404 (`...:gone_share_after`). An expired link gives 404 and its attachment 401 (`...:expiring_share_after`, `...:expiring_file_after`).
3. **Share links bypass the private-instance gate.** On the private container an anonymous GET of a PUBLIC memo is 401 (`ui:R1:priv:guest:get_memo_public`) and so is its file (`...:file_public`), yet a share token still returns the memo, even a PRIVATE one (`...:shared_memo_private_valid`, 200). That matches the `AuthBootstrapMethods` list in `acl_config.go`.
4. **An admin cannot read a private memo but can mint a link to it.** Admin GET on alice's PRIVATE memo is 403 (`ui:R1:pub:admin:get_memo_private`). Admin POST shares on it works, and that link reads 200 (`...:share_on_alice_private`, `...:read_own_minted_share`). The doc says "only you can read the memo".
5. **There is no switch for public visibility, and the docs promise one.** Three pages say to disable PUBLIC visibility in instance settings. Admin Settings (System, Member, Memo, Preferences, Storage) has no such control, and the MEMO_RELATED setting only holds content length, double-click edit and reactions (`ui:R1:pub:admin:setting_system`, `ui:R1:pub:guest:instance_setting_memo_related`). Public versus private is only the instance URL: profile has `instanceUrl` and no `accessMode`, `/api/v1/spaces` and friends are 404, and RSS is 200 in pub and 404 "RSS is unavailable" in priv.

## Doc conflicts

`data/raw/doc_conflicts_R1.json` has each one with quote, page and line, what I saw, and evidence ids. The rules live in `brain/live/conflicts.py` so they rerun. Summary:

- C1 (high): faq.mdx:32, usage/sharing.mdx:42, configuration/security.mdx:24, a setting that does not exist.
- C2 (medium): getting-started.mdx:54, registration "remains disabled". It starts open, and an anonymous sign-up worked even on the private container.
- C3 (high): usage/sharing.mdx:23, "signs attachment URLs so images and files load for anonymous viewers". Finding 1.
- C5 (medium): usage/sharing.mdx:12, finding 4.
- C6 (low): usage/sharing.mdx:31, the doc says "Open image", the UI says "Share as image".

I also tested "the token does not expose comments" (C4). It held: the guest share page does not show the private memo's comment, so that is not a conflict. Everything else I read in the five pages matched the app: RSS needs the instance URL, private mode redirects guests to sign-in, public memos show comments to guests, guests cannot comment or react.

These are candidates. M4 decides what is a doc bug versus a code bug.

## What I cut or left rough

- Both containers, one seed each. No second seed to check determinism across runs, only fixed content strings.
- Relations were not seeded, so I did not test that a share token hides relation graphs.
- Share expiry is tested with a 6 second link, the only kind the API accepts. The UI offers 1, 7 and 30 days and I did not click through them.
- Bob only gets 5 screenshots (home, explore, profile, two memo pages). Mobile layout and the other settings pages are not captured.
- The crawl waits a fixed 1.8 s per page instead of network idle, because signed-in pages keep a connection open and idle never came. Relative times like "14 minutes ago" are in the DOM text, so `dom_hash` differs between runs for pages with memos.
- The resize to 800 px happens inside Chromium (canvas to JPEG) because there is no Pillow in the venv and I did not add one.
- `doc_conflicts_R1.json` sits under `data/raw/`, which is gitignored, like the other raw captures.
- The idempotence of the db inserts is unit tested; I did not run the full 3 minute stage twice.
