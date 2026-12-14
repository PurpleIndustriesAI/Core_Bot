# Core Bot browser: typing that survives a frozen server

11 December 2026. Branch `browser-reliability-laptop-prep`. Patch: `Native/Browser_Reliability.patch` (OpenMausBot commit `8ddc676`), against the pinned source `551b3a887f8fca2b2302af36e27132512177d92e`. HTML twin: `Browser_Reliability_2026-12-11.html`.

## Summary in plain words

The browser panel in Core Bot kept stopping with "Browser input stopped because the browser is not keeping up with it" and lost what you typed. The cause was on the server, not in the browser. Several times an hour the server's main thread froze for 10 seconds or more. While it was frozen, the panel queued your keys but kept only 32 of them. The next input made it give up and throw the rest away. On 11 December that threw away 262 inputs in three bursts.

Two changes fix it:

1. **The panel keeps up to 512 unsent inputs** and sends them in order once the server answers again. A real browser test froze the server for 11.2 seconds while 72 letters (216 inputs) were typed: every letter reached the page, in order, nothing dropped. The same test with the old limit of 32 failed exactly like the bug: only the first letter arrived.
2. **One cause of the freezes is gone.** To list the installed engines, the server looked for each program in every PATH folder with every Windows program extension: 600 to 700 disk checks per program, all on the main thread. It now reads each PATH folder once and reuses that for 2 seconds. A burst of lookups went from 1717 ms to 45 ms.

Not fixed yet: the same log shows freezes with other causes (see "Known limits"). The panel now rides those out, but they still delay the rest of the server.

## What happened

| Fact | Value | Source |
|---|---|---|
| Server freezes recorded | 16 between 16:39 and 18:35, each detected at 10.0 to 10.9 s | `<DATA_ROOT>\Core_Bot_Trial_Data\perf-stalls.json` |
| Inputs thrown away, `queue_halted` | 262 (85, 62 and 115 in three bursts) | `<DATA_ROOT>\Core_Bot_Trial_Data\server.log` lines 648, 662, 664 |
| Inputs refused, `queue_full` | 5 | same log, lines 647, 661, 663 |
| Old panel queue limit | 32 inputs | `src/lib/browser-stream-v1.ts` before the patch |
| One typed letter costs | 2 to 3 inputs (key down, text, key up) | panel input model |

So 32 inputs were only 11 to 16 letters: a few seconds of typing into a frozen server.

### Why the server froze

The freeze monitor profiles a frozen main thread, up to an hourly limit. Of the 16 freezes:

| Kind | Count | What was running |
|---|---|---|
| Not profiled (hourly limit reached) | 8 | unknown |
| Outside JavaScript | 5 | inside a system call, such as a disk read or a process start |
| Engine program lookup | 1 | `findCliCandidates` then `existsSync`: the PATH scan this patch removes |
| Engine status file read | 1 | `heldSnapshot` then a synchronous `read` |
| Process sampler | 1 | `sampleProcessTree` starting `powershell.exe` |

Each disk check took 40 to 90 ms on this PC, far above the usual fraction of a millisecond. The machine makes disk calls slow at times: the bot's data folder is on `V:`, a virtual disk file stored on `F:`, a USB SSD formatted exFAT. At one freeze only 946 MB of memory was free.

## The changes

### 1. Panel queue (client)

`src/lib/browser-stream-v1.ts`: `LIVE_QUEUE_LIMIT` is 512 (was 32). Nothing else changed: keys keep their order, mouse moves still merge, each numbered request still runs once on the server, and a request that fails for good still halts input.

### 2. PATH folder listing (server)

`server/env-path.ts`:

* `findCliCandidates` and `whichWin` read each PATH folder once and skip names the folder does not hold. A name it does hold is still confirmed with a stat, so a file deleted since the read is never returned.
* A listing is kept for 2 seconds on a monotonic clock, so a clock set back cannot keep it alive. Every flow that installs a program already calls `resetPathCache`, which also clears the listings.
* The age limit is on purpose: exFAT does not update a folder's modified time when a file is added.
* A folder that cannot be listed falls back to one stat per name. A missing folder lists as empty.
* Names are compared case folded and Unicode normalized on every platform, as Windows and macOS match file names. On a case sensitive disk the stat decides.

### Speed

| Measurement | Before | After |
|---|---|---|
| Burst of engine lookups, cold | 1717 ms | 45 ms |
| Same burst, warm | 1717 ms | 6.9 ms |
| Disk checks for one lookup (61 PATH folders, 11 extensions) | 671 | 61 folder reads, shared for 2 s |
| `whichWin("node.exe")`, run for every npm `.cmd` engine start | 253 checks | shares the same folder reads |
| A program name on no PATH folder | 732 checks, 47 ms | shares the same folder reads |

## Proof

| Check | Result |
|---|---|
| Real browser test (agent-browser 0.36.0-omb.1, Chrome 159, fixture server frozen with `NtSuspendProcess` for 11 s while 72 letters were typed) | Passed in 21.7 s. 216 inputs queued during the freeze, slowest request 11 192 ms, every letter on the page in order, no drop from the panel or the server |
| Same test with the old limit of 32 (control) | Failed as the bug does: the page received `a` instead of the 72 letters |
| `server/env-path.test.ts` | 35 passed, 18 skipped (POSIX only cases on Windows) |
| Queue, control, CLI probe, harness registry suites | 192 passed, 27 skipped |
| Independent review (Claude code reviewer agent), 10 files | Approve, nothing critical or high; 230 passed, 97 skipped. Its medium finding (the same scan in `whichWin`) and the low findings on clock, case and comments are fixed here |
| Typecheck | client clean; server clean for changed files (8 tar errors come from the shared `node_modules`, not this patch) |

Run the browser test:

```powershell
$env:OMB_AGENT_BROWSER_PATH = '<tools>\agent-browser\0.36.0-omb.1\agent-browser.exe'
$env:AGENT_BROWSER_EXECUTABLE_PATH = '<chrome-159>\chrome.exe'
node_modules\.bin\vitest.cmd run scripts/testing/browser-input.e2e.test.ts -t "server freeze"
```

## Security

No new exposure. The client limit is not a trust boundary: the server still caps each request (64 events, 32 KB) and each viewer (32 pending actions), runs each numbered request once, and checks that the person holds the browser before each batch. The PATH change reads only names in folders already on PATH and runs nothing it finds.

## Known limits and next steps

1. **Other freezes remain.** The process sampler starts `powershell.exe` on every check, and one process start froze the thread for 10.8 s. Reading the process table natively, or off the main thread, would remove it. The 5 freezes outside JavaScript point at slow disk calls.
2. **Move the bot's data off the USB drive.** An internal NVMe drive formatted NTFS avoids the slow disk calls. `C:` has only 11.6 GB free on this PC, so that needs space first.
3. **Old typing is replayed.** After a long freeze the queued keys still go to the page. If Enter changed the page, later keys land on the new page. The server still refuses input while the bot holds the browser. A time limit on queued clicks is a possible later change.

## Where it is applied

* `Native/Apply_Security_Overrides.py` applies every patch in `NATIVE_PATCHES` (`Tar_8_Migration.patch`, then `Browser_Reliability.patch`) to each new checkout, so a new setup such as the laptop gets the fix. Setup was failing there before this change: a Windows checkout turns `.patch` files into CRLF and `git apply` refused them. `.gitattributes` now keeps patches LF and the patch step normalizes line endings.
* The running instance on the host: applied to `OpenMausBot_Source` at 20:45; the rebuild and restart run in the host Bridge session.
