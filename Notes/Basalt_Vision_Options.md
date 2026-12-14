# Basalt vision options: OCR and OpenCV in front of RAC

December 12, 2026, early hours. Scope: image-bearing chat turns for `Basalt via RAC`, a local vision relay, and the Basalt model catalog's context window. No pairing, credentials or host model change.

## What was built

The paired host updated its Basalt server: `qwen4-35b-a3b` now takes images natively, and the RAC AI bridge catalog advertises `owned_by: "basalt"` rows with `meta.n_ctx: 102400` (the real serving window, up from the 32768 seen on 11 December). Core Bot reads both: `Native/Basalt_Model_Catalog.patch` teaches `advertisedContextWindow` the `meta.n_ctx` field of a basalt-served row, so the instance's model entry carries the window without any refusal having to teach it.

On top of that, three ways for a bot to handle an image on Basalt, as model options:

- **`qwen4-35b-a3b`** on `Basalt via RAC`: the model sees the image itself. Verified live through the app: an uploaded test image was read natively and answered exactly.
- **`qwen4-35b-a3b-ocr`** and **`qwen4-35b-a3b-opencv`** on the new `Basalt Vision via RAC` instance: `Native/Basalt_Vision_Relay.py`, a loopback relay (127.0.0.1:48769) in front of the bridge. The `-ocr` option replaces each image with the text Windows OCR reads from it (the built-in `Windows.Media.Ocr` engine, no external binary, downsampled to the engine's pixel limit); the `-opencv` option replaces each image with a bounded structural description from OpenCV (dimensions, brightness and contrast, edge coverage, sharpness, brightness by thirds, dominant colors, frontal face presence). The rewritten text-only request is forwarded to the bridge and answered by the same Basalt model.

The relay stores no credential: the caller's Authorization header is passed through untouched. Images are never sent upstream on the `-ocr` and `-opencv` paths, and a remote image URL is never fetched; only `data:` images pasted into the chat are examined. Caps: 8 MB and 8 images per request, 900 characters of facts per image. The desktop launcher starts the relay next to the connector and stops it with the server; its log is `<DATA_ROOT>\Core_Bot_Trial_Data\basalt-vision.log`.

## Why a relay instead of a source change

Core Bot already routes image-bearing turns that follow a bot's model through the bot's image model, and any OpenAI-compatible loopback endpoint is treated as image-capable and local (proactive context folding, `servesLocalModel`). A relay in front of the bridge therefore needed no Core Bot source change to offer the options as models, keep their catalog up to date (the relay mirrors the upstream catalog and appends its variants), and carry each option's `n_ctx`. The alternative, teaching the chat runtime to run local OCR per model, would have touched the turn path for every provider.

## Verification

- Direct against the bridge through the relay: the catalog serves the three options with `n_ctx 102400`; the `-ocr` request answered with the image's text; the `-opencv` request answered with an accurate structural description.
- Through the app, on the live Website Bot conversation: the thread was switched to each option; the OCR turn answered `COREBOTVISION TEST 12345` from an uploaded image; the OpenCV turn described the image's structure; the native option on `Basalt via RAC` read the image itself. The thread was restored to `opencode-go/glm-5.3`.
- `Tests/test_basalt_vision_relay.py`: 8 tests, all passing offline. They cover the catalog transform, both request rewrites, the never-fetch rule for remote image URLs, broken and over-limit images, the OpenCV fact bound, and the lower case header forwarding that Node clients use.
- Compaction on both instances: with the window declared by the catalog, the long conversation's turns now fold before sending. The 12 December Basalt turn on the 47k-token thread completed with no refusal logged, where 11 December needed one refused request before the retry.
- The launcher was restarted through its stop flag: it started the relay itself (`windows ocr=yes` in the relay log, port 48769 owned by the launcher's child) and both Basalt instances came back `available` with the correct window.

## Honest limits

OCR quality is Windows' engine on the pasted image: it read the test image's text but drops inter-word spacing for the default bitmap font; noisy handwriting or photos of screens may read worse than the native model vision. The OpenCV option is structure, not semantics: it says what the image looks like, not what objects mean. Both options see only what one image contains; multi-image turns are examined one at a time in order. The native option sends the image onward through the RAC bridge to the paired host, as the model requires; the OCR and OpenCV options do not.
