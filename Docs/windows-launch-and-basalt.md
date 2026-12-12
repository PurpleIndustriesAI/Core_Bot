# Windows launch and Basalt

On 12 December 2026, Core Bot went from four workspace windows to one on Windows. Reopening it through Start reused the same window and left the server running. Basalt returned the expected reply to an isolated Core Bot test over the paired RAC connection.

## Open Core Bot

Open **Core Bot** from Windows Start. Keep the same registered Brave app and paired profile when updating the launcher. Reopening Core Bot brings back its current page. Use **Core Bot Sign In** when a fresh pairing code is needed. The pairing flow opens in a browser tab.

For a Windows source setup, follow the [native desktop installation guide](native-desktop.html). Package `Native/Windows_App_Window.py` alongside the desktop launcher. Pass `open_or_reuse` the Brave executable, the installed shortcut's `--app-id`, the exact registered `AppUserModelID`, and the launcher callback. Check the registered identity using `Get-StartApps`. The callback receives the registered app arguments and launches Brave with that argument list. The manifest asks supporting browsers to focus the existing app window. [Chrome launch handler documentation](https://developer.chrome.com/docs/web-platform/launch-handler/)

## Use Basalt through RAC

Choose **Basalt via RAC** and **qwen4-35b-a3b** for local inference. Keep the existing paired grant and use the RAC Bridge loopback endpoint. Core Bot reads the serving window from the authenticated catalog. For long conversations it can fit the request before sending. If the provider still refuses a request for size, Core Bot can retry with a smaller copy of the history.

## Verification

| Check | Result |
| --- | --- |
| Windows workspace windows | Four legacy windows were identified and closed after checking their origin and empty composers. One registered workspace window remained. |
| Windows Start | Two launches through the installed shortcut reused the same window and server process. |
| Basalt serving window | The earlier refusal involved 40,144 prompt tokens and 3,056 reply tokens in 32,768. The live catalog later reported 102,400. |
| Isolated Core Bot | A synthetic 40,102 character message returned the exact expected reply through Basalt in 9.7 seconds. |
| Source regressions | Five Windows launch tests and 92 driver tests passed. The full Python suite reported five existing Windows fixture errors and 21 skips. |

Windows looks up the Brave executable and registered application identity before reusing a window. The launch check and browser creation share a Windows mutex. An ordinary browser tab or an independently installed profile has its own scope. The Basalt test used synthetic data and the existing paired connection. Provider credentials stay in the local authorization path.

The [offline HTML guide](windows-launch-and-basalt.html) includes the same checks and a diagram.
