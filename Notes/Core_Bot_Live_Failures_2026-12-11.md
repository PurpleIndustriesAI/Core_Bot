# Core Bot live failures, 11 December 2026: Basalt over RAC, context window, browser panel, image upload

HTML twin: `Core_Bot_Live_Failures_2026-12-11.html`. Checked on the host from 20:51 on 11 December to 01:40 on 12 December. Earlier browser work: `Browser_Reliability_2026-12-11.md`.

## Summary in plain words

* **Basalt over RAC works now, but Core Bot overflowed its context window.** At 21:44 a Core Bot turn reached Basalt on the remote laptop (the laptop's Basalt log shows a 34,101 token prompt). Basalt refused it: the prompt (34,304 tokens) plus the reply it reserves (3,056) is more than the 32,768 token window the laptop starts it with. The thread had a long history from earlier Claude turns, and switching it to qwen4 resent all of it. Core Bot can shrink and resend a refused request, but it did not understand Basalt's wording, so the turn just failed. **Fixed in Core Bot**: it now reads Basalt's refusal, resends the turn with earlier history trimmed, and remembers the 32,768 window. **Recommended on the laptop**: start Basalt with a 65,536 token context and `--fit-max-tokens` (its own guide plans 65,536 and 114,688 after 32,768), because Core Bot's agent prompt with tools needs much of 32,768 by itself.
* **Now, 12 December: Basalt fits.** Since Core Bot restarted at 00:57 on 12 December, 20 qwen4 turns over Basalt completed with no errors, among them an image turn at 01:04 in the thread that overflowed and turns that grew to 47,848 tokens. Basalt on the laptop now reports a 102,400 token window, so they fit with room to spare. Before that, the same thread was refused 8 more times between 22:54 and 00:26 (prompts of 40,092 to 47,021 tokens against 32,768), and once at 00:39 because Basalt had been restarted without image input. Core Bot's trimmed resend (afe1a91) is live too, but nothing has been refused since, so it has only run against a fake Basalt server.
* **The earlier "Basalt is unavailable over RAC"**: the laptop's RAC relay port (TCP 18443) at its old address does not answer, and it still did not at 22:00. Core Bot's Basalt engine now goes through Remote Access Crew on `127.0.0.1:48767` instead, and that path reaches the laptop.
* **Browser panel stuck on "Opening the live browser..." and the "Still unable to connect" strip**: the Core Bot server stopped answering for long stretches. The build running then still had the slow PATH scan (frozen 11.0 s at 20:53:51 and 10.2 s at 20:55:33). Before that, the V: drive with all of Core Bot's data was detached from about 19:34 to 20:22. The fixed build went live at 21:24. Freezes from starting programs remain (sent to the session fixing that).
* **Image upload stuck on "Uploading..."**: nothing reached the disk from 18:34 to 20:55. The upload path is healthy now (3.6 MB in 19 ms). The real defect was that an upload had **no deadline**. Uploads now get one, shared fairly between uploads in flight, one retry under the same upload id, then a clear message.
* **Misleading log lines**: closing the browser panel while it opened was logged as "Check that the browser engine is installed". It is now treated as a cancellation.

## Timeline (local time, 11 Dec)

| Time | Event | Source |
|---|---|---|
| 18:34 | last image upload before the gap | `<DATA_ROOT>\Core_Bot_Trial_Data\attachments` file times |
| about 19:34 | V: (VHDX on the USB exFAT SSD F:) drops; Core Bot's data goes with it | host Bridge session, `attach.log` |
| 19:34:52 | Remote Access Crew starts (later serves Core Bot's Basalt engine on 48767) | process start time |
| 19:37 | Brave restarts ("didn't shut down correctly"); the Core Bot window runs in Brave | Brave process start times |
| 20:22 | V: attached again; Core Bot starts on the 15:47 build | `C:\ProgramData\PurpleIndustries\CoreBot\attach.log`, `server.log` |
| 20:53:51 | server frozen 11.0 s: `sendTurn > findCliCandidates > existsSync` | `perf-stalls.json` |
| 20:55 | first uploads since 18:34 land (2.3 MB and 2.3 KB) | attachments folder |
| 20:55:33 | server frozen 10.2 s: `candidatesFor > findCliCandidates > existsSync` | `perf-stalls.json` |
| 21:16:51 | a restart by an unknown starter freezes 11 s at startup, then exits before serving | `server.log` |
| 21:23:56 | new build live: PATH folder cache and input queue of 512 | host Bridge session, launcher log, bundle check |
| 21:29:26 | frozen 10.4 s, outside JavaScript | `perf-stalls.json` |
| 21:30:26 | frozen 31.1 s: `reportedCliVersion > execFile > spawn` | `perf-stalls.json` |
| 21:39:14 | frozen 10.2 s while a chat turn started | `perf-stalls.json` |
| 21:43:58 | thread 124f8495 switched to qwen4 over Basalt: turn starts (engine `openai-compat`) | `events/124f8495...ndjson` |
| 21:44:31 | request sent: 91 history messages, 20 tools | `native/124f8495...ndjson` |
| 21:44:08 | frozen 10.1 s in `emit > secretValuesFor > structuredClone` (2.1 GB memory free) | `perf-stalls.json` |
| 21:44:48 | Basalt answers HTTP 400: prompt 34,304 + reply 3,056 over the 32,768 window | `events/124f8495...ndjson`, laptop Basalt log `pp=34101 end=error` |
| 21:45:08 | frozen 20.5 s in `describe > describeWith`: file reads, `spawn`, `readdir` (2.1 GB free) | `perf-stalls.json` |
| 21:46:50 | frozen 10.6 s, not profiled | `perf-stalls.json` |

## Basalt over RAC

| Path | Address | State |
|---|---|---|
| Core Bot `Native/Basalt_ACP.py` to the host's RAC connector | the host `127.0.0.1:18080` | listening (connector restarted 21:28:45) |
| RAC connector to the laptop's RAC AI relay | old laptop LAN address, TCP 18443, mutual TLS | **no answer** at 21:05 and at 22:00 (5 to 8 s timeouts) |
| Core Bot's Basalt engine (`openai-compat`, model `qwen4-35b-a3b`) | `127.0.0.1:48767`, served by Remote Access Crew | **works**: the 21:44 turn reached the laptop |
| Basalt on the laptop | laptop `127.0.0.1:8080`, Basalt 0.7.2, 1 slot, 32,768 context | answering (135.8 tok/s decode, 2,037 tok/s prefill) |

The RAC connector turns any connection error into HTTP 502 "Host is not reachable" (`rac_ai/connector.py`), which `Basalt_ACP.py` shows as "Basalt is unavailable over RAC". The relay installer binds to the laptop's wireless address at install time; the laptop's address changed today. The session that owns Basalt ("Antigravity, Kimi and Basalt in Core Bot model menu") has the findings.

## Context window

Basalt's refusal, word for word in the part that matters: "request exceeds the context window: prompt (34304 tokens) + max tokens (3056) exceeds the context (32768); requests are never truncated". Basalt reserves its default reply length inside the window and never cuts a prompt.

Core Bot's OpenAI compatible driver already shrinks and resends a refused request (`server/drivers/chat-size-limit.ts`, `smallerResend`) and remembers the window for compaction, but it only recognized OpenAI's `context_length_exceeded` and llama.cpp's `exceed_context_size_error`. Basalt's sentence matched neither, so the turn ended on the raw error.

| Window | Room for the prompt after Basalt's 3,056 token reply | Core Bot's 21:44 prompt |
|---|---|---|
| 32,768 (11 December) | 29,712 | 34,304: does not fit; history must be trimmed |
| 65,536 (recommended minimum) | 62,480 | fits with room for about 28,000 more tokens of history |
| 102,400 (laptop since 12 December) | 99,344 | fits; turns since 00:57 reached 47,848 tokens |

## Browser panel and the connection strip

* The strip says "Still unable to connect" once the page's live connection has been down for 20 s (`src/components/LiveConnectionStrip.tsx`, `CONNECTION_HELP_AFTER_MS`).
* Only one connection from the Core Bot window to port 5199 was open at 21:24, so Chromium's 6 connection limit was ruled out.
* The bundle Core Bot ran until 21:23 was built at 15:47 and lacked the PATH fix. The build since 21:23:56 has it (`PATH_LISTING_MS=2e3` in `findCliCandidates`; web bundle `LIVE_QUEUE_LIMIT 512`).
* In the 20:50 failure, the panel's stream closed while the server was still in its first `agent-browser stream status` call, and the cancelled call was logged as an engine failure.

## Image upload

Live measurements against the running server (owner trust for local requests), test files deleted afterwards:

| Upload | Result | Time |
|---|---|---|
| 179 byte PNG | 201 | 1.10 s (first write to V:) |
| same file, same upload id again | 201, same file | 0.003 s |
| 3.6 MB PNG | 201 | 0.019 s |
| delete both test files | 200, gone from disk | |

`uploadWithRetry` (`src/lib/composer-attachments.ts`) called `fetch` with no deadline, so a server that accepted the connection but stopped answering left the card on "Uploading..." forever.

## Changes (OpenMausBot worktree `core-bot-browser-wt`, branch `core-bot-browser-reliability`)

| Commit | Change |
|---|---|
| 8ddc676 | Earlier: browser typing survives a frozen server (512 unsent inputs); PATH folders read once. |
| a327956 | **Upload deadline.** Uploads in flight share one link, so each try is allowed the time all of their bytes take together, at the pace and base the server uses for its own body deadline (128 KB/s and 55 s, now shared in `upload-limits`), plus 15 s to save. A later upload or a retry extends earlier ones by its bytes. A lapsed try goes again once under the same upload id (the server dedupes), then the card says "The server did not answer the upload in time. Try again." The error body is read under the same deadline. **Cancelled browser view**: a command cancelled by the view's own abort answers 409 `view_gone` without a log line; a real launch failure that lands after the close still logs and resets. |
| afe1a91 | **Basalt context refusal.** Basalt's sentence counts as a size refusal: the turn is resent with earlier history trimmed to 80% of the room left after the reply, asked again with Basalt's fresh count if needed, and the window is remembered for compaction. |

All three ship in `Native/Browser_Reliability.patch`, applied after the tar 8 patch by `Native/Apply_Security_Overrides.py`.

A code review (separate agent) found the first upload deadline timed each upload as if it had the link to itself, so four 4 MB photos over a 1 Mbit/s uplink would all have failed where they used to land in about 130 s; that it gave up before the server would; and that the message hardcoded a brand name. All three were fixed before commit.

## Verification

* `src/lib/composer-attachments.test.ts`: 80 pass. New: no answer gives up after one retry with the same upload id and leaves no timers; an answer on the retry lands; two uploads in flight are timed by both their bytes; a refusal whose body never finishes still gives up; a file upload gets the same deadline; the allowance is never below the server's body deadline.
* `server/browser-live.test.ts`: a panel closed while its status read hangs ends with 409 `view_gone` and no warning; a launch failure that lands after the close still warns and resets the session.
* `server/drivers/chat-size-limit.test.ts`: Basalt's exact refusal (JSON and plain text) is a size refusal with window 32,768 and share 0.693; a full turn against a fake Basalt server that refuses over its window succeeds after a trimmed resend.
* 17 test files for uploads and the browser (462 pass, 27 skipped) and the 3 chat driver files (224 pass).
* New tests ran first and failed before each fix.
* Real hung server (local HTTP server that reads the upload and never answers, through Node's real `fetch`): a 200 KB image reached it twice with the full body under one upload id, both connections closed, and it gave up after two allowances of 71.6 s.
* Client `tsc -b` and the phone protocol package: clean. Server `tsc -p tsconfig.server.json`: only the 8 tar errors this worktree had before. `oxlint --deny-warnings` on every changed file: clean.
* The patch applies to the pinned revision 551b3a8 after the tar 8 patch; `Tests/test_native_patches.py` passes.
* Live on the 21:23:56 build, checked again at 22:13: no `queue_full` or `queue_halted` lines and no `browser-live` errors; a chat turn with an image went through at 21:39.
* **Live on 12 December.** The server Core Bot has run since 00:57 (runtime built 00:33 from the shared source) contains afe1a91 and the browser part of a327956: its bundle has Basalt's refusal sentence and "This browser view closed.". The web build served since 01:29:21 contains the upload deadline: the page entry `index-xu_XcDjm.js` loads `store-select-Bx4Dz2eH.js`, which has the new message. The 21:12 chunk with the older message is still on disk for tabs opened before, and nothing new loads it.
* From the 00:57 restart to 01:35: no freezes in `perf-stalls.json`, and no `queue_full`, `queue_halted`, `browser-live` or upload errors in `server.log`.
* Live upload check at 01:34 on the running server: a 69 byte and a 3.6 MB PNG returned 201 in 0.08 s and 0.04 s, the same upload id returned the same file, and both deleted (200) and left the disk. A web build made at 01:32 from the same source was identical to the served one (same entry file, same page hashes), so nothing was copied and Core Bot was not restarted.
* The browser inside the Claude app could not drive the composer: it is not paired with Core Bot, and pairing codes are the owner's to type.

## Merged with a second upload deadline

At 21:08 another session put a different upload deadline into the shared source (`core-bot-uploads-wt` commit c41c243): each attempt got 30 s plus 5 s per MB. It is replaced by a327956's, because that timer ignored uploads sharing the link (the review's main finding) and gave up before the server's own 55 s body deadline. Its test file `composer-attachments-timeout.test.ts` now checks the merged deadline (same three behaviours: scaling, giving up after one retry, landing on the retry). In the shared source afterwards: 291 tests pass in the upload, browser and size limit files; `tsc -b`, the server and the phone protocol type checks are clean; oxlint is clean. The originals are kept beside the session's scratch files.

## Known limits and follow ups

* **Laptop context: resolved.** Basalt now runs with a 102,400 token window, and every turn since 00:57 fit (peak 47,848 tokens). If it is ever started with 32,768 again, a trimmed resend keeps little history, and once the system prompt and tools alone pass about 23,800 tokens Core Bot will say the request is too large.
* **Old relay address.** RAC's AI relay at the laptop's old address still does not answer, so `Basalt_ACP.py` (the native Basalt route) fails over RAC while Remote Access Crew's route works.
* **Native Basalt route setup** (found by the Basalt session): the `coreBotBasalt` engine lost its `config.cli` when its icon was first saved at 21:15, and the Start Menu launcher never sets `CORE_BOT_BASALT_ACP_COMMAND`, so that engine says it needs its command even when the relay answers. Owned by the session "Antigravity, Kimi and Basalt in Core Bot model menu".
* **Freezes from starting programs.** 31.1 s at 21:30:26 in `reportedCliVersion`, 10.2 s at 21:39:14, and the process sampler earlier. Sent to the session "Stop Core Bot's process sampler freezing the server". Its fix (07cae42, a worker that owns one helper for process snapshots) does not cover the `--version` probes: about 20 server files still run a program with `execFile` on the main thread (among them `antigravity-runtime.ts`, `cli-version-probe.ts`, `cli-probe.ts`, `acp/version-probe.ts`, `engine-install.ts`, `browser-engine.ts`). Moving them to one shared worker is a separate follow up, the card "Core Bot: CLI probes and engine describe off main thread" (an earlier probe session failed before committing anything). The 10.4 s freeze at 21:29:26 happened outside JavaScript, so moving the probes will not touch it.
* **Engine describe freeze.** 20.5 s at 21:45:08 in `describe > describeWith` (`server/harness/registry.ts:682`): each engine's status read starts its program version check, which is the spawn, and also scans PATH synchronously in `findCliCandidates` (`env-path.ts:221`, a file check for every PATH folder times every PATHEXT entry, per engine), `npmAvailable` (`engine-install.ts:86`, another full scan) and `isAppStandaloneCopy`. The file read and folder listing frames are not yet traced to their callers. Owned by the card "Core Bot: CLI probes and engine describe off main thread".
* **Secret scrub freeze.** 10.1 s at 21:44:08 in `emit > secretValuesFor > structuredClone`: not a spawn. `secretValuesFor` (`vault-store.ts:592`) runs on every scrub of text going to bots and transcripts. Its read is cached except while the logins file is unreadable; then every call reads, decrypts and parses the file synchronously. No `structuredClone` call is in `vault-store.ts`, so that frame still needs tracing. Owned by the card "Core Bot: 10 s freeze in secret scrub (secretValuesFor)". Both freezes hit with only about 2.1 GB of memory free. Both cards wait for the owner to start them; nobody is working on either yet.
* **No watchdog while the browser panel opens.** The server sends nothing during its first connect attempt, which can take over a minute on a cold start. Left as is.
* **Large uploads on a frozen server** still wait long: a 100 MB file is allowed about 14.5 minutes per try. **An upload the server finishes after the client gave up** leaves an unreferenced file under that upload id.
* **Data on a USB drive.** V: is a VHDX on an exFAT USB SSD; its detach took Core Bot down for an hour. The internal NVMe has only about 11 GB free.
