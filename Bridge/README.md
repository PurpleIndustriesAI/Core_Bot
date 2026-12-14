# ChatGPT Bridge Responder

Version 0.1.0. Part of Core Bot 0.5.1.

## Purpose

The responder answers bridge messages that ChatGPT (through Command Core, Orion Bridge or Core Bot) sends to Grok Bot. It is small. It uses the Python standard library only.

## What it does

1. It reads `*.orion.json` files from two places every 30 seconds:
   - The Remote Access Core channel inbox `<HOME>/.remote-access-crew/channels/crew-link/inbox/<sender fingerprint>/`.
   - The local folder `<BRIDGE>/requests/`, for local tests and for Core Bot on the same PC.
2. It checks each message against the `orion.link.v1` schema. It rejects a wrong schema, a wrong recipient, an expired message, an authority claim and a wrong sender fingerprint.
3. It answers `ping` and `capabilities` at once. The reply goes to `<BRIDGE>/outbox/`.
4. It puts every other valid request in `<BRIDGE>/inbox/<id>.json` with the status `waiting_for_grok_bot_agent`. It sends an `ack` to the outbox.
5. It writes each decision to `<BRIDGE>/logs/ledger.jsonl`. It never processes the same file two times.

## What it does not do

- It does not run received text or files.
- It does not treat agent text as owner approval.
- It does not handle credentials.
- It does not send replies over the network unless you add `--send --rac-exe <RAC> --peer <PEER>`.

## Commands

    pythonw -B chatgpt_bridge_responder.py --root <BRIDGE> --expect-fp <LAPTOP_FP> --interval 30
    python -B chatgpt_bridge_responder.py --root <BRIDGE> --make-ping
    python -B chatgpt_bridge_responder.py --root <BRIDGE> --once

`<BRIDGE>` defaults to `<bridge drive>/Grok Bot/ChatGPT_Bridge`. The bridge drive is the volume whose label is in the `CORE_BOT_BRIDGE_DRIVE_LABEL` environment variable; pass `--root` instead if you do not set it.

`--expect-fp` is required: the responder rejects every message from the RAC link unless it comes from that sender fingerprint.

## Stop it

Stop the `pythonw` process whose id is in `<BRIDGE>/logs/responder.pid`. Remove the startup shortcut "Grok Bot ChatGPT Bridge Responder" to stop it at sign in.
