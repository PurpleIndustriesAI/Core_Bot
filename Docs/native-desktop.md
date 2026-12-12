# Core Bot desktop

Open **Core Bot** from Windows Start after setup. The desktop and the regular browser can use the same paired Brave profile. The application listens on this computer and stores its workspace in the data folder selected at installation.

## Setup

Run `Setup_Native_Core_Bot.cmd` from a fresh source checkout. The setup uses the pinned OpenMausBot source with its upstream licenses and locked dependencies. Start the built server with `Start_Native_Core_Bot.cmd`. Windows requires Python, Git, Node 24 or newer, and the pinned pnpm version. See [native source setup](../Native/README.md) for the exact prerequisites.

## Connect this device

1. Open **Core Bot Sign In** from Windows Start on an installation with that shortcut. Use the newest Brave tab and select **Connect** with the code it filled in.
2. For an expired or used code, reopen **Core Bot Sign In**. The installed command `corebot pair --open` opens the same sign in flow.
3. From a source checkout, run `.\corebot.cmd pair` on the server and open the fresh link it prints. In an already connected Core Bot, open **Settings → Devices** to pair another device.

The pairing code is single use and expires after ten minutes. Keep the link and code private.

## Restore the Core Bot launcher icon

Run `Native/Repair_Windows_Icon.ps1` from the repository to repair the current user's existing Core Bot Start menu shortcut. This preserves the existing launch target, arguments and paired Brave profile. Use `-Desktop` to include an existing desktop shortcut. See [icon repair notes](../Notes/Windows_Icon.md) for taskbar grouping limits.

## Validate the desktop

Open Core Bot and check that the workspace loads. Run `corebot --help` or `.\corebot.cmd --help` to check the command name. Select the model you want before sending a short test message. Use the original provider sign in if an account needs to reconnect.

For a paired Basalt host, select **Basalt Qwen Local**. The RAC connector listens on `127.0.0.1:18080` on the client. A healthy check confirms the expected model in `/v1/models`, then a text chat confirms the model can respond. If the relay returns HTTP 502, check that Basalt is listening on `127.0.0.1:8080` on the host and that its configured model is loaded.

## Security and limits

RAC keeps the provider credential in the current Windows user’s protected store. Keep the host port on loopback and keep RAC pairing and the host certificate pin enabled. Basalt chat in Core Bot supports text. Provider accounts use their own existing sign in and subscription. The file based Grok Bot import accepts exported profiles, skills and starter notes. Chat history and routines require data from the original Grok Bot and its supported migration flow.

## Use one workspace on two computers

Keep one workspace on the computer that hosts the bots. Once both computers can reach one another over the same private network, open **Settings → Devices → Add a device → Computer** on the host. Share its private network link and use **＋ → Connect to another computer** on the second desktop. Generate a separate one time link for each additional device.

Both clients then open the same bots and conversations on the host. Two independent installations keep their own workspaces. A bot can use a second computer’s shared resources when the full desktop client registers them with the host, the host allows shared computers, and the owner grants those resources. Use separate conversations for concurrent jobs and verify each conversation’s target.

If the private network uses Headscale, first verify the control server’s HTTPS health endpoint, enroll both clients through its normal registration flow, and check private reachability before trying the Core Bot link. Pairing for Core Bot remains separate. Keep the bot, API gateway and model listener private.

## Local and online API choices

In the model picker, select **Connect more AI accounts** to add an OpenAI compatible server. Use the RAC Bridge endpoint for the Basalt model when the host shares it and grants this device access. Check that the advertised model answers a short text request before assigning it to a bot.

FreeChain can run on the Core Bot host as an OpenAI compatible gateway. Point its Core Bot provider at its authenticated local endpoint. Add an online model source in **FreeChain → Model sources**. A local gateway can respond to a catalog check while waiting for an upstream model source. Confirm a live text reply before relying on that route.

The [offline HTML guide](native-desktop.html) contains the same steps.
