# Core Bot on Windows

Core Bot runs the Windows workspace through its native desktop host. Its purple pentagon has black eyes and a black smile. The app, the Windows taskbar and the main Core Bot avatar use the same artwork. Choose **Body → Pentagon** when editing another bot’s appearance.

## Start the workspace

Open **Core Bot** from Start on the Windows computer that owns the workspace. The native window registers itself with the local server through a private connection. In **Screen → Works on**, **This computer** becomes available after the native controller is ready. Core Bot applies the current computer and bot permission settings when a bot requests access.

An installed web app has the browser client’s capabilities. The Screen panel identifies that client and explains when the native Windows app is needed. Approved integrations can work independently of screen control.

## Providers and vision

FreeChain uses its own chain link artwork in the model picker. The gateway on the host uses the free OpenRouter route. Online inference requires an OpenRouter key configured in FreeChain.

Open **Settings → Devices → Basalt Vision** to see the methods the relay advertises. The model picker still offers their model choices for conversations.

| Method | What it sends to Basalt |
| --- | --- |
| Model vision | The image itself when the paired model supports images |
| Windows OCR | Text extracted from the image |
| OpenCV | A description of its layout and structure |

The usage strip keeps the regular Basalt provider and other eligible engines. The vision relay appears with its methods in Devices.

## GitHub access

The owner can grant the native GitHub CLI integration to a particular bot. It uses the verified Windows installation of GitHub CLI and the existing sign in for PurpleIndustriesAI. It checks the account before listing repositories. Core Bot applies the existing bot and tool permissions. AuthSentinel records the operation and outcome without recording credentials or repository contents.

| GitHub CLI command | Available result |
| --- | --- |
| `gh --version` | Installed GitHub CLI version |
| `gh api user --jq .login` | Verified account name |
| `gh repo list PurpleIndustriesAI --limit 10` | Up to ten repository names |

Use these tools for the listed GitHub operations. They run without opening GitHub or asking for a browser sign in. The repository tool returns names from the CLI output and omits repository descriptions so the whole list fits in the conversation.

For a separately authorized bot, add a connection under a unique name in the workspace’s documented `config.json` MCP section while the workspace is stopped. Use the verified Python and GitHub CLI executable paths, the installed `github_cli_mcp.py` path, and that bot’s exact ID in the `bot` field. The Windows host reads this configuration at startup. Use Core Bot’s integration settings to disable a connection when access should end.

## Build and recovery

Prepare the pinned native source, build the web and server outputs, then stage the Windows host. On Windows use the verified Electron archive and the pinned native controller bundle.

```powershell
pnpm build
pnpm build:server
node scripts/prepare-cua-win.mjs
python Native/Stage_Windows_Host.py --source SOURCE --archive ELECTRON_ZIP --ui WEB_OUTPUT --server SERVER_OUTPUT --destination NEW_PACKAGE
```

Start the package with the intended workspace and native profile directories. The local installation uses port 5199 on the host. Use an NTFS workspace to support the lease that prevents concurrent server writes. Keep a private recovery copy of the workspace database and configuration before changing hosts.

```powershell
python Native/Launch.py --source SOURCE --data-dir WORKSPACE --windows-host CORE_BOT_EXE --windows-profile DESKTOP_PROFILE --port 5199
```

The staged package uses an unsigned, checksum verified Electron build. Keep the original upstream license notices with it. Use an owner approved signed distribution if Windows policy requires signatures. The normal Core Bot approval card handles terminal sign in.

## Verified on the host

The native renderer reported Windows and a ready embedded controller. The workspace reopened with the same 26 bot identities. Docket used Basalt over Remote Access Core and produced real tool results for GitHub CLI 2.103.2, PurpleIndustriesAI, and ten repository names in one result. AuthSentinel recorded a completed event for each operation. The local checks ran without GitHub Actions.

The provider update kept the same server process while a bot job was active. An approved browser session opened the live Devices page and showed Model vision, Windows OCR and OpenCV. The picker tests verified FreeChain’s artwork and the exclusion of the Basalt Vision relay from usage. FreeChain reported a healthy local gateway and an OpenRouter route awaiting a key.
