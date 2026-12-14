# Event path stall at 21:44 on 11 Dec 2026: cause and fix

12 Dec 2026. Commits `8201e1c` and `d6b4892` on branch `core-bot-secret-scrub` (worktree
`<build drive>\Build\Core_Bot_Native_exm_7pcg\core-bot-scrub-wt`, cut from `07cae42`). Patches: `Event_Path_Stall.patch` and `Notification_Masking.patch`, in Core_Bot `Native/` on
dev and in the session notes folder. The HTML twin has the charts.

## In short

* On 11 Dec at 21:44:08 the Core Bot server stopped answering for about 10 seconds. The stall watch caught it working through two jobs it does for every event an engine sends: updating progress on open assignments, and masking saved Vault secrets in the event before it is logged.
* The structuredClone frame does not come from vault-store.ts. It comes from readAssignment in server/runtime/store.ts, which copies an assignment each time it is read. For every event, coordinator.progress read and copied every open assignment in every thread, only to pick the ones in the event's own thread.
* Masking rebuilt the Vault's list of values for every single string in every event. When the Vault file cannot be opened, each of those rebuilds also read, decrypted and parsed the file again.
* The fix reads only the event thread's open assignments through the index that already exists, and keeps one frozen value list per bot until the Vault's data changes. With 200 open assignments a progress update now costs 78.7 µs instead of 3.84 ms; a burst of 200 events with 200 open assignments blocks the server for 40.3 ms instead of 1.73 s (C: drive).
* Masking guarantees are unchanged: every saved value is still masked, each bot still sees only its own values masked, and a fixture server run end to end shows the saved value masked in the reply, the messages and the event log.
* The record itself holds only 11 profile samples in its 2 second profile, where a busy thread gives about 2,000 at one sample a millisecond. The process got very little CPU while it was stuck, so the machine being short of CPU or memory (2.1 GB available) most likely stretched this work into 10 seconds. The fix removes the part that grows with open work, Vault size and event size; it cannot remove that pressure.
* The end to end run also found a separate, older gap: the "finished" notification kept and sent a preview of the reply without masking, the same way with or without the first patch. A second commit (d6b4892, Notification_Masking.patch) masks every notification before it is kept, put in an inbox or sent to a screen or phone. Run again end to end with both patches, the saved value appears nowhere in the data folder, and the notification feed shows it masked.

## Words used here

* **Main thread**: The one thread that runs the server's JavaScript. While it is busy nothing else is answered: the app freezes.
* **Stall watch**: A helper thread that notices when the main thread stops answering for 10 s and records a 2 s CPU profile of it.
* **Profile sample**: One look at what the thread is doing, taken every millisecond. A busy thread gives about 2,000 in 2 s.
* **structuredClone**: A built in function that makes a deep copy of an object. Copying every assignment for every event is what showed up.
* **Assignment**: A piece of work one bot hands another, kept in runtime.db while it is open.
* **Masking (scrub)**: Replacing a saved secret's value with dots in any text a bot, a log or a screen can read.
* **Median, p95**: The middle and the 95th percentile of many timed calls; the median is what a typical call costs.

## What the record shows

Record `at 1797054248231` in `<DATA_ROOT>\Core_Bot_Trial_Data\perf-stalls.json` (05:44:08.231 UTC, 21:44:08 local): kind `js`,
blocked 10,080 ms, 2,104 MB available, not a process start. Own samples: `structuredClone` 4, `secretValuesFor`
(chunk-3ZJWBVAS.js:3874) 3, `readAssignment` (index.js:2230) 2, anonymous index.js:15011 1, `now` 1: 11 in all.

Busiest stack, outermost first (24 frames kept): emit (Claude driver) > emit (auth recovery) > outsideTurn (crash guard)
> ... > publish > write > deliver > batchSaves > bus listener (index.ts:5031) > progress > live > all > timeBlocking >
(store.all row callback) > readAssignment > structuredClone.

| When | Blocked | Samples | Busiest frame |
|---|---|---|---|
| 11 Dec 18:11 | 10.9 s | 1,267 | idle, spawn |
| 11 Dec 20:53 | 11.0 s | 663 | existsSync (findCliCandidates) |
| 11 Dec 20:55 | 10.2 s | 373 | existsSync (candidatesFor) |
| 11 Dec 21:19 | 10.7 s | 64 | index.js, all callback |
| 11 Dec 21:30 | 31.1 s | 834 | spawn (reportedCliVersion) |
| 11 Dec 21:39 | 10.2 s | 107 | garbage collector |
| 11 Dec 21:44 | 10.1 s | 11 | structuredClone, secretValuesFor |
| 11 Dec 21:45 | 20.5 s | 362 | readFileUtf8 (parseCmdShim) |

## Where structuredClone really comes from

Not `vault-store.ts` (and zod 4.6.7 has none): `readAssignment` in `server/runtime/store.ts:178` returns
`structuredClone(memo)` for each row. `coordinator.progress(threadId)` runs for every bus event (`index.ts:5031`) and
called `live()`, which read `store.all({ nonTerminal: true })`: every open assignment in every thread, each copied.

Masking sits in the bus's log write: `redactSecrets(event)` (`harness/bus.ts:213`) passes every string through
`scrubHeldSecrets`, which runs every registered masker (`index.ts:733` email, `index.ts:735` HeldSecrets,
`host/secret-cards.ts:175` the Vault card). HeldSecrets' `currentForms` called `secretValuesFor` each time, which spread
the Vault's values into new arrays for each string.

## Reproduction on fixtures

* scripts/bench-secret-scrub.ts builds everything from fixtures: a Vault file of obvious fake values (2, 50 or 500 values, half for every bot) written straight into a temporary folder, a temporary runtime.db with 10, 50 or 200 open assignments with 1,500 character briefs, and events shaped like a driver's tool event. It never opens the person's data folder.
* On the base commit 07cae42 a burst of 200 events with 200 open assignments kept the main thread busy for 1.73 s without a break. Its profile's busiest stack is live > all > timeBlocking > (anonymous) store.ts:338 > readAssignment > structuredClone: the same chain the 21:44 record ends in.
* With a Vault file that exists but cannot be opened, 5 structured events kept the main thread busy for 25 s (readFileUtf8, open and decrypt at the top of its profile). At 21:44 the live Vault was readable: server.log has no "could not be opened" warning and logins.json.enc is 610 bytes (only its size was looked at; it was never opened). So this path did not cause the stall, but it would multiply any such stall, and it is fixed too.
* Machine: win32 10.0.26300, 12 logical CPUs, Node v24.24.0. C: is the system NVMe drive; V: is a file backed virtual disk, where the trial data lives. Each case timed every call on its own after a warm up; 2,000 calls for masking, 200 for a tool event, 50 for a structured event (5 for the unreadable Vault, where one took 4.49 s before the fix).

## The fix

**Fix 1, server/runtime-coordinator.ts.** progress(threadId) and held(threadId) now call runningRowsIn(threadId), which reads store.all({ nonTerminal: true, assigneeThreadId: threadId }) through the assignments_assignee_thread index (the same read other methods already used) and keeps the running rows whose destination is that thread. The rows each event touches no longer depend on how much open work there is elsewhere.

**Fix 2, server/vault-store.ts, VaultStore.** secretValuesFor(botId) returns one frozen list per bot, kept for the exact data object the store holds. Every change to the Vault goes through write(), which replaces that object, so a save, edit or removal gives a new list at once. At most 64 bots' lists are kept.

**Fix 2, server/vault-store.ts, unreadable file.** On the masking path only, a file that could not be opened is tried again at most once a second (readForMasking). Every other read still reads at once, and a value can only be handed out by a read that succeeded, which fills the cache the masking path reads first.

**Fix 2, server/vault-store.ts, HeldSecrets.** currentForms keeps a bot's mask patterns while the store hands back the same list and no password was filled since; the old version counter is gone from its interface.

## Masking guarantees kept

* Every saved value is still listed: GitHub tokens, every visible login's password and TOTP secret, 1Password, Bitwarden and Secrets Manager tokens, and every visible secret. The list is built by the same code as before.
* Per bot visibility is unchanged: each bot id has its own list; masking without a bot id lists every value.
* A change shows at once: the kept list belongs to one data object, and every save, edit or removal replaces that object (test: keeps one value list per bot until a save changes it).
* Passwords a bot filled are still added at once (filledVersion is still checked).
* A repaired Vault file is masked as soon as anything reads a value to hand out (test: masks a repaired file's values as soon as anything reads them to hand out).
* The lists are frozen, so no caller can change the shared copy.

New tests:

* reads only the thread's own live rows on progress and held, which run for every runtime event (runtime-coordinator-reads.test.ts)
* keeps one value list per bot until a save changes it, so a text costs no rebuild (vault-store.test.ts)
* builds a bot's masks once, and again only when the store hands back another list or a password is filled
* tries a file it could not open again at most once a second while masking
* masks a repaired file's values as soon as anything reads them to hand out

## Before and after

Per call medians (C: system NVMe, V: file backed virtual disk):

| Case | C: before | C: after | C: change | V: before | V: after | V: change |
|---|---|---|---|---|---|---|
| Progress update for one event, 10 open assignments | 202 µs | 51.6 µs | 3.9x | 177 µs | 89.2 µs | 2.0x |
| Progress update for one event, 50 open assignments | 924 µs | 51.9 µs | 18x | 799 µs | 84.6 µs | 9.4x |
| Progress update for one event, 200 open assignments | 3.84 ms | 78.7 µs | 49x | 3 ms | 90.5 µs | 33x |
| Burst, per event: 50 open, 500 events | 1.5 ms | 216 µs | 6.9x | 979 µs | 254 µs | 3.9x |
| Burst, per event: 200 open, 200 events | 8.67 ms | 202 µs | 43x | 3.45 ms | 273 µs | 13x |
| Mask one id (36 chars), live size vault (2 logins) | 1.4 µs | 0.6 µs | 2.3x | 1.5 µs | 0.6 µs | 2.5x |
| Mask one 4 KB tool output, live size vault | 4.8 µs | 4.7 µs | 1.0x | 5.4 µs | 5.3 µs | 1.0x |
| Redact one tool event, live size vault | 99.6 µs | 126 µs | 0.8x | 141 µs | 90.1 µs | 1.6x |
| Redact one structured event (2,000 strings), live size vault | 2.26 ms | 1.49 ms | 1.5x | 2.79 ms | 954 µs | 2.9x |
| Mask one id, 50 value vault | 7.8 µs | 3.2 µs | 2.4x | 5.3 µs | 2 µs | 2.6x |
| Redact one structured event, 50 value vault | 9.57 ms | 3.25 ms | 2.9x | 7.83 ms | 2.06 ms | 3.8x |
| Mask one id, 500 value vault | 52.6 µs | 12.8 µs | 4.1x | 52.4 µs | 11.1 µs | 4.7x |
| Mask one 4 KB tool output, 500 value vault | 1.08 ms | 883 µs | 1.2x | 955 µs | 889 µs | 1.1x |
| Redact one tool event, 500 value vault | 2.64 ms | 1.35 ms | 2.0x | 1.8 ms | 1.92 ms | 0.9x |
| Redact one structured event, 500 value vault | 74.5 ms | 8.89 ms | 8.4x | 64.8 ms | 11.1 ms | 5.8x |
| Mask one id, unreadable vault | 1.62 ms | 0.2 µs | 8,100x | 1.21 ms | 0.2 µs | 6,050x |
| Redact one tool event, unreadable vault | 19 ms | 72.1 µs | 264x | 20.9 ms | 108 µs | 194x |
| Redact one structured event, unreadable vault | 4.49 s | 1.16 ms | 3,871x | 3.33 s | 1.53 ms | 2,176x |

Masking one 4 KB tool output, and a single tool event (live size Vault on C:, 500 value Vault on V:), did not change beyond noise: that time goes
to matching the text against each mask, which this fix leaves alone.

Main thread busy without a break:

| Case | C: before | C: after | C: change | V: before | V: after | V: change |
|---|---|---|---|---|---|---|
| Burst: 50 open assignments, 500 events | 751 ms | 108 ms | 7.0x | 489 ms | 127 ms | 3.9x |
| Burst: 200 open assignments, 200 events | 1.73 s | 40.3 ms | 43x | 690 ms | 54.7 ms | 13x |
| 50 structured events, 500 value vault | 5.71 s | 445 ms | 13x | 2.8 s | 561 ms | 5.0x |
| 5 structured events, unreadable vault | 25 s | 6.9 ms | 3,624x | 21.9 s | 9.8 ms | 2,233x |

## Verification

| Check | Result |
|---|---|
| Unit tests on the branch | 560 passed in the 28 affected test files. One unrelated failure: server/email/client.test.ts calls symlinkSync, which Windows refuses without symlink rights; that file is not touched. |
| Patch chain on a fresh 551b3a8 | apply_native_patches applied Tar_8_Migration, Basalt_Context_Refusal, Basalt_Model_Catalog, Browser_Reliability, Quiet_Process_Sampler and then Event_Path_Stall.patch (from a CRLF copy). The six changed files match the commit byte for byte (line endings aside). |
| Typecheck on the combined tree | tsc -p tsconfig.server.json --noEmit: 0 errors. (On the branch alone the only errors are the known tar 8 ones the Tar_8_Migration patch fixes.) |
| Lint on the combined tree | oxlint --deny-warnings . : no findings. |
| Tests on the combined tree | 291 of 291 passed in vault-store, redact, runtime-coordinator, runtime-coordinator-reads, secret-cards, routes/vault and bitwarden-secrets. |
| End to end on a fixture server, first patch | control-omb's launchVerificationServer on the combined tree (temporary data folder, fake Claude engine). A fake secret was saved through POST /api/vault/secrets (201), then a turn ran two Bash calls whose output held it and a reply that named it. The turn settled in 535 ms. Reply as stored: "The saved value is •••••• and the control is plain-e2e-control-K4wZ8.". The value appears 0 times in the messages (2 masks) and 0 times in the server log, the event log, the native log, runtime.db or the memory journal. A control value that was never saved was found 39 times in 7 files, so the scan does find plain text. No error lines in the server log. The data folder was removed afterwards. |

## Second patch: the finished notification was not masked

In the first end to end run the saved value appeared once in `messages.db`: a `notification_log` row titled "Fixture
Starter finished" whose body was an unmasked preview of the reply. The same run without the first patch gave the same
row, so the gap is older than it. Commit `d6b4892`, patch `Notification_Masking.patch` (9 files), closes it.

**Where the words are masked.** Each notification is masked where every one of them passes. buildNotification, buildSpendNotification and buildNoticeNotification (server/notify.ts) mask the detail for the bot the notification is about before summarize cuts it to a preview, and mask the title too. logNotification (server/message-db.ts) masks title and body before it saves the entry and returns it; that returned entry is the one broadcast to screens and offered to phone push, whichever code built the notification. teamMessages.route (server/host/team-messages.ts) masks before either inbox keeps the words.

**Why before the cut.** A preview cut through the middle of a saved value would leave its first part, which no mask can match any more. So masking runs before every cut: summarize in the builders, the proactive brief's 200 character slice (server/host/proactive.ts), and the person inbox's 200 character line (server/host/person-inbox.ts).

**Whose values.** Masking follows each bot's visibility, as that bot's chat text does (redactSecretsInText with the bot's id). The person inbox masks every saved value, because its notifications carry words that came from other bots.

**New helper.** redactNotification (server/redact.ts) masks title and body and hands back the same object when nothing changed.

New tests:

* a saved value in a notification is masked for the bot the notification is about, whichever builder made it (notify.test.ts)
* a saved value leaves no part of it where the preview is cut (notify.test.ts; fails without the fix)
* logNotification masks a saved value in a notification it keeps and hands back, however the notification was built (message-db.test.ts)
* a saved value in a notification is masked before it reaches an inbox (team-messages.test.ts)
* a value saved for the sending bot is masked in the inbox notification, even where the preview is cut (team-messages.test.ts; fails without the fix)

| Check | Result |
|---|---|
| Tests on the branch | 824 passed in the 33 test files that use the changed modules (notify, message-db, team-messages, person-inbox, proactive, redact and every caller's tests). One test timed out at 40 s while all 33 files ran together on the V: disk; alone it passed in 2.4 s. |
| Tests fail without the fix | The two cut tests fail on the code before this commit: the preview kept the first 14 characters of the saved value. |
| Patch chain on a fresh 551b3a8 | apply_native_patches applied the four native patches, Quiet_Process_Sampler, Event_Path_Stall.patch and Notification_Masking.patch, the last two from CRLF copies. All eleven files the two patches change match the commits byte for byte (line endings aside). |
| Typecheck, lint, layers | On the combined tree: tsc -p tsconfig.server.json --noEmit 0 errors; oxlint --deny-warnings . no findings; scripts/check-layer-imports.mjs OK. |
| End to end on a fixture server, both patches | The same fixture run as above on the combined tree. Save 201, turn settled in 639 ms. The notification feed (GET /api/notifications) holds the saved value 0 times and shows 1 mask; its finished notification reads Fixture Starter finished: "The saved value is •••••• and the control is plain-e2e-control-K4wZ8.". The messages hold it 0 times (2 masks), the server log 0 times. Files in the data folder holding it: fake-claude-dump.json (the fake engine's own input dump; messages.db and its WAL no longer do). The control value was found 39 times in 7 files. 0 error lines in the server log. The data folder was removed afterwards. |
| Whole Core_Bot dev patch list, built the real way | Native/Prepare.py from branch core-bot-event-path-stall on a fresh 551b3a8, fetched from the local source copy instead of the network: rebranding, Pentagon_Body, security pins, then all 10 patches in NATIVE_PATCHES with these two last. All 15 files the two patches change match the commits. tsc 0 errors, oxlint no findings, layer check OK. Tests: 998 passed in 36 files; 2 failed in secret-cards.test.ts only because rebranding turns the upstream branding into Core Bot in text those tests expect. Neither patch touches that file. |
| End to end on the prepared dev tree | The same fixture run on that prepared tree: save 201, turn settled in 561 ms. The saved value appears 0 times in the notification feed, 0 times in the messages and 0 times in the server log. Files in the data folder holding it: fake-claude-dump.json. 0 error lines in the server log. The data folder was removed afterwards. |

## How to ship

1. On Core_Bot dev (branch core-bot-event-path-stall), Event_Path_Stall.patch and Notification_Masking.patch are in Native and at the end of NATIVE_PATCHES in Apply_Security_Overrides.py, after Folder_Lock.patch, each with a comment that points to this note. Notification_Masking.patch needs Event_Path_Stall.patch before it.
2. Neither touches a file that any other patch on that list touches. Quiet_Process_Sampler.patch, not on the list yet, touches other files too, so it can go anywhere after Browser_Reliability.patch.
3. Rebuild Core Bot as usual: Native/Prepare.py checks out 551b3a8, rebrands it, and Apply_Security_Overrides applies the whole list.

## Follow ups (not done here)

* A line a bot passes into a person's inbox (message_person) is stored by the store with the inbox bot's visibility, not the sending bot's. A value saved only for the sender could then stay readable in that inbox line, though its notification is now masked. Not checked end to end here.
* The email masker rebuilds every password's forms on every call (server/email/service.ts:103), for every string of every event. It is cheap while no mailbox is saved, but has the same shape as the old Vault path.
* scrubHeldSecrets asks heldSecretMates(botId) for every string (shared/redact.ts:153); a memo per bot would remove that walk.
* Matching is still one pass over the text per mask form, so a 500 value Vault costs about 1 ms per 4 KB of tool output (unchanged by this patch). One combined matcher over all forms would make it a single pass.
* Other coordinator methods (activeDirect, assignerOf, awaitingTeammateThreads, followCard and more) still read every open assignment through live(). None was in the stall's stack; whether any of them runs for every event was not checked here.
* Find out why the server got so little CPU at 21:44 (11 samples in 2 s): its priority or EcoQoS state, and memory pressure at 2.1 GB available.
* coordinator.close() stops the runtime but leaves its runtime.db open (the bench closes the store itself, or Windows cannot delete the folder).
* The perf log also has three outside JavaScript stalls on 12 Dec between 01:34 and 01:44 local time with no stack; not looked at here.

## Files in the session notes folder (not in the repository)

* `Event_Path_Stall.patch`: git format patch of commit `8201e1c` (6 files, noreply author).
* `Notification_Masking.patch`: git format patch of commit `d6b4892` (9 files, same author); apply it after `Event_Path_Stall.patch`.
* `Notification_Masking_e2e.json`: end to end report with both patches (fake values only).
* `Event_Path_Stall_bench_before-C.json`, `_after-C.json`, `_before-V.json`, `_after-V.json`: raw bench output.
* `Event_Path_Stall_e2e_with_fix.json`, `Event_Path_Stall_e2e_without_fix.json`: end to end reports (fake values only).
* Bench: `node --experimental-strip-types --no-warnings scripts/bench-secret-scrub.ts [--dir <folder>] [--quick]`.
