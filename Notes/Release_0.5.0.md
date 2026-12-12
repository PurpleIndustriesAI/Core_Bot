# Core Bot 0.5.0 native source candidate

## Scope and root cause

The earlier Core Bot packages were integration applications rather than the requested OpenMausBot fork. Recovering old chats and releases confirmed the full source conversion was repeatedly pending. This is a scope failure, not a compression issue. The source checkout is now the primary path; no previous runtime file is deleted.

## Verified source facts

Upstream repository: https://github.com/milind-soni/OpenMausBot
Pinned revision: 551b3a887f8fca2b2302af36e27132512177d92e
Upstream version: 0.1.199. Tree listing contained 11,200 blobs, total 297,131,469 bytes before dependencies and removal of restricted components. Source files were read through the GitHub connector. Direct Git fetch failed with DNS resolution; direct archive retrieval was unavailable. A complete upstream checkout was not acquired. The two modified source files were checked against the exact pinned Git blob hashes and transformed successfully in an isolated fixture. No upstream full typecheck, dependency audit, build or Windows install is claimed.

Source references:
* https://github.com/milind-soni/OpenMausBot/blob/551b3a887f8fca2b2302af36e27132512177d92e/docs/custom-engines.md
* https://github.com/milind-soni/OpenMausBot/blob/551b3a887f8fca2b2302af36e27132512177d92e/LICENSING.md
* https://github.com/milind-soni/OpenMausBot/blob/551b3a887f8fca2b2302af36e27132512177d92e/SECURITY.md

## Decision log

Retain native Electron/React/TypeScript upstream. Do not start a Rust rewrite. Use one custom ACP adapter, no new daemon or database service. The native trial uses the source UI on loopback instead of attempting a signed desktop installer without the complete source or required Node version. The text adapter explicitly cannot use tools. Native tool approval integration is pending. Upstream branding is only partially modified; review all original trademarks and update paths before distribution. Do not ship restricted enterprise code or alter the upstream license. The preparation removes restricted components and hosted workflows from the working tree, not historical commits. A private fork must preserve upstream attribution and licensing.

The upstream security policy documents plaintext per engine environment and config secrets in some cases and a known hosted workspace Slack route gap. No hosted/shared workspace is configured here. Use a local private source trial, do not mount Slack/remote connectors or enable Full access by default. Off the grid, telemetry and daily check in switches are set by the launcher; no network egress audit of the entire upstream app has been performed. The source launcher is not a sandbox and all upstream software still requires review.

## Job transfer

The new owner operated journal records immutable task input digest and owner declared state transitions. No actual hosted Grok Bot task was imported; no source conversation credentials are acquired. Imported text is untrusted. Existing authenticated advisory mailbox and Command Core adapters are preserved. Automatic Grok/ChatGPT Classic post and artifact retrieval still require a real supported authorized connector. Do not confuse native ChatGPT plan inference with reading ChatGPT Classic conversations. No hosted quota bypass.

## Test gates

See Verification_0.5.0.txt for executed local checks. The next acceptance run on the owner's machine must verify the pinned checkout, dependency lock, upstream tests/build, real Basalt text request, authenticated bot session, restart and cancellation. Then test structured tool calls in isolation before mounting authorized tools. Agent Cursor requires registered tools and verified caller identity, ready and not paused, fresh target snapshot and verification. Auth Sentinel registration, RAC sharing, automatic job import, artifact transfer, full native bot control and private publication remain unresolved.

## Development commit

Local commit belongs to the recovered integration project; it is not a commit on a full upstream checkout and not a remote push. The Git bundle contains the actual local history. See GIT_COMMIT.txt in the outer distribution. Use the owner approved Git route after review and never GitHub Actions. No new repo was created.
