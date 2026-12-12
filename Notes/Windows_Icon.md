# Windows icon correction

December 11, 2026. Scope: Core Bot Windows launcher artwork only.

The screenshot shows the existing paper plane design and a Brave browser surface. The current desktop guide explicitly uses the paired Brave profile; the source trial calls webbrowser.open. Preserve that sign in and launch path. The installed shortcut target and running window identity were not available for inspection.

Reuse the actual artwork from the pinned OpenMausBot revision 551b3a887f8fca2b2302af36e27132512177d92e, build/icon.ico (Git blob e0b8bb4eed91534ed536adb9876397fee2e9dfec). The upstream preview shows the same paper plane design as the screenshot. The ICO contains six 32 bit sizes: 16, 32, 48, 64, 128 and 256 pixels. No new artwork or dependencies. Preserve upstream license notices and trademark review for public distribution.

## Repair

From the repository, run Native/Repair_Windows_Icon.ps1 with ordinary Windows PowerShell and existing execution policy. The default repairs only exact Core Bot.lnk entries in the current user's Start menu, preserving their existing launch targets, arguments and working directories. Use -Desktop to include an existing Core Bot desktop shortcut. If the owner has a verified installed native Core Bot executable, -NativeExe can explicitly create or retarget the shortcut to that executable instead. Do not use a generic browser or Electron executable for that option. The helper verifies the icon, writes a stable local copy only when needed, and reads back the shortcut properties. It does not launch the app, change the default browser or permissions, touch Brave or Core Bot Sign In shortcuts, or create a resident process.

An obsolete pinned shortcut may need to be unpinned and the corrected Core Bot shortcut pinned from Start. A running Brave hosted window can still group under Brave; this is distinct from shortcut artwork. A separate native executable identity would require a reviewed desktop build and Windows acceptance. Do not change pairing, browser profile, or sign in merely to change an icon.

## Verification

The upstream ICO and new Git blob identity were matched. All six icon directory entries and sizes were inspected; an offline regression test is included. Windows COM execution, installed shortcut identity and taskbar grouping were not tested here. No desktop release or GitHub Actions. The release integrity manifest is not refreshed for this focused dev commit; regenerate only after complete reviewed release verification.
