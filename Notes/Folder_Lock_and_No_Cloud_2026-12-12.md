# Folder lock switch and no upstream Cloud (12 Dec 2026)

## Summary

* **No upstream Cloud sales.** The "Get Core Bot updates?" email sign up, the Cloud offer popup, the What's new plan
  slides, Add a Cloud in the app menu and the Cloud checkout are all gone. Upstream decides every one of them with a
  single switch, `cloudOffersAllowed()` in `electron/main.mjs`; `Native/Prepare.py` now makes it answer `false`.
  Main also stops passing `--omb-company-desktop=1` to its pages, so they get no upstream Cloud bridges (account,
  plan and billing, Cloud backups, organization, send to Cloud, places together). That is upstream's own open source
  desktop mode; Settings drops "Your account: Not signed in" and "Plan & billing".
* **New Settings switch: Lock Core Bot's folders to this Windows account.** Settings → Privacy and security →
  Security. When on, the workspace, the window profile and the program folder keep only this account, SYSTEM and
  Administrators. Every other account on the PC (including the Codex sandbox accounts) is shut out. Off gives each
  folder its inherited access back, exactly as it was. Each folder's real state is read from Windows and shown under
  the switch.
* Both changes are deployed into the Windows host. The folder lock and the Cloud switch take effect when Core Bot's
  main process next starts (see "Live state").

## Why

* The user saw a "Get Core Bot updates?" dialog asking for an email "once you sign in" to upstream Cloud, on top of a
  bot chat. Earlier the same day the "Keep your bots working with upstream Cloud" popup was removed by making
  promotions opt in (commits `de8536c`, `b731646`). The email dialog is a different path: it does not read the
  promotions flag, it asks `cloudOffersAllowed()`.
* The security audit found that on drive V: every signed in account has Modify on Core Bot's install, profile and
  workspace (inherited `NT AUTHORITY\Authenticated Users:(I)(M)`), and the PC has other local accounts
  (`CodexSandboxOffline`, `CodexSandboxOnline`, `LANDrive`). Any of them could read the workspace (bots, chats,
  `credentials.bin`) or change the program that runs as the owner. The owner asked for an obvious switch in Settings
  rather than a silent change.

## What changed

| Where | Change |
|---|---|
| `Native/Prepare.py` | `CLOUD_OFFERS_OLD` / `CLOUD_OFFERS_NEW`, applied to pinned `electron/main.mjs` in the `DESKTOP_MAIN` transform: `cloudOffersAllowed()` returns `false`. |
| `Native/Prepare.py` | `COMPANY_DESKTOP_OLD` / `COMPANY_DESKTOP_NEW`, all 3 places in pinned `electron/main.mjs`: pages start without `--omb-company-desktop=1`, so preload hands them no Cloud bridges. |
| `Native/Launch.py` | `OMB_DISABLE_ANNOUNCEMENTS=1` beside the other privacy switches (`OMB_OFF_THE_GRID=1`, `OMB_TELEMETRY=0`, `OMB_DAILY_CHECKIN=0`, `DO_NOT_TRACK=1`). |
| `Native/Folder_Lock.patch` (new, last in `NATIVE_PATCHES`) | Adds `electron/folder-lock.mjs`, `electron/folder-lock.node-test.mjs`, `src/components/FolderLockRow.tsx`; wires `main.mjs`, `preload.cjs`, `src/types/ogb.d.ts`, the Privacy page and Settings search; 11 strings in English and all 18 language packs, their `source-hashes.json` entries, and the regenerated `shared/settings-places.ts` (29 files). |
| `Native/Apply_Security_Overrides.py` | Lists `Folder_Lock.patch` after `Core_Awareness.patch`. |
| `Tests/test_core_bot_no_cloud.py` | The switch answers no and the transform uses it. |
| `Tests/test_folder_lock_patch.py` | Patch follows Core Awareness, adds its files, runs icacls hidden without a shell, keeps only the three principals, refuses roots, is guarded, sits on the Privacy and security page and in search, keeps the English word rules, gives every language the keys with hashes of the English, and regenerates the places bots cite. |

### How the folder lock works

```
Settings switch (FolderLockRow.tsx)
  → window.ogb.folderLock.set(on)            preload.cjs: only this computer's own page, only with a real click
  → ipcMain "folder-lock:set"                main.mjs: guard localOnly
  → createFolderLock().set(on)               folder-lock.mjs: one change at a time, then reads every folder back
  → icacls.exe (execFile, windowsHide, fixed argument list, no shell, 10 min timeout)
      lock:   <folder> /reset /Q
              <folder> /inheritance:r /grant:r <DOMAIN\user>:(OI)(CI)F *S-1-5-18:(OI)(CI)F *S-1-5-32-544:(OI)(CI)F /Q
      unlock: <folder> /reset /Q
```

* Folders covered: the workspace (`OMB_DATA_DIR`, here `<DATA_ROOT>\Core_Bot_Trial_Data`), the window profile
  (`app.getPath("userData")`, here `<DATA_ROOT>\Core_Bot_Windows_Profile`) and, in a packaged build only, the program folder
  (`path.dirname(process.execPath)`, here `<build drive>\Build\Core_Bot_Windows_Host_Branded_20261212`).
* `lockableFolder()` refuses relative paths, drive roots, the home folder itself and anything inside `%WINDIR%`.
  Duplicate paths are covered once.
* Locked is read from icacls's own listing: no inherited entry (`(I)`), this account has its own entry, at most three
  entries. A folder Windows would not change is listed in `failed` and shown as it really is.
* Off Windows the switch is not offered.

## Verification

| Check | Result |
|---|---|
| `node --test electron/folder-lock.node-test.mjs` | 8 of 8 pass |
| Real icacls on a scratch folder | locked: `BUILTIN\Administrators`, `NT AUTHORITY\SYSTEM`, `PC\owner` all `(OI)(CI)(F)`, nothing inherited; a file inside inherited exactly those three; unlocked: back to inherited entries |
| `tsc -b` on the full UI project | 0 errors |
| `oxlint --deny-warnings` on the changed files | clean |
| `vite build` | built in 1 min 57 s; the Privacy page, Settings search and English pack carry the switch |
| Full `Prepare.py` staging of the pinned revision from the merged branch | every native patch, `Folder_Lock.patch` last, applies cleanly; `cloudOffersAllowed()` returns `false` |
| Python suite (`unittest discover -s Tests`) | 281 run, 24 skipped, all pass (after the translation update) |
| Wording, translation and Settings vitest files in a staged tree (all native patches) | with the patch 28 fail, without it 30 fail; the 28 are the same tests failing without it (other patches' untranslated `coreBot.basaltVision.*` keys and pre-existing Settings DOM tests), and the patch fixes `settings-places.test.ts` and `SettingsModal.keys.dom.test.ts` |
| Final staging from the committed files | `Prepare.py` exit 0; Core Awareness and the folder lock both present; 8 of 8 lock tests pass inside the staged tree |
| Live app after restart (main pid 252, then 49452) | Settings shows Privacy and security with the Security group; the switch lists all three folders as "Open to other accounts", read from Windows; both page processes start without `--omb-company-desktop=1`; `/api/config` reports promotions off, off the grid on, usage data and daily check in off |
| Current access of the three live folders | only inherited entries (owner F, Administrators F, SYSTEM F, Authenticated Users M, Users RX), so unlock restores them exactly |
| Subfolders that block inheritance | 0 of 3,000 in the workspace, 0 of 25 in the profile, so the lock reaches everything |

## Live state

* Deployed into `<build drive>\Build\Core_Bot_Windows_Host_Branded_20261212`: `resources\ui` (new build copied over; old hashed
  assets kept), `resources\app\electron\folder-lock.mjs`, and the wiring in `main.mjs` and `preload.cjs`.
* Backups in `backup-20261212`: `main.mjs.before-cloud-off`, `main.mjs.before-folder-lock`,
  `preload.cjs.before-folder-lock`, `ui-before-folder-lock\` (top level UI files).
* Core Bot was restarted with the owner's OK at 14:41 and again at 14:45 (for the company desktop flag). Both changes
  are live. The switch is off until the owner turns it on.

## Limits

* Administrators keep full access, and anything running as the owner's own account can still read and change these
  folders. The lock protects against other accounts on the PC, not against malware running as the owner.
* The launcher in `<install folder>\Start_Menu_Launcher` and the Codex worktree are not covered.
* Locking a large folder takes time: Windows rewrites inherited entries on every file below it.
* Sessions that run as another account (for example a Codex sandbox) lose access to these folders while the lock is on.
  That is the point, but turn it off first if such a session must work on the install.

## Rollback

* Turn the switch off (or run `icacls "<folder>" /reset` on each folder).
* Source: drop `Folder_Lock.patch` from `NATIVE_PATCHES`; revert the `CLOUD_OFFERS_*` transform in `Prepare.py`.
* Host: restore the files from `backup-20261212`.
