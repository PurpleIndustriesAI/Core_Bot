# Core Awareness and reliability, 12 December 2026

Tracked as issue 1 in the private development repository. All times are Pacific (UTC−8).

## Summary in plain words

On 12 December Docket, running Qwen4 35B A3B on Basalt, was asked to do GitHub work. It raised a "Connect your mailbox" card that read like a GitHub sign in, then spent five minutes in line for the desktop to look for a shell it did not have. Neither happened because the model was weak: Core Bot never told it which tools it really had, which tool to use for which job, or who held the desktop and why.

This change gives every bot turn that information from the running app itself (Core Awareness), keeps a task record that only tool results can move (the task ledger), stops a bot that has gone quiet from holding the desktop while others wait (the idle lease), lets a mailbox card be raised only for mail work (a typed purpose), adds a read only GitHub file tool for the two rule repositories, and adds an owner only reliability report with a panel in Settings.

Where it stands: installed in the running app at 14:52 on 12 December. The same install fixed a separate fault: Claude turns had been failing because the host lacked its native add-on folder. The live GitHub test on Docket still waits for the owner to allow a CLI sign in.

## What failed

| Time | What happened | Evidence |
|---|---|---|
| 01:40:16 | Docket called `request_credential` with `credential_id` email for GitHub work. The card was titled "Connect your mailbox", but its description began with the bot's own words about signing in to GitHub. | message `d59406e2`, call `call_1aa706a09e304b378bd42ed8`, turn `bd099e3c` in messages.db |
| 01:50 | The github-cli tool server answered its first calls (version, account, repositories). | Auth Sentinel audit, kind `core_bot_github_cli` |
| 01:57 | "Core Bot cannot acquire its data-directory lease." A smoke run on D:, which is exFAT and has no hard links. Not a second instance; the rerun on NTFS V: passed. | launch audit, `electron/data-dir-lease.mjs:708` |
| 03:02 to 03:15 | Core Bot's own thread held the desktop seat for 13 min 37 s. After a few file calls and a PowerShell launch it sat in browser waits of 60 to 120 s and made no desktop call. | turn `d89968a5`, thread `28e38318` |
| 03:09 to 03:15 | Docket picked "This computer", then `computer_list_files` was refused four times ("1st in line"). It wanted a shell to read the rule repositories, because the GitHub tool had no file reader and the surface text said "Desktop apps, files and shell → this computer tools". It waited 315,905 ms. | turn `72f439c1`, `server/surface.ts:319` |
| 03:11 | The 01:40 mailbox card was still open, so the owner saw a stale request. Mailbox cards have no expiry. It was dismissed at 03:27:27. | screenshot, `server/host/secret-cards.ts` |
| 05:46 to 06:08 | Core Bot held the desktop seat for 22 minutes while 23 turns queued; 21 were parked after the 30 minute limit and one was stopped. | `turn.wait_*` events |

## Root causes

1. **No runtime capability registry.** The prompt described tools in general terms. Nothing said, from live state, which model and computer this turn had, which tool servers were mounted or had failed, or which tool to use for GitHub, git, files, a terminal, a VM, mail or a website.
2. **The GitHub tool could not read files.** It offered only version, account and repository list, so reading the private rules vault and the private rules repository led the model to look for a shell.
3. **A promise of a shell that did not exist.** The OpenAI compatible engine has no shell tool, yet the surface text routed "shell" to the desktop tools.
4. **The desktop seat had no heartbeat.** A turn held the seat until it ended, however long it went without using it.
5. **The mailbox card took its purpose from free text.** Nothing typed said what the card was for, and the bot's own words led the description.
6. **No durable task state.** Whether work was done lived only in the bot's text, and a restart lost everything in flight.
7. **No build identity.** Every build reported version 0.1.199 and no commit, so the running build could only be told apart by file hashes.

## What changed

| Area | Change | Files |
|---|---|---|
| Core Awareness | Two prompt sections built from runtime state. `core-routing` (stable half, so the cached prefix holds) is a routing table for GitHub, git, terminal, mail and websites, written from the tools actually mounted; it says a denial is final. `core-awareness` (volatile half) names the bot, model, engine, whether inference runs on the owner's hardware, the computer this turn, Windows limits, mounted families and servers, servers that failed and why, denials and approval mode. A per turn line in front of the message carries open owner cards (flagging any older than 6 h as stale) and the previous task's state. | `server/core-awareness.ts`, `server/index.ts`, `server/system-prompt.ts` |
| Router | `routeOperation` is deterministic: the same context always gives the same answer. GitHub goes to the github-cli tools and never needs a browser, mailbox, desktop or VM; `vm_exec` is offered only on a Linux VM and never as a Windows shell. | `server/core-awareness.ts` |
| GitHub tool | `gh_read_file` and `gh_list_dir` for two owner-allowlisted private repositories only. Strict path rules, secret like names refused, account checked on every call, token variables stripped, hidden console, files up to 1 MB read in 32 KB pages with a footer naming the next offset. Audit records the operation and repository, never paths or content. | `Runtime/github_cli_mcp.py`, `Tests/test_github_cli_mcp.py` |
| Desktop queue | Each call on the seat is the holder's heartbeat. A holder that makes no call for 3 minutes while another turn waits loses the seat and rejoins the line at the back. A person's hold is never touched. `OMB_COMPUTER_IDLE_LEASE_MS` changes the lease; 0 turns it off. Waiter start times are tracked for the panel. | `server/turn-resources.ts`, `server/index.ts` |
| Surface text | "Desktop apps and files → this computer tools; commands only in a shell of your own, never a terminal window opened on the desktop." | `server/surface.ts` |
| Mailbox card | `request_credential` takes a typed `purpose`. With `credential_id` email the server makes a card only for `purpose: mail`; `github` points to the GitHub CLI tools, `website_sign_in` to `request_sign_in`, and a missing purpose is refused with the reason. The card's own words now lead ("never a website or GitHub sign in"), and the bot's reason follows in quotes. | `server/host/secret-cards.ts`, `server/drivers/agents-catalog.ts`, `server/drivers/agents-call.ts`, `server/email/*` |
| Task ledger | One JSON file per task under the data folder, written atomically. States PENDING, READY, RUNNING, WAITING_FOR_TOOL, WAITING_FOR_OWNER, BLOCKED, VERIFYING, COMPLETED, FAILED, CANCELLED come only from runtime events and tool receipts. COMPLETED needs a successful turn with no outstanding operation and no unanswered failure. After a restart every unfinished task becomes BLOCKED with a checkpoint at its last good result. Text is redacted and capped; raw arguments and outputs are never stored. | `server/task-ledger.ts`, `server/index.ts` |
| Reliability report | `GET /api/core-awareness/reliability` (owner only): version, source commit, executable, mode, data folder, bots with model, engine, local or cloud route and computer, engine states, tool servers and which bots have them, GitHub CLI, Core Connect, Auth Sentinel and Core VM status with next steps, desktop and browser seats with idle times and waits, open owner cards with age, tasks, recent failures and the last verified completion. `GET /api/core-awareness/bots/:id` shows one bot's routes and prompt sections. | `server/routes/core-awareness.ts` |
| Panel | Settings, App: "Connection and reliability", refreshed every 15 s while visible. | `src/components/settings/ReliabilityPanel.tsx`, `src/lib/reliability.ts` |
| Install and rollback | `Native/Swap_Host_Build.ps1` swaps a host's server bundle and UI while Core Bot is closed, writes `build-stamp.json` (commit and hash) so the report shows the source commit, archives the old pair and restores it on any failure. | `Native/Swap_Host_Build.ps1` |
| Tests fixed | The Claude catalog test inherited `CLAUDE_CONFIG_DIR` from the shell. Session file ACL check now accepts OWNER RIGHTS, which Python 3.12.4 and later add to private folders. Symlink tests skip on Windows without the symlink privilege (Python and the mail attachment test). | see the change log |

## Verification

### Checked on 12 December (before any restart)

| Check | Result |
|---|---|
| New unit tests | core-awareness 17, turn-resources 17, report routes 11, task ledger 69: all pass |
| Touched upstream tests | secret cards, mail client (9), catalog wire budget, reliability library and panel (33), locales (57 pass, 3 todo), locale catalog check (19 languages, 13,702 strings): all pass |
| Type checks and lint | server `tsc` clean, client `tsc -b` clean, `oxlint --deny-warnings` clean |
| Upstream files with failures | `codex.test.ts` (4) and `chat-mcp-tools.test.ts` (3) fail **identically on the untouched base** 432e571: Codex process environment, a results folder link (needs the Windows symlink privilege) and npx start timing. None come from this change. |
| Native patch | `Core_Awareness.patch` applies cleanly to the pinned source after the rebrand; `Tests/test_native_patches.py` 4 OK; full Python suite 253 OK (24 skipped) |
| Staged build on the live source tree | applies with three hand merged hunks (catalog goldens, mail instruction lines and German text had moved on); server `tsc` clean; server bundle and web UI built; same 163 server files and UI layout as the running host |
| Staged server, headless, empty data folder, spare ports | health 200; before the review fixes the report answered 200 with GitHub CLI ok, Core Connect ok, Auth Sentinel ok, Core VM not configured, 34 engines, 50 built in tools, and a 1,048 byte routing section; after the fixes a bare loopback call gets 403 |
| GitHub tool, deployed copy, over stdio | five tools; gh 2.103.2; account PurpleIndustriesAI; the private rules repository listing 43 lines; README 7,149 characters; `_Machine_Index/rules.json` (245,771 bytes) read in 8 pages matching its blob hash; `PurpleIndustriesAI/Core_Bot` and `../x.md` refused |
| Install script | install, stamp without a byte order mark, rollback, refusal of bad input before anything moves, and full restore when a file is locked mid swap |

### Basalt prompt cache

The OpenAI compatible driver keeps the stable half of the system prompt byte identical and sends the volatile half only as a note when it changes, so the new routing table (stable) costs one cache miss per conversation after the update, and the awareness section (volatile) costs nothing on turns where it is unchanged.

Baseline before the change, from Docket's recorded turns on Basalt: 15 completed turns sent 8,083,794 prompt tokens, of which 7,275,767 (90.0%) came from the cache. Per turn the share ranged from 0% (one cold start) to 99.6%, median 88.5%. The same numbers will be read after the update.

### Installed on 12 December at 14:52 and checked live

At 14:39 Core Bot's own turn on Claude Opus 5.5 failed with "Cannot find module '@anthropic-ai/claude-agent-sdk'". The cause was not this change: the Windows host was put together by hand at 02:23 and never got `resources\duckdb\node_modules`. That is the native module tree the packaged app ships beside the server (DuckDB, resvg, the 1Password SDK, the Cursor SDK and the Claude Agent SDK). The server looks for it at `OMB_RESOURCES_PATH\duckdb`, which Electron sets. None of the four host folders built on 12 December had it. Claude turns last worked on 11 December, from the source tree's own `node_modules`.

| Step | Result |
|---|---|
| Native tree | staged with upstream's `scripts/prepare-duckdb.mjs` from the installed packages (DuckDB 1.5.6-r.1, Claude Agent SDK 0.3.321, nothing fetched), 101 MB, version checked by the script |
| Load check under the host's own runtime (Electron 43.8.13, Node 24.22.3) | Claude Agent SDK `query` is a function; DuckDB answered `select 21*2` with 42; resvg rendered; 1Password SDK loaded |
| Build | live source tree plus Core_Awareness, Folder_Lock (the branding session's UI) and the dev freeze patches Event_Path_Stall and Notification_Masking; server and UI rebuilt; freeze and ledger tests 260 pass, 2 skipped |
| Install, 14:52:01 to 14:52:35 | all 26 bots idle; host stopped by process id; server, UI and native tree swapped with `Swap_Host_Build.ps1 -Native`; old copies in `<build drive>\Build\archive\host-swap-20261212-145203`; relaunched from the Start menu launcher; server ready in 10 s |
| Build stamp | commit 11e4901, server SHA256 b6d167cb…f4f44 |
| Claude engine | the owner's next message started a `claudeAgent` turn at 22:52:49Z; it ran tool calls with no runtime error |
| Task ledger | the same turn is recorded as `T-ee3304698a`, RUNNING, "a person's request started it", with a receipt for each tool call |
| Report routes | `/api/core-awareness/reliability` answers 403 "Only the owner can read this." to a bare loopback call, as designed |
| UI | the served `index.html` matches the staged build; folder lock and reliability strings are in the bundle |

### Still to verify

* **Docket GitHub acceptance.** `corebot run` was refused: "a change from a program on this computer needs you signed in". Inside the desktop app, a program on this computer may send a message only after `corebot login`, and the owner has to press Allow in the app. That creates a paired CLI session, which needs the owner's approval. Not worked around.
* **Basalt cache share after the update.** This needs Basalt turns on the new build, so it waits for the Docket run or normal use. Baseline: 90.0% over 15 turns, 91.7% on the 11:26 turn.
* **Ledger after a restart.** Not restarted again while the owner's turn runs. Covered by the unit tests.
* **Panel in the window.** The route works. The panel was not opened in the owner's window while they were using it.

## Security review

An independent review found nothing critical. What it found and what was done:

| Level | Finding | Done |
|---|---|---|
| High | Superseded tasks stayed BLOCKED forever, so the ledger grew without bound and kept short tool previews (mail subjects, command lines) indefinitely. | Parked tasks untouched for 14 days are dropped; the cap also removes the oldest parked tasks, never an active one; mail, credential and browser tools keep a digest only; redaction gets the bot id. |
| Medium | On the owner's computer every bot's shell is a loopback caller with the admin scope, so it could read the report. | Only the desktop window or a signed in admin session may read it. Checked live: a bare loopback call gets 403. |
| Medium | The mailbox card's purpose is declared by the bot, so it guides the model but is not a security boundary. | Stated here; the card still says it is never a sign in, and the owner still types the password. |
| Medium | The install script moved folders before checking inputs and outside its rollback guard. | Inputs checked first; both moves inside the guard; a headless server from the host folder also blocks it. |
| Low | Probe address filter matched prefixes (`10.example.com`), followed redirects and read unbounded bodies; audit fields went into the report unclipped; a malformed bot id threw. | Literal IP ranges only, no redirects, 64 KB cap, clipped fields, 400 for a bad id. |
| Low | The idle lease kept counting while a person held the computer. | The clock pauses while a person holds it. |
| Low | Tool server error text reached the prompt unredacted. | Redacted with the bot id. |
| Note | `github_cli_mcp.py` was judged sound (exact repository allowlist, strict paths, no argument injection, token variables stripped, account checked each call). `gh_repositories` still lists up to 10 repository names. | Left as is. |

## Rollback

* GitHub tool: the previous server is in `%LOCALAPPDATA%\Programs\CoreBotNativeTools\archive\github_cli_mcp.20261212-070316.py`; copy it back over `github_cli_mcp.py`.
* App build: close Core Bot, run `Native\Swap_Host_Build.ps1 -HostDir <host> -Rollback <archive folder>` (the folder the install printed, under `<build drive>\Build\archive`), start Core Bot from the Start menu. The 14:52 install's archive is `<build drive>\Build\archive\host-swap-20261212-145203`. Rolling back to it also removes `resources\duckdb`, which brings the Claude module error back. To keep Claude working, copy `resources\duckdb` back in afterwards.
* Source: drop `Core_Awareness.patch` from `NATIVE_PATCHES`.
* Idle lease only: set `OMB_COMPUTER_IDLE_LEASE_MS=0`.

## Not done, and why

* **Core VM**: no Core VM is provisioned on the laptop and Command Core has no Core VM app yet. The report shows it as not configured with the next step. GitHub and local work do not depend on it.
* **Command Core dashboard**: the report is an HTTP endpoint Command Core can read, but no Command Core page was built.
* **Translations**: the panel's 85 strings are English only in 18 language packs (a declared exception in `settings-words.test.ts`). German has the two new server lines.
* **Room turns** are not yet tracked by the task ledger; direct turns are.
* **Launcher**: see the launch audit below. Shortcut changes need the owner's approval.

## Launch audit

The canonical start is the Start menu `Core Bot.lnk`, which runs `Start_Menu_Launcher\Core_Bot_Launcher.pyw --desktop` with pythonw. It reads `Native_Windows_Host.json` (the host executable and profile folder) and starts `Core Bot.exe` with its own profile, `OMB_DATA_DIR`, desktop port 5199 and webhook port 8800. One instance per profile is enforced by Electron's single instance lock and the data folder lease.

| Finding | Risk | Proposed fix (needs the owner's approval) |
|---|---|---|
| `Programs\Electron.lnk` was retargeted to `Core Bot.exe` at 02:48:56 by an unknown writer, and the upstream protocol handler also starts it, both without the profile or data folder. | A second, empty Core Bot on `%APPDATA%\Core Bot` and port 8799. | Delete or retarget `Electron.lnk`; register `openmausbot` through the launcher. |
| The 01:57 "cannot acquire its data-directory lease" dialog. | None in normal use: a smoke run on exFAT D:, which has no hard links. | Keep smoke runs on NTFS. |
| Brave app shortcuts only open port 5199; `Core Bot Sign In.lnk` does nothing in native mode. | Confusion. | Retire them. |
| Every build reports version 0.1.199 with no commit. | The running build can only be told apart by file hashes. | Fixed by the build stamp. |
| Rollback host: `<build drive>\Build\Core_Bot_Windows_Host_20261212_verified` (server 01B079840207, 00:33). The updater fails hourly because `app-update.yml` is missing. | | Point `Native_Windows_Host.json` at it to roll back the whole host. |
