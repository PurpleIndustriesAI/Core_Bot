# Native OpenMausBot source trial

Version 0.5.0 candidate, December 10, 2026. This is a patch and guided checkout of the actual upstream, not a bundled native installer. The older integration app remains intact. The source is pinned to 551b3a887f8fca2b2302af36e27132512177d92e (upstream 0.1.199). The checkout tool verifies two exact Git blob identities and patch anchors. The source tree was enumerated through GitHub: 11,200 blobs and about 297 MB of tracked contents before removals. The complete source could not be transferred into this environment. No claim of full build, conversion or native acceptance.

## Start here

Windows, normal user. Keep your current Basalt running at `127.0.0.1:8080`. Do not open port 8080 or copy the API key into a chat. Extract the delivery, including the integration project folder. Python 3.11 or newer, Git, Node 24 or newer and pnpm 10.33.0 are required. Obtain prerequisites from python.org, git-scm.com, nodejs.org and pnpm.io. Never turn off SmartScreen, antivirus or permissions to run this candidate.

1. Double click `Setup_Native_Core_Bot.cmd`. It checks prerequisites, then asks for FETCH to retrieve the pinned source into a new sibling folder. It never overwrites an existing folder. Review `git diff HEAD`, license files and the dependency lock before typing BUILD. This runs upstream locked dependency installation and build on your machine; third party lifecycle scripts require your consent. If a fetch fails, the partial directory is left for inspection. Use a fresh folder with `Prepare_Native_Core_Bot.cmd "C:\Projects\New_Core_Bot_Source"` if necessary. The guided setup targets the default sibling folder; a custom checkout can be built manually with the same pinned commands.
2. If the existing Basalt reference is missing, use the preserved `Connect_Basalt.cmd` and explicitly choose the current server key file once. Do not search temporary files or reuse an old key. Basalt connection code verifies process identity, private ACL, authentication and exact model. The current UI may show a server but does not prove API success.
3. Double click `Start_Native_Core_Bot.cmd`. The trial starts the actual upstream server and Vite UI on local ports 8799 and 5199. The source is isolated from existing OpenMausBot and Command Core data. The launcher keeps telemetry and daily check in off with upstream privacy environment switches, refuses occupied ports and uses no automatic cloud fallback for Basalt. It does not register a service, enable Computer Use or expose a LAN listener. The interactive controller is visible for lifecycle control; child consoles are hidden. Use the normal owner sign in or pairing if requested. Select **Basalt Qwen Local** and send a harmless text prompt. Close the controller to stop the two owned processes; verify child cleanup locally. The adapter is intentionally text only until actual structured tool capability is verified. A cancelled reply may still occupy the server until its request ends. It will not automatically retry.
4. For authorized native agent work use the existing Command Core agent chat and permission broker. Read the registered Crew Agent Cursor skill first. Require cursor_status ready and not paused, exact target fresh cursor_snapshot, fresh element indices and verify the resulting state. No alternate input path after a denial. The candidate does not claim native Crew tools are mounted inside OpenMausBot. Keep desktop control, external APIs, sends and Git writes separately authorized.

## Actual source changes

`server/instance-fleets.ts` adds a dedicated custom ACP provider in the default fleet and product fleet additions, preserving native providers. The ACP command is injected only by the launcher. A custom saved fleet without those additions requires the owner to configure the instance separately. `src/lib/brand.ts` changes default visible product naming to Core Bot. This is partial branding: original mascot, installer identifiers, release updater and other marks remain unaudited. Do not distribute a desktop package before replacing them and reviewing trademark rights. The enterprise folder and hosted workflows are removed from the new working tree; licenses and original Git provenance are retained. No GitHub Actions run. No production hosting, publication, unsigned installer, or update server setup is attempted.

The ACP adapter uses the existing private Basalt session on every turn, not a new stored key. It only allows text prompts, one active request per process, bounded context and output, no MCP/tool execution and no remote API fallback. It advertises no image or audio capabilities. It does not grant permissions or simulate an agent executor. Native ACP interaction still needs testing with the real upstream application and Basalt. The launcher does not turn off upstream native computer capabilities for other providers; leave them unconfigured unless explicitly authorized.

## Grok Bot and ChatGPT Classic job transfer

Use the included `Config/Task_Handoff_Example.json` schema. Ask Grok Bot to export only the selected task, with stable task id, conversation reference, goal, completed actions, remaining work, constraints and evidence. Do not export tokens, cookies, credentials or unrelated conversations. Save the JSON in a private folder outside Git. The source field is owner supplied attribution, not cryptographic proof of the hosted bot identity. Use the existing authenticated advisory MCP bridge for real peer provenance when supported and authorized. It is not an automatic hosted job import or quota bypass.

Example commands in PowerShell, with a private folder that you own:

```powershell
py -3 Native/Task_Handoff.py --folder C:\Private\CoreTasks import C:\Private\CoreTasks\job.json
py -3 Native/Task_Handoff.py --folder C:\Private\CoreTasks list
py -3 Native/Task_Handoff.py --folder C:\Private\CoreTasks show grok_bot EXAMPLE_001
py -3 Native/Task_Handoff.py --folder C:\Private\CoreTasks transition grok_bot EXAMPLE_001 approved "Owner reviewed scope"
py -3 Native/Task_Handoff.py --folder C:\Private\CoreTasks draft grok_bot EXAMPLE_001
```

Paste the reviewed draft into the desired native bot chat. Mark dispatched only after inspecting the actual chat receipt. Mark verified only after checking actual work. If delivery is unknown, record blocked and reconcile before returning it to review. A journal state is an owner declaration, not independent proof. The journal is local SQLite, refuses duplicate ids with different content and requires evidence for transitions. It never executes imported content or changes permissions. Use a trusted owner process and an owner only directory. Windows ACL handling is not native tested. Do not use a shared or network folder. The handoff does not fetch arbitrary URLs or artifacts. Retrieve permitted artifacts separately through supported transport, validate checksums and inspect them as data. No browser session extraction.

## Remaining gates

Native upstream fetch and dependency install; full build and original tests; owner sign in; real ACP text turn; structured tool schema and streaming compatibility; owner mediated Agent Cursor connection; real Grok/ChatGPT message and artifact delivery; Auth Sentinel registration; authorized RAC sharing; full branding and updater separation; secure Windows, macOS and Linux packaging. No native release claims until those pass. Use the preserved integration app for supported existing workflows while the native source trial is evaluated.

## Windows Core Bot launcher icon

Run `Native/Repair_Windows_Icon.ps1` to restore the correct icon on existing current user Core Bot shortcuts without changing their launch target or paired browser profile. See `Notes/Windows_Icon.md` for verification and taskbar limitations.
