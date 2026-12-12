# Core Bot model menu: every connected engine, and the Basalt icon

11 December 2026 · Core_Bot branch `engine-listing-basalt-icon` · patch `Native/Engine_Listing.patch`
(OpenMausBot commit `9eae1e3` on branch `core-bot-engine-listing`) against pinned upstream `551b3a8`.

## Summary

**Why Antigravity, Kimi and Basalt were missing.** The row of engine pills at the top of the model menu lists only
engines that report remaining usage. Core Bot reads usage for Claude, Codex and OpenCode only. Antigravity, Kimi and
Basalt were installed, signed in and offering models, but they report no usage, so they never got a pill. The engine
list lower in the menu already had them, but while a bot is working the menu shows only the pills and the Effort row,
which is exactly what the screenshot showed.

**The fix.** The pills now list every connected engine: the engines that report usage first, then the others, each
with its own mark, labelled "usage not reported". Picking one shows "Kimi doesn't report remaining usage, so there is no
limit to show here." An engine counts as connected when it is available, its sign in is not refused, and it offers at
least one model. Engines that are not installed, signed out or without models stay out.

**The Basalt icon.** No icon file existed anywhere on this PC, so the mark was drawn from the reference picture: a dark
rounded square with seven hexagons, the centre one orange. It is a new `basalt` icon preset, and the Basalt fleet entry
names it, so a fresh setup shows it everywhere engine icons appear. The live install already showed the same picture as a
64 px PNG (set at 21:15 from a Core Bot chat), and it is now also on **Basalt via RAC**.

**What works now (real checks through the running Core Bot):**

| Engine | In the pills after the fix | Live check | Result |
| --- | --- | --- | --- |
| Google Gemini (Antigravity) | yes | 9 s | OK |
| Kimi | yes | 9 s | refused by Kimi: the subscription has no Kimi Code access (HTTP 403) |
| Basalt via RAC (`qwen4-35b-a3b`) | yes, honeycomb icon | 1 s | OK |
| Basalt Qwen Local (`coreBotBasalt`) | no, it is unavailable | 24 s, earlier | "Basalt is unavailable over RAC"; now "needs its command" |

**Owner actions.** Kimi needs a plan that includes Kimi Code, or a sign in with an account that has it; no code change
can fix that. For Basalt, choose **Basalt via RAC**. Basalt Qwen Local is broken two ways (below): restart the laptop's
"Remote Access Core (Host) AI Relay" task so the relay binds to the laptop's current address, and the entry still needs
its command back (follow up 1). Long threads on Basalt via RAC overflow the laptop's 32768 token window; a 65536 window
with `--fit-max-tokens` in the laptop's Basalt start command gives Core Bot's agent prompt (about 30K tokens with tools)
real room.

## Findings

### The pills listed only usage reporters

* `/api/limit-resets` returned three engines: claude 90 %, codex 58 %, opencodeGo 60 % (21:57). Earlier the same three.
* `/api/instances`: kimi available, signed in, 6 models; antigravity available, signed in, 8 models; Basalt via RAC
  available, signed in, 1 model `qwen4-35b-a3b`; FreeChain API available, 1 model.
* `UsageOverview` built its pills from limit rows plus three "usage elsewhere" accounts (ChatGPT plan, Grok Build,
  SuperGrok), so an engine with no limit row and no elsewhere page could never appear.
* The new rules applied to the live answers give, in order: Claude, Codex, OpenCode, Kimi, Antigravity, Basalt via RAC,
  FreeChain API.

### Basalt Qwen Local lost its command, and its route is down

* Its entry was first saved to `config.json` at 21:15, when its icon was set, with only `driver`, `displayName` and
  `icon`. `persistableInstanceConfigs` (server/config.ts) keeps `config` only for entries already saved; a fleet
  addition gets `config.cli` from `CORE_BOT_BASALT_ACP_COMMAND` when the server loads, so the first save dropped it. A
  saved entry also wins over the fleet addition from then on.
* The Start Menu launcher does not set `CORE_BOT_BASALT_ACP_COMMAND`; `Native/Launch.py` does. After the 21:28 restart
  the engine reports "a custom ACP engine needs its command".
* Before that, its check failed after 24 s with "Basalt is unavailable over RAC". The adapter calls the RAC client
  connector on 127.0.0.1:18080, which forwards to the laptop's AI relay on TCP 18443. From this PC that port gets no
  answer (8 s timeout) while the laptop's streaming ports answer, so the connector returns 502 "Host is not reachable"
  and the adapter reports Basalt unavailable (`Basalt_ACP.py` line 139).
* Likely cause, found by the Basalt over RAC session: the relay installer binds the relay to the laptop's wireless address
  at install time and scopes its firewall rule to that interface and network profile, and the laptop's address changed
  today. To check on the laptop: `Get-NetTCPConnection -State Listen -LocalPort 8080,18443`,
  `Get-ScheduledTask -TaskName 'Remote Access Core (Host) AI Relay' | Get-ScheduledTaskInfo`, `Get-NetConnectionProfile`.
  To fix: restart that task, or rerun the installer plan with `-AddFirewallRule` for the current interface and profile.
  Agents cannot reach the laptop (its SSH port is closed).
* Basalt via RAC is an OpenAI compatible engine that goes through the RAC Bridge loopback listener instead. It answered
  the check in 1 s.
* A long thread switched to Basalt via RAC failed at 21:44 with HTTP 400: prompt 34304 tokens plus 3056 max tokens is over
  the 32768 window (91 history messages and 20 tools). Core Bot's driver shrinks and resends a refused request only for
  the refusals `server/drivers/chat-size-limit.ts` recognizes, and Basalt's wording is not one of them. The Basalt over RAC
  session is fixing that in its own worktree.

### Kimi refuses this account

* Core Bot's own Kimi CLI (2.5.2) and the user install (2.7.2) share one sign in. Direct `kimi -p` runs with
  `kimi-code/kimi-for-coding` and `kimi-code/k3` both fail; the session log shows `provider.auth_error` HTTP 403:
  "Your current subscription does not have access to Kimi Code right now." `kimi doctor` reports the setup itself fine.
* Core Bot's status check for Kimi keeps reporting "no clear answer", so the engine still shows as available.

## The change

| File | What changed |
| --- | --- |
| `src/lib/usage-engines.ts` (new) | Which engines the pills list, in which order, and when the strip shows at all |
| `src/components/EngineUsage.tsx` | Pills and reason line for engines that report no usage, using the engine's own mark |
| `src/components/ProviderIcons.tsx` | `BasaltMark` SVG and the `basalt` preset case |
| `shared/provider-icon.ts` | `basalt` preset, its label, and the `basalt` provider id |
| `src/locales/en.json` | "usage not reported" and the reason sentence |
| `src/lib/usage-engines.test.ts` (new), `src/components/ModelPicker.usage.test.ts` | Listing rules and the menu, including a busy bot |
| Core_Bot `Native/Engine_Listing.patch` | The commit above as a patch, listed third in `NATIVE_PATCHES` |
| Core_Bot `Native/Prepare.py` | The Basalt fleet entry names `icon: { kind: "preset", preset: "basalt" }` |
| Core_Bot `Tests/test_native_patches.py` | The fleet icon must come from a listed, shipped patch |

## Tests

* Vitest, 12 related files (listing rules, model menu, busy menu, icon presets, marks, limits): 234 tests, all pass.
* `tsc -b`: clean. `tsc -p tsconfig.server.json` reports errors only in tar typed files this change does not touch
  (`server/browser-evidence.test.ts`, `server/workspace-backup*.ts`): the shared `node_modules` has tar 8 while this
  worktree is plain upstream without `Tar_8_Migration.patch`.
* oxlint on the changed files: clean.
* Patch chain on `551b3a8`: `Tar_8_Migration`, `Browser_Reliability`, `Engine_Listing` apply in order.
* Core_Bot Python suite: 215 tests, 21 skipped, 5 errors that are the known Windows fixture errors (symlink privilege
  WinError 1314 and three `test_basalt_connection` fixtures). `test_stdio` failed once under suite load and passes alone.

## Deployment

* The change is applied to the live source tree (with two lines of context, since that tree's `en.json` is rebranded),
  and both Basalt fleet lines there name the icon.
* No separate swap: the served folder is one whole client bundle, and a swap from another tree could roll back other
  sessions' uncommitted client fixes. The change shipped with the coordinated rebuild from the live tree instead, and
  the trial bundle built for this check was deleted.
* Deployed 12 Dec 2026. Server bundle built 00:33 (the `basalt` preset is in its config check, `chunk-ICIN3SF7.js`),
  server restarted 00:57. Web bundle served from 01:28: `ModelPicker-ngzjL2rh.js` and `ProviderIcons-CAe9qLzm.js` carry
  the Basalt mark, `locale-en-COseCAn7.js` carries "usage not reported".
* Seen in a real browser (12 Dec, about 01:57, with the owner's yes): the browser built into the Claude app was paired as the device
  "Claude check browser" with a code from `corebot pair`, and the model menu was opened on the bot Jean. The pills read:
  OpenCode (at its limit), Claude (28 % used), Codex (54 % used), then Kimi, Google Gemini (Antigravity), Basalt via RAC
  (honeycomb), FreeChain API and Basalt Vision via RAC, each labelled "usage not reported".
* That check found a bug in this change: FreeChain API and Basalt Vision via RAC showed only an "O" and no name. They
  have no brand mark, and the letter mark that stands in for one fills whatever holds it; unboxed in a pill it took the
  whole pill (93 px of 105) and left the name 0 px. Fixed in OpenMausBot commit `10ee02f`: the pill holds every mark in
  a fixed 14 px box, as the other callers do, with a test. The fix is in the live source tree and in
  `Native/Engine_Listing.patch`; it reaches the running Core Bot with the next web build.
* Fix verified in the running app (02:5x): Core Bot now runs as the Electron host
  `Core_Bot_Windows_Host_Branded_20261212`, which serves its own `resources\ui` built from the live tree at 02:25. In it
  every pill icon is 14 px and the names show: FreeChain API 80 px, Basalt Vision via RAC 112 px, Basalt via RAC 83 px.
* New problem in that copy: a rewrite of `src/locales/en.json` in the live tree at 02:24 dropped this change's two
  entries, so the pills' labels read "limits.notReported". Both entries are back in the live tree since about 02:55, and
  `ModelPicker.usage.test.ts` passes there. A build with them is ready; it reaches the running app when the host's
  `resources\ui` is rebuilt, which is the host owner's call. The Start Menu launcher's Web folder already has it (02:53),
  with the 01:28 copy archived in `archive\Web_20261212_0128`.
* Antigravity is missing from the pills in this host because its status check times out ("failed to finish ... taken
  as its answer"), so the server reports the CLI as not installed although `agy.exe` is on PATH. The listing rule
  correctly leaves out an unavailable engine; the CLI probe work in other sessions covers the timeout.

## Follow ups

1. Keep a fleet addition's `config` when it is first saved (server/config.ts, with a test), and set
   `CORE_BOT_BASALT_ACP_COMMAND` in the Start Menu launcher, or retire Basalt Qwen Local in favour of Basalt via RAC.
2. Restart the laptop's AI relay (above), or point the Basalt ACP adapter at the RAC Bridge so it no longer depends on
   that port. Give the laptop's Basalt a 65536 window with `--fit-max-tokens` if the card's memory allows.
3. Let Kimi's status check report a plan refusal, so a refused account stops showing as available.
