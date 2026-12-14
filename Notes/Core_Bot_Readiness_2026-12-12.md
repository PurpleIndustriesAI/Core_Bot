# Core Bot readiness, 12 December 2026: logins, GitHub CLI, Basalt tools, native execution

HTML twin: `Core_Bot_Readiness_2026-12-12.html`. Checked on the host between 01:55 and 02:30 against the owner's "Core Bot Production Readiness Repair" brief. Earlier work: `Core_Bot_Live_Failures_2026-12-11.md`.

## Summary in plain words

* **"Connect your mailbox" did not fail by accident: it was the wrong card.** The owner wanted to sign in to GitHub with a Google account in Docket's browser. At 01:40 Docket opened the mailbox card (the tool `request_credential` with `credential_id: email`) and wrote its own text on it, asking for "the Google email and password you use to sign in to GitHub". That card gives a bot access to a mailbox. For Gmail it needs an app password, not the normal Google password, and it says so on the card. Even if it had connected, it would have given Docket the mail, not a GitHub sign in. No connect request reached the server (nothing in `server.log`), so the typed password was never sent.
* **Fixed in Core Bot and live in the desktop app since 02:46:** the tool description bots read now says the mailbox card is "never a site login (use request_sign_in)". The sign in card already lets the owner sign in on the page or save the site's login in Core Bot's vault ("Save a login"), which `fill_login` then uses without the bot seeing it. Commit 377b72a, in `Native/Browser_Reliability.patch`, merged into dev (3e2d749).
* **GitHub CLI works, through the owner's keyring and through Basalt.** `gh` 2.103.2 is installed, PurpleIndustriesAI is the active account, and its token is in the Windows keyring, not a plain file. At 02:06 a Basalt bot ran `gh` through an owner configured tool server (`github-cli`, limited to Docket) and listed the private repositories. Another session wrote that tool server; it was not this one.
* **Basalt already runs real tools.** Through Core Bot's OpenAI compatible engine, qwen4 bots made 45 tool calls; 36 returned results (browser 24 of 30, Core Bot tools 7 of 10, GitHub CLI 5 of 5). The "text only" limit in the docs applies to the other route, `Native/Basalt_ACP.py`, which is also the route still failing over RAC.
* **"This computer is unavailable" is a permission gate, not a missing native host.** Core Bot answers that the owner must choose This computer under "Where <bot> works" on the bot's screen. Since 02:02 Core Bot runs as the Electron desktop app (`Core Bot.exe`, with its computer use driver) instead of the Brave window; another session started it.
* **Not done in this session:** Google OAuth (the session "Core bot browser reliability" is building Core Connect for it), Core VM, Auth Sentinel registration, the connection dashboard, the installer and most of the 25 acceptance tests. The status table below marks each one.

## What happened in Docket's thread (local time, 12 Dec)

| Time | Event | Source |
|---|---|---|
| 01:35:48 | the owner restarted Docket's browser from the Browser panel | `events/3157fcff...ndjson` |
| 01:35:59 | Docket opens `https://github.com/login` | same |
| 01:36:03 | Docket calls `request_sign_in`: "tap Continue with Google, then enter the email and password yourself". The right tool | same |
| 01:40:16 | asked for "a form I can type in", Docket calls `request_credential` with `credential_id: email` and its own GitHub text. The wrong tool | same |
| 01:41:08 | `fill_login` on the GitHub profile page: "No login fields found on github.com" | same |
| 01:41:11 to 01:41:19 | browser tools paused because the owner held control; the turn ends on a tool error | same |
| 01:42:08, 01:47:57 | Docket declines to press Connect for the owner (correct: a password submit is the owner's) | same |
| 01:50:57 | last line of the launcher's `server.log` | `<DATA_ROOT>\Core_Bot_Trial_Data\server.log` |
| 02:02:36 | Core Bot restarts as the Electron app from `<build drive>\Build\Core_Bot_Windows_Host_20261212_verified` | process start times |
| 02:06 | a Basalt bot runs `gh` version, account and repository list | `events/60f14e3d...ndjson` |

No mailbox, IMAP or vault line appears in `server.log` for that period.

## Logins: which tool is for what

| Need | Core Bot tool | Where the secret goes |
|---|---|---|
| Sign in to a website, the owner types | `request_sign_in` (card in the app; the owner takes control of the bot's browser) | into the page only; the sign in stays in the bot's browser profile on disk (`<DATA_ROOT>\Core_Bot_Trial_Data\agent-browser-profiles\`) |
| Keep a website login for later | "Save a login" on the sign in card, or Settings → Vault | Core Bot's vault; `fill_login` types it (and a 2FA code from a saved setup key) without the bot seeing it |
| Give a bot a mailbox | `request_credential` with `email` | vault; Gmail, Apple and Yahoo need an app password (`server/email/discover.ts`) |
| GitHub repository work | `github-cli` tool server running the installed `gh` | the owner's keyring; the tool server removes `GH_TOKEN`, `GITHUB_TOKEN` and similar from its environment |

## GitHub CLI, checked live

| Check | Result |
|---|---|
| `Get-Command gh` | `C:\Program Files\GitHub CLI\gh.exe` |
| `gh --version` | 2.103.2 (2026-10-23) |
| `gh auth status` | PurpleIndustriesAI active, keyring, scopes `gist`, `read:org`, `repo`, `workflow` |
| `gh api user --jq .login` | PurpleIndustriesAI |
| through a Basalt bot at 02:06 | `gh_version`, `gh_account` (PurpleIndustriesAI) and `gh_repositories` (private repositories) all returned results |

The tool server (`%LOCALAPPDATA%\Programs\CoreBotNativeTools\github_cli_mcp.py`, enabled for Docket only in `config.json`) offers three read operations with fixed arguments. Wider GitHub work (pull requests, pushes) is not exposed to bots yet.

## Basalt tool calls, live

| Group | Returned a result | Failed | What failed |
|---|---|---|---|
| browser | 24 | 6 | clicks and waits while the owner held control, a page the browser restart closed |
| Core Bot tools | 7 | 3 | `select_computer` for This computer (permission gate), `fill_login` on a page with no login fields |
| GitHub CLI | 5 | 0 | |

Prompt caching holds on long turns: the 01:16 turn read 1,018,418 input tokens, 956,513 of them from Basalt's cache (94%).

## Change

| Commit | Change |
|---|---|
| 377b72a | `server/drivers/agents-catalog.ts`: the `email` entry of `request_credential` reads "any mailbox, never a site login (use request_sign_in)". New test `agents-catalog-logins.test.ts`. Goldens regenerated on purpose; every profile stays inside its size budget (the first wording did not, by 5 to 73 bytes, so it was shortened). |

A rule in the server that refuses the mailbox card when the bot's text mentions a sign in was considered and dropped: it would also refuse real mailbox requests worded "the password you sign in with".

## Verification

* In the shared source and in the OpenMausBot worktree: 207 tests pass in the catalog, tool call, mailbox and setup files; the size budget and pinned goldens hold. Server type check clean.
* `server/drivers/claude-catalog.test.ts` "loads extras when the instance is created" fails with and without this change.
* Merged into dev as 3e2d749. `Basalt_Context_Refusal.patch` on dev is the hardened version of afe1a91 (the one running live), so `Browser_Reliability.patch` dropped afe1a91 and holds 8ddc676, a327956 and 377b72a. `NATIVE_PATCHES` applies tar 8, both Basalt patches, then the browser patch; all four apply in that order on 551b3a8, and every patched file matches the live tree apart from the Core Bot rename.
* Core_Bot Python tests on the merged tree: 208 passed, 5 failed; the same 5 fail on dev alone (three Basalt connection tests, two needing Windows symlink rights).
* **Live since 02:46:** Core Bot stopped at about 02:29 (the 02:02 Electron host closed with no error). At 02:44 it was started again as the branded desktop app `<build drive>\Build\Core_Bot_Windows_Host_Branded_20261212\Core Bot.exe`, whose `resources\server` (built 02:23) contains this change. A fresh server build from the shared source at 02:49 is identical to it, file for file. The launcher's `CoreBotRuntime` is still the 00:33 build without it, which matters only if Core Bot is started from the Start Menu launcher instead of the desktop app.

## Brief status

| Brief item | State | Evidence or owner |
|---|---|---|
| 2 Mailbox card and credential persistence | cause found, fix live in the running build | no bot turn has exercised it yet |
| 2 GitHub request must not collect Gmail | fix live in the running build | 377b72a, desktop app since 02:46 |
| 3 GitHub CLI preferred, keyring, PurpleIndustriesAI | verified live (read operations) | table above |
| 4 Google OAuth with PKCE | not done here | session "Core bot browser reliability" is building Core Connect to replace Composio |
| 5 Vault | inspected only | Settings → Vault, 1Password and Bitwarden references, TOTP keys |
| 6 Browser profile persistence | profiles on disk, not restart tested | `agent-browser-profiles` |
| 7 This computer unavailable | cause found: per bot permission | `select_computer` answer at 01:23 |
| 8 Basalt structured tools | verified live on the OpenAI compatible route | 36 results |
| 8 Basalt ACP route | still text only and failing over RAC | earlier notes |
| 9 Core VM | not started | |
| 10 Context fit, upload deadline | verified live | `Core_Bot_Live_Failures_2026-12-11.md` |
| 11 Connection dashboard | not started | |
| 12 Auth Sentinel registration | not started | |
| 13 Acceptance tests 1, 4, 5, 7, 8, 23 | live evidence | app running, Basalt turns, tool results, gh, cache |
| 13 the other 19 acceptance tests | not run | |

## Follow ups

* Check a bot asked for "a form for my GitHub login" opens the sign in card.
* Decide whether the Electron app (since 02:02) or the Brave window launcher is the supported way to run Core Bot; a launcher restart replaces the Electron app.
* The remaining brief items above need their own work, each with live checks.
