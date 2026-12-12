# Web app window identity for Core Bot

December 12, 2026, early hours. Scope: the running Core Bot window's taskbar identity on Windows, and the launcher's browser launch arguments. No source build, no pairing or browser profile change.

## Problem

The launcher opened the UI as a Brave `--app` window. Such a window answers `WM_GETICON` with no icon of its own, so the Windows taskbar fell back to the browser identity and showed Brave's icon while Core Bot ran. Shortcut artwork (Notes/Windows_Icon.md) could not fix that: a pinned shortcut's icon is shown before launch, while a running window shows its own window icon.

## Fix

The served UI already ships a valid installable web app: `manifest.webmanifest` with `name: Core Bot`, `display: standalone` and 192/512 PNG icons, linked from the built index. The web app was installed into the owner's existing Brave Default profile through the browser's own install flow (omnibox Install control, then the Install app dialog). Brave registered the app as `<web app id>` and created `Start Menu\Programs\Brave Apps\Core Bot.lnk`, which relaunches through `chrome_proxy.exe --profile-directory=Default --app-id=<web app id>` with the downloaded `Core Bot.ico`.

The deployed launcher at `<install folder>\Start_Menu_Launcher\Core_Bot_Launcher.pyw` changed one line of `open_brave`: the desktop path now passes `--app-id=<web app id>` together with the existing `--app=<url>`, window position and size. Everything else (server start, readiness check, pairing URL, secondary display placement, Agent Cursor display handoff) is unchanged. The running window is now the installed web app window and carries Core Bot's own icon.

## Verification

- The launcher was restarted through its own stop flag and Start Menu entry; the server returned in 4 seconds and opened the installed app window.
- The new window answers `WM_GETICON` with non null `ICON_BIG`, `ICON_SMALL` and `ICON_SMALL2`, and a null class icon. A plain Brave window on the same machine answers `WM_GETICON` with null, which is the old behavior.
- The window icon's pixels were extracted with `GetIconInfo` and `GetDIBits`: 32x32, mean RGB (82,85,89), 0 orange pixels, 502 of 1002 opaque pixels dark. The installed `Core Bot.ico` and the pinned artwork `icon.ico` give the same profile: mean RGB (87,89,93) and (87,90,94), 0 orange, 333 of 652 dark. The dark pixel ratio matches within 1 percent, so the running window shows the Core Bot artwork, not Brave's.
- The stale pre install app windows were closed; the installed app window is the only Core Bot surface now.

## Findings kept for the next person

- `SHGetPropertyStoreFromParsingName` is not exported by `propsys.dll` on this Windows build. Use `SHCreateItemFromParsingName` (shell32) with `IShellItem2::GetPropertyStore`, IID `7e9fb0d3-919f-4307-ab2e-9b1860310c93`, where `GetPropertyStore` is the first method after IShellItem's five.
- Brave's created app shortcut carries no `System.AppUserModel.ID` property, and the web app window's property store reads empty for AUMID. Chromium groups web app windows internally, so no shortcut AUMID matching is needed or possible: the installed app window gets its own taskbar button and icon by itself.
- `GetDIBits` rejects a `BITMAPINFOHEADER` with `biPlanes` unset. Set `biPlanes = 1`.
