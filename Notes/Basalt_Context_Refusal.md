# Basalt context refusal handling

December 12, 2026. Scope: the OpenAI-compatible chat runtime's size refusal classifier, so `Basalt via RAC` turns keep working on long conversations. No pairing, provider or model serving change.

## Problem

`Basalt via RAC` (`qwen4-35b-a3b` behind the Remote Access Core AI bridge on `127.0.0.1:48767`) refuses requests that do not fit its 32768 token context window with HTTP 400 and a worded error:

    request exceeds the context window: prompt (47021 tokens) + max tokens (3056) exceeds the context (32768); requests are never truncated. Send a smaller max_tokens (at most 0 here), or start the server with --fit-max-tokens ...

The runtime already knew how to resend a smaller request after a refusal (`smallerResend`: omit earlier history, shorten tool output, drop images) and to learn the refused window, but the classifier only recognized nginx/Express "too large" pages, OpenAI's `context_length_exceeded` code, and llama.cpp's `exceed_context_size_error` type plus its `n_ctx` counts. Basalt's refusal carries none of those: it is plain wording with no machine readable code, and the reply it reserves counts against the window. So every long-conversation Basalt turn failed with the raw upstream message instead of retrying smaller.

## Fix

`Native/Basalt_Context_Refusal.patch` (applied by `Apply_Security_Overrides.py` on fresh checkouts, next to the tar 8 migration patch) teaches `server/drivers/chat-size-limit.ts` to:

- recognize the refusal by its exact wording, wrapped in a JSON error body or plain, with prompt P, reserved reply R and window W all safe integers and R actually filling the room (`replyReservingRefusal`);
- report the window the request was counted against (`refusedWindow`), so the runtime records the 32768 window and shows it with the thread's token usage;
- compute the share that fits as `(W - R) / P * 0.8`, leaving the reserved reply room plus a 20 percent margin (`shareThatFits`).

The send path needed no change: the existing `RequestTooLargeError` retry resends a smaller request built from the same messages.

## Verification

- `vitest run server/drivers/chat-size-limit.test.ts`: 76 passed. The new cases cover the relayed JSON error (from a live refusal through the bridge, 11 December), the plain text form, the learned window, the fitted share, and refusals that leave no room or use unsafe counts.
- The runtime bundle was rebuilt from the patched source (`scripts/corebot-local-bundle.mjs`, staging folder `CoreBotServerBuild2`, 156 top level files) and swapped into the deployed `CoreBotRuntime` with the previous build kept as `CoreBotRuntime.bak-20261212`. The server restarted through its stop flag and Start Menu launcher.
- Live end to end: the long Website Bot conversation (47k prompt tokens) on `Basalt via RAC` was refused once and retried automatically, logged as `refused a 170102-byte request as too large; resending smaller (170102 -> 110781 bytes, 116 -> 3 messages)`, and the model answered with the requested marker `COREBOT_BASALT_FIT_OK`. The thread was then restored to `opencode-go/glm-5.3`.

## Limits kept honest

The resend drops the oldest history for that one request; the app keeps the full thread. A refusal that leaves no room for the reserved reply (P >= W) still fails rather than sending a doomed retry. Enlarging the window itself remains the model host's choice: the host could run the model with a larger context, and the reserved reply size comes from the server's reply length default.
