# Core Bot 0.6.0 release notes

12 December 2026. **Pre release.** The first public release of Core Bot.

## In plain words

Core Bot is a private workspace for AI bots on your own Windows computer. It is built on an open source app, OpenMausBot, and uses a model server called Basalt that runs on your own hardware, so your work stays with you. This release collects the work of the last two days: 34 changes plus 9 merges.

What you get: Core Bot no longer offers or needs any cloud account. A new Settings switch locks its folders to your Windows account. Every bot turn knows which tools it may use and what state it is in. Long chats fit the local model's memory window instead of failing. Several freezes are gone, and saved secrets are masked in notifications.

It is marked a pre release because the checks that matter most for a stable release are not finished. See Known limits.

### Words used here

* **Patch**: a file that lists exact edits to another project's source. Setup applies these to the OpenMausBot source on your computer.
* **Basalt**: the local model server, serving `qwen4-35b-a3b` at `127.0.0.1:8080` or through a paired connection.
* **Remote Access Core (RAC)**: the paired private connection that lets one computer use another computer's Basalt.
* **Context window**: how much text a model can read at once. Basalt behind RAC refused requests over a 32,768 token window when this work began, and the paired host now declares 102,400.
* **Ledger**: a saved list of tasks whose state changes only when the app itself records an event, never because a bot says so.

## What changed

| Area | What changed for you | Files |
| --- | --- | --- |
| No Cloud | No MausBot Cloud offers, sign up prompts, account pages or bridges. Promotional messages stay off until you turn them on. | Native/Prepare.py, Tests/test_core_bot_no_cloud.py |
| Folder lock | One Settings switch keeps Core Bot's folders to your Windows account, SYSTEM and Administrators, and shows each folder's real state. | Native/Folder_Lock.patch, Tests/test_folder_lock_patch.py |
| Core Awareness | Each bot turn carries a tool routing table and the facts of that turn. A task ledger moved only by runtime events, an idle lease on the shared desktop seat, and an owner only reliability report. | Native/Core_Awareness.patch, Runtime/github_cli_mcp.py |
| Basalt | Long chats fit the local model's real context window, a refused oversized request is retried smaller, and images can go through the model, Windows OCR or OpenCV. | Native/Basalt_Context_Refusal.patch, Native/Basalt_Model_Catalog.patch, Native/Basalt_Vision_Relay.py |
| Engine menu | Every connected engine shows in the model menu with its own icon, including engines without a brand mark. | Native/Engine_Listing.patch |
| Browser reliability | Typing survives a server freeze, uploads have a deadline, and engine lookups read each PATH folder once instead of hundreds of times. | Native/Browser_Reliability.patch, Native/Laptop_Preflight.py |
| Freezes and secrets | A 10 second main thread freeze on every runtime event is removed, and saved values are masked in every notification. | Native/Event_Path_Stall.patch, Native/Notification_Masking.patch |
| Windows host | Install a build with archive and rollback, one workspace window with its own taskbar identity, and the native module tree the Claude engine needs. | Native/Swap_Host_Build.ps1, Native/Stage_Windows_Host.py, Native/Windows_App_Window.py |

The full list, with every detail and test, is in [CHANGELOG.md](../CHANGELOG.md).

## Size of the change

Since 0.5.5: 34 commits and 9 merges, 77 files in this repository changed, 14,646 lines added and 85 removed. Most of the lines in `Native/` are patch files against upstream, and `Core_Awareness.patch` and `Folder_Lock.patch` include translated text for the app's 18 language packs.

| Area | Files changed | Lines added | Lines removed |
| --- | ---: | ---: | ---: |
| Native | 29 | 10,562 | 69 |
| Notes | 18 | 2,240 | 0 |
| Tests | 15 | 1,066 | 6 |
| Runtime | 4 | 400 | 8 |
| Docs | 6 | 317 | 0 |
| Top level files | 4 | 58 | 1 |
| App | 1 | 3 | 1 |
| **Total** | **77** | **14,646** | **85** |

## When the work landed

Commits per hour, 11 December 20:00 to 12 December 16:00, Pacific time (UTC−8). 9 commits on 11 December and 25 on 12 December. There is a gap from 22:15 to 00:26.

| Hour starting | Commits |
| --- | ---: |
| 11 Dec 20:00 | 1 |
| 11 Dec 21:00 | 4 |
| 11 Dec 22:00 | 4 |
| 11 Dec 23:00 | 0 |
| 12 Dec 00:00 | 3 |
| 12 Dec 01:00 | 4 |
| 12 Dec 02:00 | 5 |
| 12 Dec 03:00 | 0 |
| 12 Dec 04:00 | 0 |
| 12 Dec 05:00 | 0 |
| 12 Dec 06:00 | 4 |
| 12 Dec 07:00 | 1 |
| 12 Dec 08:00 | 0 |
| 12 Dec 09:00 | 0 |
| 12 Dec 10:00 | 0 |
| 12 Dec 11:00 | 2 |
| 12 Dec 12:00 | 1 |
| 12 Dec 13:00 | 0 |
| 12 Dec 14:00 | 3 |
| 12 Dec 15:00 | 2 |

Milestones:

| Time | Milestone |
| --- | --- |
| 11 Dec 20:48 | Browser reliability patch and laptop preflight check |
| 11 Dec 21:08 | Basalt over Remote Access Core, the corebot command |
| 11 Dec 22:02 | Every connected engine listed in the model menu |
| 12 Dec 00:35 | Basalt context refusal is recognized and retried smaller |
| 12 Dec 00:57 | Basalt vision options: OCR and OpenCV relay |
| 12 Dec 06:33 | Core Bot host branding and the pentagon icon |
| 12 Dec 07:32 | Core Awareness patch, task ledger and GitHub file reader |
| 12 Dec 11:40 | Core Bot sells no MausBot Cloud |
| 12 Dec 11:46 | Settings switch that locks Core Bot's folders to your Windows account |
| 12 Dec 12:01 | Event path stall and notification masking patches |
| 12 Dec 14:48 | Open source desktop with no Cloud bridges |
| 12 Dec 14:58 | Native module tree installed so the Claude engine loads |
| 12 Dec 15:23 | Folder lock strings translated into all 18 language packs |

## Verification

Run on Windows with Python 3.12.10, aiohttp 3.14.1 and Node 24.24.0, on the public tree, offline. `Verify_Core_Bot.cmd` runs the same steps.

| Step | Command | Result |
| --- | --- | --- |
| Integrity | `py -3 -B Tools/Verify_Package.py` (start and end) | every file matches `SHA256SUMS.txt` |
| Generated app | `py -3 Tools/Build_App.py` | built, no file changed |
| Syntax | `node --check App/dist/index.mjs` | exit 0 |
| JavaScript tests | `node --test Tests/logic.test.mjs` | 23 of 23 pass |
| Python tests | `py -3 -W error::ResourceWarning -m unittest discover -s Tests -v` | 283 run, 259 pass, 24 skipped, 0 fail, 0 error |

The 24 skips are 20 POSIX only permission and ACL fixtures, 3 symlink tests that need the Windows symlink privilege, and 1 live GitHub read that needs `CORE_BOT_LIVE_GH=1`.

## Known limits

* Offline tests use fixtures. They do not prove live provider, desktop or paired computer behavior.
* Not claimed: full OpenMausBot port and upstream test acceptance, actual Windows acceptance of every patch, native agent tool calls through Basalt, Auth Sentinel registration, live ChatGPT Classic posts and artifact bytes, native learning, paired Remote Access Core sharing, and signed installers.
* Core Bot is Windows first. The host scripts and the icon and window tools target Windows.
* No installer is shipped. Setup fetches the pinned upstream source and builds it on your machine.
* Some code and notes name the owner's private repositories. `Runtime/github_cli_mcp.py` reads only `Bot_Mind` and `Bot_Rules` by design.
* No license is granted for the original code. See THIRD_PARTY_NOTICES.md.

## Install and check the download

1. Clone the repository, or download `Core_Bot-0.6.0.zip` from the release page.
2. Compare the ZIP with `Core_Bot-0.6.0.zip.sha256`: `Get-FileHash Core_Bot-0.6.0.zip -Algorithm SHA256`.
3. Run `Verify_Core_Bot.cmd`, then `Setup_Native_Core_Bot.cmd` and `Start_Native_Core_Bot.cmd`. See [README.md](../README.md).

## What was left out of the public copy

Internal handoff documents, a live infrastructure report and the private development history are not included. Local machine paths and the state of the owner's other accounts were removed from the notes. Apart from that, the only code changes are a test input name and a sync of the generated app files with their sources, both listed in the changelog under Repository and release.

## License and attribution

No license is granted for the original code. OpenMausBot is Apache License 2.0 and its excerpts in the patches keep that license. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
