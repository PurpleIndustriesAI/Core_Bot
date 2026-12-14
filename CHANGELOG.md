# Change log

## Unreleased

Public repository privacy and security clean up. History before this commit still contains the details removed here.

* Public naming and privacy pass: "local first" wording is gone from the README and release notes, the upstream project is referred to generically ("the pinned upstream source") across `README.md`, `AGENTS.md`, `Docs/`, `Notes/` and `INDEX.html`, and the owner's private repository names no longer appear in prose. `Runtime/github_cli_mcp.py` and `Tests/test_github_cli_mcp.py` are removed from the public tree (the owner scoped GitHub reader stays in the owner's private deployment), `Native/Prepare.py` no longer copies it, and `Docs/windows-host-and-github.md` drops its install instructions. `Native/OpenMausBot.patch` is renamed `Native/Instance_Fleets.patch`, `Config/OpenMausBot_Engines.json` is renamed `Config/Upstream_Engines.json`, `Config/Command_Core_MCP.json` is renamed `Config/Host_MCP.json`, and the default prepared source folder is `Upstream_Source`. Legal attribution stays in `THIRD_PARTY_NOTICES.md` and the README license paragraph; functional references inside `Native/*.patch` and the `Native/Prepare.py` upstream pins stay, because the patches must apply to the upstream source unchanged.
* Privacy clean up for the public repository: device models, a host name, a drive label and local drive paths are replaced by generic words or placeholders (`<DATA_ROOT>`, `<BUILD_ROOT>`, `<STAGE_ROOT>`) in `Notes/`, `Docs/`, `Bridge/`, `Native/Swap_Host_Build.ps1` and two patch comments. `Native/Swap_Host_Build.ps1` now defaults `-ArchiveRoot` to an `archive` folder beside the host folder. `Bridge/chatgpt_bridge_responder.py` has no built in drive label: set `CORE_BOT_BRIDGE_DRIVE_LABEL` (letters, digits, space, dot, underscore, hyphen) or pass `--root`.
* `Native/Basalt_Vision_Relay.py` now refuses a request whose Host header does not name the loopback server (blocks DNS rebinding), any request that carries an Origin header (a web page), and a POST that is not `application/json`. It allows 8 requests at once, drops a client that stalls for 60 seconds, answers a garbled Content-Length with 400, does not follow upstream redirects (the Authorization header never leaves for another address, the redirect becomes a 502), ignores proxy settings in the environment, accepts only an `http` or `https` upstream, and caps decoded images at 50 million pixels so one small file cannot allocate gigabytes.
* `Native/Deliver_Remote_Basalt_Key.py` creates the key file empty, sets its owner only ACL, and only then writes the key, so the key is never on disk with inherited access. A failed ACL step leaves no file behind. `end` (in `Runtime/basalt_remote.py`) now also removes `session.key.tmp` and `session.json.tmp`.
* `Bridge/chatgpt_bridge_responder.py` rejects every message from the RAC link unless `--expect-fp` names the expected sender. Before, leaving it out accepted any paired sender. Messages stay data only.
* Tests: `Tests/test_public_privacy.py` fails when a private name, device model, personal path or real looking email address appears in a text file, `Tests/test_basalt_vision_relay_http.py` runs the relay against a stub upstream, `Tests/test_key_and_bridge_hardening.py` and `Tests/test_bridge_drive_label.py` cover the key file, session end and responder, and `Tests/test_swap_host_build.py` covers the default archive root. 287 Python tests, 264 pass and 23 skipped on Windows with Python 3.12; the 23 Node logic tests pass.

## 0.6.0 (2026-12-12)

First public pre release. It collects everything since 0.5.5: 34 commits across 11 and 12 December 2026. The sections below group the changes by area and say what changed, where, and how it was checked. Dated notes with the full evidence are in `Notes/`, and a plain language summary is in `Docs/release-notes-0.6.0.html`.

This is a development release. The release gates listed in `README.md` (full upstream acceptance, Auth Sentinel registration, live ChatGPT Classic transport, paired Remote Access Core sharing, signed installers) are not claimed.

### No Cloud, and the open source desktop

* Core Bot sells no upstream Cloud. `Native/Prepare.py` makes upstream's `cloudOffersAllowed()` answer `false` (`CLOUD_OFFERS_OLD` / `CLOUD_OFFERS_NEW` in the `DESKTOP_MAIN` transform). That one switch gates the "Get Core Bot updates?" email sign up, the Cloud offer popup, the What's new plan slides, Add a Cloud in the app menu and the Cloud checkout. `Tests/test_core_bot_no_cloud.py`.
* Core Bot runs upstream's open source desktop: `Native/Prepare.py` stops main passing `--omb-company-desktop=1` to its pages (`COMPANY_DESKTOP_OLD` / `COMPANY_DESKTOP_NEW`, all 3 places). That flag handed every page the upstream Cloud bridges: Cloud account, Plan and billing, Cloud backups, organization, send to Cloud and places together. Settings no longer shows "Your account: Not signed in" or "Plan & billing".
* The server reports Promotional messages as off until the owner turns them on. The page read the setting from the server, which treated an unset value as on, so the Cloud offer still showed. `server/index.ts` is now pinned and patched the same way as the page.
* `Native/Launch.py` sets `OMB_DISABLE_ANNOUNCEMENTS=1` beside the other privacy switches.
* Windows host branding: the host is staged as Core Bot with the black face pentagon icon and the Pentagon body option. `Native/Prepare.py` names Core Bot on the startup screen, the window title, the sharing tray tooltip and the screen lease message. Every patched upstream file stays pinned by blob id. Artwork and its generator are in `Native/Branding/`. This replaces the earlier launcher artwork taken from upstream.
* Add `Native/Provider_Presentation.patch`: show FreeChain artwork and list the Basalt Vision methods in Devices (`ProviderIcons.tsx`, `EngineUsage.tsx`, `DevicesPage.tsx`, `src/lib/usage-engines.ts`, `src/lib/basalt-vision.ts`, with tests). The local relay models stay available while the vision methods move to their device settings. It is applied after `Engine_Listing.patch` and before `Core_Awareness.patch`.
* Add `Native/Pentagon_Body.patch`: a Pentagon shape in the mascot body picker (`scripts/mascot-bodies/builders.ts`, the phone protocol mascot and object bodies). `Native/Prepare.py` applies it after staging the language packs.

### Security

* Add `Native/Folder_Lock.patch`: Settings, Privacy and security, Security, "Lock Core Bot's folders to this Windows account". When on, the workspace, window profile and (packaged) program folder keep only this account, SYSTEM and Administrators; off resets each folder to its inherited access. icacls runs hidden with a fixed argument list and no shell, only from this computer's own page and a real click; drive roots, the home folder and Windows are refused. Each folder's real state shows under the switch. `Tests/test_folder_lock_patch.py`, plus 8 node tests inside the patch.
* `Native/Folder_Lock.patch` keeps the app's wording and translation checks green: the 11 folder lock strings are translated into all 18 language packs with their `source-hashes.json` entries, the English copy says "data" instead of "workspace" (`words.test.ts`), and `shared/settings-places.ts` is regenerated for the Privacy and security page. Against the same tree without the patch it adds no vitest failure and fixes two that were already failing (`settings-places.test.ts`, `SettingsModal.keys.dom.test.ts`). `Tests/test_folder_lock_patch.py` checks all three.
* Add `Native/Event_Path_Stall.patch` (upstream 8201e1c). It removes a 10 s main thread freeze: assignment progress, which runs for every runtime event, now reads only the event thread's open rows through the existing index, and secret masking keeps one frozen value list per bot until the Vault changes, retrying an unreadable Vault file at most once a second.
* Add `Native/Notification_Masking.patch` (upstream d6b4892). Saved values are masked in every notification before it is kept, put in an inbox or sent to a screen or phone, and before any preview cut. A fixture run had found a saved value in the stored "finished" notification. Both patches go at the end of `NATIVE_PATCHES` and touch no file another patch on the list touches. Details and measurements: `Notes/Event_Path_Stall_2026-12-12`.
* Security review of the Core Awareness change (no critical findings): the task ledger drops parked tasks after 14 days and keeps no text from mail, credential or browser tools; the reliability report is readable only from the desktop window or a signed in admin session, not by a bot's shell; probes accept literal loopback and private addresses only.
* `Native/Browser_Reliability.patch` ends at upstream 377b72a. It makes the mailbox card (`request_credential` with `email`) say it is never a site login and send bots to `request_sign_in`, after a bot used it to collect a Google password for a GitHub sign in.
* Add `Notes/Folder_Lock_and_No_Cloud_2026-12-12` (Markdown and HTML): why the email dialog survived the promotions fix, how the lock works, verification, live state, limits and rollback.

### Core Awareness

* Add `Native/Core_Awareness.patch`. Every bot turn gets two sections built from the running app: a tool routing table (GitHub to the `github-cli` tools, never a browser, mailbox, desktop or VM; `vm_exec` only on a Linux VM, never a Windows shell; a denial is final) in the stable half of the prompt, and this turn's facts (model, engine, whether inference runs on the owner's hardware, computer, mounted and failed tool servers, denials) in the volatile half. A line in front of each message names open owner cards, flags any older than 6 h as stale, and gives the previous task's state.
* Add a persistent task ledger (`server/task-ledger.ts` in the patch). Task states come only from runtime events and tool receipts, never from a bot's text; a restart turns unfinished tasks into BLOCKED with a checkpoint at the last good result.
* The shared desktop seat gets a heartbeat: a bot turn that makes no desktop call for 3 minutes while another waits loses the seat and rejoins the line at the back. A person's hold is never touched. `OMB_COMPUTER_IDLE_LEASE_MS` changes it; 0 turns it off.
* `request_credential` takes a typed `purpose`. A mailbox card is made only for `purpose: mail`; GitHub and website purposes are refused with the right tool to use. The card's own description now leads, with the bot's reason quoted after it.
* The local computer surface text no longer promises a desktop shell: commands run only in a shell of the bot's own.
* Add an owner only reliability report (`GET /api/core-awareness/reliability`) and a Connection and reliability panel in Settings, App: version, source commit, engines, tool servers, GitHub CLI, Core Connect, Auth Sentinel and Core VM status, desktop seats and waits, open owner cards, tasks and recent failures.
* `Runtime/github_cli_mcp.py` is now under version control and gains `gh_read_file` and `gh_list_dir`. They read only two owner-allowlisted private repositories: strict paths, secret like names refused, account checked on each call, 1 MB files in 32 KB pages, audit without paths or content. `Tests/test_github_cli_mcp.py`.
* Add `Notes/Core_Awareness_2026-12-12` (Markdown and HTML): root cause, changes, verification, security review, launch audit and rollback.

### Windows host install and rollback

* Add `Native/Swap_Host_Build.ps1`: installs a built server bundle and UI into a Windows host while Core Bot is closed, writes `build-stamp.json` so the reliability report shows the source commit, archives the old pair and restores it on any failure; `-Rollback` puts an archived pair back.
* Fix: the Windows host never had `resources\duckdb\node_modules`, the native module tree the packaged app ships (DuckDB, resvg, the 1Password SDK, the Cursor SDK and the Claude Agent SDK). Every Claude turn failed with "Cannot find module '@anthropic-ai/claude-agent-sdk'" and the Data engine could not load DuckDB. `Native/Swap_Host_Build.ps1 -Native` now installs the tree that upstream's `scripts/prepare-duckdb.mjs` stages (pinned versions checked, nothing fetched), and `-Rollback` restores or removes it with the rest. `Tests/test_swap_host_build.py`. Installed on 12 December 2026 at 14:52; a Claude Opus 5.5 turn ran clean right after.
* Add `Native/Stage_Windows_Host.py` for staging the Windows host.
* Reuse the registered Core Bot workspace window on Windows and keep the current page when launched again. Windows and Basalt verification are in `Docs/windows-launch-and-basalt.md`. Launches are serialized and the open page is preserved; explicit pairing stays available.
* Give the running Core Bot window its own taskbar identity by installing the served web app (`manifest.webmanifest`) into the paired Brave profile and launching it with `--app-id` from the desktop launcher. See `Notes/Web_App_Window_Icon.md`.
* Restore the pinned Core Bot launcher artwork for Windows shortcuts. Add a current user repair helper that preserves launch arguments and paired browser profile, an icon integrity check, an offline regression test and acceptance notes.

### Basalt, remote access and vision

* Run Basalt over Remote Access Core: the Basalt adapter reports a clear message when the paired host's model is down, the launcher passes the RAC client package for remote mode, and six new tests cover the remote path. Add the `corebot` command line launcher (`corebot.cmd`, `Native/CoreBot_CLI.py`) and the desktop guide `Docs/native-desktop.md`.
* Recognize Basalt's worded context window refusal and retry a smaller request that leaves its reserved reply room. `Basalt via RAC` turns now work on long conversations. Add `Native/Basalt_Context_Refusal.patch` and apply it on fresh checkouts. See `Notes/Basalt_Context_Refusal.md`.
* Read the Basalt serving window from the bridge catalog (`owned_by: "basalt"`, `meta.n_ctx`) so both Basalt instances declare their context up front and fold long conversations before sending, with no refused first request. Add `Native/Basalt_Model_Catalog.patch`. Cover the exact refusal and verify that the advertised serving capacity fits a long replay before the first completion request. Ignore malformed token counts. See `Notes/Basalt_Vision_Options.md`.
* Add Basalt vision options: the model's own image input, plus OCR (Windows.Media.Ocr) and OpenCV structural descriptions as local model options in front of the RAC AI bridge. New relay `Native/Basalt_Vision_Relay.py` (loopback, no stored credential, images never sent on the OCR and OpenCV paths), started by the desktop launcher, with 8 offline regression tests. See `Notes/Basalt_Vision_Options.md`.
* Provider operations verified end to end on the trial workspace: OpenCode Go models refreshed and selectable, `Basalt via RAC` selectable in chat and answering live turns, the retired local Basalt relay entry hidden.
* Document private pairing and provider setup: how two desktops connect to one workspace, which settings control shared computers, how to verify the Local AI tunnel and the upstream behind FreeChain (`Docs/native-desktop.md`).

### Engine listing

* Add `Native/Engine_Listing.patch` (upstream 9eae1e3). The pills at the top of the model menu list every connected engine, not only the three that report usage, so Antigravity, Kimi and Basalt appear there too, each with its own icon and "usage not reported".
* Add the `basalt` icon preset (a dark honeycomb with an orange centre) and name it in the Basalt fleet entry in `Native/Prepare.py`. `Tests/test_native_patches.py` checks that the icon comes from a listed patch.
* Fix: engines without a brand mark (FreeChain API, Basalt Vision via RAC) showed only an "O" in their pill. The pill now holds every mark in a fixed 14 px box (upstream 10ee02f, folded into `Native/Engine_Listing.patch`). Found by opening the deployed menu in a real browser.
* Add `Notes/Engine_Listing_2026-12-11` (Markdown and HTML): live checks (Antigravity and Basalt via RAC answer; Kimi refuses this account's plan; Basalt Qwen Local lost its command when first saved) and follow ups.

### Browser reliability and laptop preflight

* Add `Native/Browser_Reliability.patch` (upstream 8ddc676). The live browser panel keeps 512 unsent inputs instead of 32, so typing survives a server freeze of 10 s or more. Engine lookups read each PATH folder once instead of 600 to 700 stats per program on the main thread (1717 ms to 45 ms). Verified: a real browser test through an 11 s freeze delivers all 72 letters; the old limit delivers 1.
* The same patch (a327956) gives image and file uploads a deadline. Uploads in flight share one allowance sized from all their bytes, at the pace and base the server uses for its own body deadline, plus 15 s to save. A lapsed try goes again once under the same upload id, then the card says "The server did not answer the upload in time. Try again." Before, a server that held the connection without answering left the card on "Uploading..." forever. Closing the browser panel while it opens is now a quiet cancellation, not a logged "check that the browser engine is installed" failure.
* `NATIVE_PATCHES` applies tar 8, both Basalt patches, then the browser patch, and now the later patches listed above. `Native/Apply_Security_Overrides.py` applies every patch in the list to a new checkout.
* Fix setup on Windows: Git turned the `.patch` files into CRLF on checkout and `git apply` refused the tar 8 patch, which stopped setup. `.gitattributes` keeps `*.patch` LF and `apply_native_patches` sends each patch to git as LF (`Tests/test_native_patches.py`).
* Add `Native/Laptop_Preflight.py`, a read only readiness check (tools, drive format and bus, free space, ports, remote Basalt connector), with `Tests/test_laptop_preflight.py`.
* Add `Notes/Browser_Reliability_2026-12-11` (Markdown and HTML).
* Add `Notes/Core_Bot_Live_Failures_2026-12-11` (Markdown and HTML): Basalt over RAC (the old relay address does not answer; Core Bot's Basalt engine now reaches the laptop through the RAC bridge on 127.0.0.1:48767), the 32,768 token window that Core Bot's 34,304 token prompt overflowed, the browser panel and upload stalls, and the remaining freezes from starting programs. A later run recorded 20 qwen4 turns over Basalt with no errors, peaking at 47,848 tokens against a 102,400 token window.
* Add `Notes/Core_Bot_Readiness_2026-12-12` (Markdown and HTML): the mailbox card cause, `gh` verified through the keyring and through a Basalt bot, Basalt tool call results, the This computer permission gate, and the readiness brief status.

### Tests

* The Basalt session file ACL check accepts OWNER RIGHTS, which Python 3.12.4 and later add to private folders (also a real refusal risk), and symlink tests skip on Windows without the symlink privilege.
* The Claude catalog test no longer inherits `CLAUDE_CONFIG_DIR`.
* New test files: `test_core_bot_no_cloud`, `test_core_bot_shell_text`, `test_folder_lock_patch`, `test_laptop_preflight`, `test_native_patches`, `test_swap_host_build`, `test_windows_app_window`, `test_basalt_vision_relay`.

### Repository and release

* First public copy, built from one clean snapshot of the private development branch (`dev`, commit 8af1b43) with a new history. Internal handoff documents and a live infrastructure report were left out, and local machine paths and account details were removed from the notes.
* `.gitattributes` pins line endings for every clone: LF for text, CRLF for `.cmd` files, binary for icons and images. The integrity manifest depends on exact bytes, so without this a Windows checkout with automatic conversion would fail verification.
* Generated app files are back in step with their sources. In the development branch `App/backend/local_trial.py` was older than `Runtime/local_trial.py`, and `App/Backend_Source/basalt_routes.py` lacked the remote Basalt lines (0.5.5) that the generated `App/backend/basalt_routes.py` already had, so a rebuild would have dropped the remote mode and the final integrity check of `Verify_Core_Bot.cmd` failed. The source now carries those lines and `Tools/Build_App.py` regenerated `App/backend/local_trial.py`. No other generated file changed.
* `Tools/Verify_Package.py` skips the `.git` folder at the package root, so `Verify_Core_Bot.cmd` also passes in a git clone. It walks every file under the folder and used to fail on the clone's own version control data. `Tests/test_verify_package.py` covers it, including that a `.git` folder below the root is still checked.
* `SHA256SUMS.txt` is regenerated for this release and checked by `Verify_Core_Bot.cmd` on a fresh clone.
* Add `THIRD_PARTY_NOTICES.md` crediting the upstream project (Apache License 2.0) and listing the trademark note.
* No license file is included for the original code in this repository. See the license section of `README.md`.

## 0.5.5 (2026-12-11)

* Use remote Basalt in the Basalt connect and chat routes when `CORE_BOT_BASALT_MODE=rac_remote` is set.
* Add `basalt_remote.session` with a connection ID from the connector identity. The ID has no key.
* Verified one chat round trip through the paired AI relay.

## 0.5.4 (2026-12-10)

* Add an opt in remote Basalt mode (`CORE_BOT_BASALT_MODE=rac_remote`). Core Bot connects only through the Remote Access Core paired AI connector on 127.0.0.1:18080.
* Check the pinned Host certificate, the connector process, the model `qwen4-35b-a3b` and the private ACL of the key file. Refuse to connect if a check fails.
* Add `Native/Deliver_Remote_Basalt_Key.py` to rotate the key for each session over RAC and to delete it at session end.
* Let `windows_listener` check a given port.
* Add tests and `Docs/REMOTE_BASALT_SECURITY.md`.

## 0.5.3 (2026-12-10)

- Finish the tar 8 migration. The backup reader replaces the removed brotli and zstd options with maxDecompressionRatio 1. Two upstream tests use createSync and entries().
- Write the exFAT .npmrc only when the drive cannot make hard links. NTFS keeps the normal pnpm layout.
- Refresh SHA256SUMS.txt for the changed files.
- Windows: 5 of 190 Python tests still error. 3 need a temp folder that only the user can read (Basalt session ACL check). 2 need symlink privilege.

## 0.5.2 (2026-12-10)

- Patch the dependency advisories of the pinned upstream source. See Native/SECURITY_OVERRIDES.md. Audit before: 1 critical, 46 high. After: 0 critical, 22 high (packager only).
- Upgrade tar to 8.1.7 and migrate the workspace backup to the tar 8 web stream API (Native/Tar_8_Migration.patch).
- Add a secured lockfile (Native/pnpm-lock.secured.yaml) and an .npmrc for exFAT drives.
- Prepare.py applies the overrides to each new checkout.

## 0.5.1 (2026-12-10)

- Add the ChatGPT Bridge Responder in Bridge/. It answers ping and capabilities and queues other requests for a Grok Bot agent.
- Fix the pinned source fetch on drives that do not record file ownership (exFAT). Git now gets safe.directory for the new checkout only.
- Windows note: 5 of 190 Python tests need symlink privilege or a live Basalt listener. They error on a normal Windows account.

## 0.5.0 (2026-12-10)

Prepare the pinned upstream source as the primary application. Add native fleet patch and local Basalt ACP adapter, owner guided build and launch, private task transfer journal, source identity checks and acceptance notes. Preserve the 0.4.4 app and all recovered history. Source transfer and Windows native build remain blocked in this environment. No remote push or installer release.

## 0.4.4 (2026-12-10)

Reuse the existing authenticated Basalt session and exact Qwen model. Add a local chat panel to the native app, explicit session connection helper and native profile metadata. Verify same user listener, private key file, model identity and bounded chat. Preserve native Agent Cursor handoff and existing runtime. No new model installation or cloud fallback. Windows and native tool acceptance remain pending.

## 0.4.3 (2026-12-10)

Recover actual 0.4.2 package; add loopback local model trial and reviewed text import, native Agent Cursor settings navigation and explicit unsent chat handoff, focused agent instructions and indexed start page. No extra native app grants, no direct cursor backend, no provider certification or remote publication.

## 0.4.2 (2026-12-08)

Add atomic rule audit publication, stale report detection, owner only rules status route, and a scoped catalog import utility for complete reviewed native or WeKnora exports. Keep rule content in the canonical vault. Tested 152 Python and 18 JavaScript cases locally. No live host or Git publication.

## 0.4.1 (2026-12-08)

Deduplicate identical approved rule renderings, retain alias provenance, audit potential competing rules and generated export drift, and document GitHub connection diagnostics. Do not mutate the canonical vault or change connector permissions. No release tag or remote push.

## 0.4.0 (2026-12-08)

Add approved vault index loading, bounded memory projection, owner reviewed taxonomy proposals, indexed search with source revision checks, read-only native app audit route, native memory and skill navigation, synthetic performance benchmark, and upstream WeKnora patch preparation. Add source mapping, continual learning instructions, performance comparison plan and local release gates. No release tag or remote push.

## 0.3.0 (2026-12-08)

Add native host readiness discovery and explicit provider readback. Replace automatic embedding with native chat launch to keep current provider identity and approvals visible. Add bounded local HTTP clients for Command Core and WeKnora. Reserve send IDs durably before dispatch. Add advisory MCP HTTP and stdio transports with independent bearer scopes. Add an ACP wire client and owner initiated validation utility. Add integration templates and local wire tests. Keep Rust conversion local. No release tag or remote push.

## 0.2.0 (2026-12-08)

Add native session creation, provider selection, signed advisory messages and scoped retrieval baseline.
