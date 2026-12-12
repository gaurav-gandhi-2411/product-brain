# Live investigator (M2c)

The investigator is what the agent calls for "what happens if..." questions the stored evidence cannot answer. It gets a goal, a role and a release, acts on a fresh running Memos container, and hands back observations and screenshot ids. Per D4 these are type `live`, belief order 1.

## Design

- `brain/live/sandbox.py`: one fresh container per investigation, named `pbi-<run>-<n>`, host port from 5301-5320, no volume. R1 pub sets `MEMOS_INSTANCE_URL`; everything else keeps the image defaults. Only users are seeded (admin first, then alice, bob, carol), so the instance starts with no memos. A global semaphore caps live sandboxes at 3, the size of the eval worker pool. Cleanup is a context manager plus `atexit`; `brain sandbox-clean` lists the `pbi-` containers and then removes them, in two docker calls. Nothing else is ever touched.
- `brain/live/tools.py`: `http(actor, method, path, json, query)` through Playwright's request context, and `browser(actor, route)` in headless chromium. Bodies and page text are masked with `brain.redact.mask` and clipped (600 and 1500 chars). Screenshots are 800 px jpegs under `data/shots_live/` (gitignored). The browser context can only reach the sandbox origin; everything else is aborted.
- `brain/live/investigator.py`: one sonnet call per step, strict JSON, at most 8 steps. The prompt holds the goal, the actors, the tool schema, the caller's hints and the trimmed earlier results, and says not to use prior knowledge of the product. Guards run in code, not in the prompt: tool and actor allow-lists, path must be a single-slash relative path, a refused action costs a step and is shown back to the model.
- Observations come back to the caller. The investigator never writes brain.db, so parallel eval workers and question order cannot change the stored brain. `persist(con, run_id, investigation)` stores them as `live_observation` sources with text_fts rows when a caller asks (M5 learning, `ask --learn`).
- Replay trace: `signature` is a hash of release, mode, role and the goal with digits and quoted strings replaced. `steps` holds `{tool, args_template, expects_status}` where memo, share, attachment and comment ids, uids and tokens seen in earlier results become `{memo_1}`-style placeholders.
- Agent wiring: the live route runs last in a round so it sees hints, taken from endpoint strings in retrieved code, doc and test rows (cap 10). One live route call per question, which is one investigation per release in scope. `--no-live` turns it off.

## Measured

Two real runs, sonnet, no cache hits, numbers from `Investigation.stats`.

| run | steps | sonnet calls | screenshots | container start | seed | per LLM step | total |
|---|---|---|---|---|---|---|---|
| R1 pub, private memo read by bob and guest | 4 (3 tool, 1 done) | 4 | 0 | 1.08 s | 0.67 s | 10.3-12.3 s | 46.6 s |
| R2 priv, public memo, guest, flip access | 8 (7 tool, 1 done) | 8 | 0 | 1.06 s | 0.68 s | 10.1-19.2 s | 104.3 s |

The container is not the cost, the model calls are: about 10 to 19 s each through `claude -p`. Browser calls were checked directly, not through the model: 1.9-2.3 s per page including sign-in and a screenshot (9-12 KB jpeg).

R1 gave the expected answer: bob 403, guest 401 on a private memo. The R2 run did not finish the goal. It created the memo, got 401 as guest, found no field to flip access with and said so. The hint I wrote by hand for it was vague and partly wrong (I pointed it at the GENERAL setting), so this tells me about hint quality, not about the tool. It did not invent a result; it reported the missing step.

## Limits

- Multi-step UI flows are out of reach: `browser` opens one route and reads it. No clicking, typing or waiting for a specific element. Anything that needs the UI to act has to be an api call.
- Browser sign-in copies the refresh cookie out of the gateway's `grpc-metadata-set-cookie` header into the context. That works on R1; I did not check the R2 UI.
- Hints are the whole product knowledge. If retrieval found no endpoint, the model has to guess paths and will often waste steps.
- No retry when sonnet returns non-JSON: it costs a step.
- R2 pub and priv are the same container; only R1 has an env switch for public mode.
- Per-step timeout covers the model call (120 s). A hung page is bounded by playwright's 20 s navigation timeout, not by an overall deadline.
- TODO: replay of `steps` without the model is not built (M5).
