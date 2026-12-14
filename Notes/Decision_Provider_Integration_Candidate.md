# Decision provider integration candidate

Status: design handoff, not a deployed feature. Keep main and release checksums unchanged until reviewed integration and verification.

Core Bot should separate its selected reasoning provider from its typed decision provider. Use deterministic workflows and authorized native APIs first; use a local Laya System One adapter for constrained browser decisions and the primary reasoning model for exceptions. The existing Command Core permission broker remains the execution authority. A typed result is not permission.

## Implementation gates

- Inspect the pinned native source, Runtime/transports.py, existing remote inference routes, provider registry and canonical App/Source and App/Backend_Source. Do not edit generated output directly.
- Discover and register a distinct RAC decision capability. Require authenticated paired transport, loopback-only inference, request deadlines, cancellation, and provider identity checks. No public listeners, external fallbacks or raw browser session material.
- Verify the actual installed Laya checkpoint and its /v1/systemone contract. Use reviewed generic control labels and ephemeral candidate IDs, not raw DOM, user-entered values, screenshots or credentials. Validate selected IDs against a fresh snapshot and local permissions. Require an abstain choice and calibrated thresholds.
- Prefer reviewed CLI-Anything harnesses and local WebClaw extraction where their actual capabilities support the operation. No arbitrary shell generation or cloud fallback.
- For repetitive forms, map states, input provenance, duplicates, validation and checkpoints. Require owner review at certification, signing, external submission or other consequential steps. Never infer private facts from model confidence.
- Repair updater configuration only after reproducing the missing-file error in the actual packaged build; distinguish portable and installed builds and validate signed update metadata.
- Review model integrity using content hashes and stable file identity. Investigate Windows handle/path timestamp disagreement without weakening mutation or replacement detection.
- Run synthetic form tests, native Windows acceptance and remote pair tests. Record warm/cold latency, p95, success, retries, fallback and queue behavior. Do not claim live acceptance from fixtures.
- Preserve the current working build, use a reviewed maintenance window and rollback, and regenerate the release manifest only after the full verification suite passes. No GitHub Actions. No private data in commits, examples, logs or release archives.

Upstream references: https://github.com/HKUDS/CLI-Anything ; https://github.com/0xMassi/webclaw ; https://huggingface.co/convaiinnovations/laya ; https://huggingface.co/cklxx/laya-browser ; https://github.com/browser-use/jev-ultrafast .

This public note intentionally contains no personal identifiers, private host details, authenticated workflow records or credentials. It does not include a native patch or prove that any live host was modified.
