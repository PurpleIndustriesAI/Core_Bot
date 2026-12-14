# Recovery and verification, December 10, 2026

Model: GPT-6.2 (development notes only). The owner requested recovery, secure and simple code, local Qwen 35B instructions, native Agent Cursor integration and a trial package.

## Provenance

Recovered the latest located archive Core_Bot_0.4.2_Integration.zip from the owner's file library, not a reconstruction from descriptions. Original SHA256: 6c105730477573c8e6ac166e29927e71b46da224e1d98de59f7691754b0256db. The original archive passed its complete integrity check, 152 Python tests and 18 JavaScript tests. It was preserved unchanged. New work builds on that source.

Source contracts inspected through the authenticated GitHub connector:

* Command Core native SDK documentation: https://github.com/PurpleIndustriesAI/the private host workspace/blob/main/docs/app-kit/getting-started.md . The documented openChat supports slotKey plus message and autoSend false, and app navigation accepts host routes.
* Crew Agent Cursor manifest: https://github.com/PurpleIndustriesAI/CommandCoreApp_core_agent_cursor/blob/main/app.json . Version 0.1.7, actual route /apps/crew-agent-cursor, native MCP server and skill registration.
* Crew Agent Cursor skill: https://github.com/PurpleIndustriesAI/CommandCoreApp_core_agent_cursor/blob/main/skills/crew-agent-cursor/SKILL.md . Requires registered status, fresh target snapshot, allowed indices, owner permissions and actual effect verification.
* Orion Bridge source: https://github.com/PurpleIndustriesAI/CommandCoreApp_orion_bridge/blob/main/backend/routes_live.py . Existing chat and relay routes observed. No verified general artifact transport was established by this inspection.

## Implemented

Existing app and runtime remain. New local inference trial uses explicit numeric loopback, a live model catalog, exact selected and returned model identifier, bounded request and reply, no redirects or cloud fallback, no execution, no model supplied URLs, no tool calling, and reviewed local text import. It never downloads an executable or runs imported content. Context budget is 24,000 characters, not a 400K token context claim. The server itself must be trusted and configured for local inference. The folder import assumes a private owner controlled folder with no untrusted concurrent writers; it is not a filesystem sandbox.

Native Agent Cursor handoff opens the existing app route and prepares an unsent request in the confirmed native bot slot. No new API permission, direct MCP backend, global trust, input injection or duplicated service. This is a native navigation and draft integration, not a live cursor execution certification. Existing native agent and registered tool gates remain the authority. User must review and send the draft. Added focused agent instructions, Windows interactive launchers and categorized index. Noninteractive installation is not attempted. Existing generated source copies are rebuilt by the existing build utility, with explicit LF output to avoid Windows newline drift. Windows execution is not verified.

## Actual tests

Linux container, Python 3.13.5, Node 22.16.0, existing aiohttp 3.13.3. Baseline 170 tests. Updated suite: 165 Python and 20 JavaScript tests (185 total) passed with ResourceWarning promoted to error, syntax check and build. Added actual local HTTP fixture checks for catalog, selected model, mismatched response identity, denied requests, redirects, context bound, tool response refusal, approved file digest, traversal and reserved names, symbolic link and size rejection, plus an interactive CLI subprocess roundtrip. Native draft logic tested in JavaScript. No actual model, desktop, or live Command Core app was available. No benchmark of actual Qwen inference was performed. See adjacent logs. The verification command in a clean archive also checks integrity before and after rebuilding and tests.

## Security and release gates

No actual Agent Cursor tools were exposed to this chat. Its repository skill was inspected; no native cursor call, Windows test or permission change was performed. Basalt was previously reported as interactive CLI only, so API readiness is not established. Auth Sentinel registration, actual ChatGPT Classic conversation and artifact transport, Remote Access Core authorization, native provider registration and Windows live trial remain pending. No full upstream OpenMausBot fork was recovered, and Rust migration is still local. Preserve upstream license review gate. Existing mailbox is only advisory. No unattended scheduling or public network listener was added.

GitHub reads worked. No standalone Core_Bot repository was returned by the earlier searches. Direct Git ls-remote to the intended repository failed with Could not resolve host: github.com; gh is unavailable in this container. The previously reviewed connector commit contract cannot guarantee required author and committer identity. No repository was created or pushed and no GitHub Actions were used. Do not create a second project to work around an unavailable remote.

## Live acceptance sequence

1. On the approved Windows data volume, extract separately and verify. Do not overwrite production.
2. If the actual local model exposes a supported API, use Try_Core_Bot.cmd and enter the real port; choose the model from the returned catalog. Confirm a unique prompt result and local server identity. Otherwise stop at the missing API and use the native app path.
3. In a disposable Command Core gateway install reviewed App, select available provider and verify served model. Open the existing Agent Cursor settings and use the unsent draft. Verify a harmless reversible native action and resulting frame with registered tools. Permission refusal is a hard stop.
4. Establish actual scoped ChatGPT message and artifact access through a supported interface. Test a unique message and an artifact with matching source and destination hashes, denial and revocation. Register with Auth Sentinel through its supported native interface. Verify RAC paired client permission and revoke. No production claim until these gates pass.
