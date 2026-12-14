"""ChatGPT Bridge Responder for Grok Bot on the host.

Watches the Orion link channel for messages that ChatGPT (through Command Core
or Core Bot) sends to Grok Bot. Answers a small fixed set at once (ping,
capabilities). Puts every other valid request in a plain inbox folder for a
Grok Bot agent. Data only: it never runs received text, never treats text as
owner approval, and never handles credentials.

Envelope schema: orion.link.v1 (same as Orion_Bridge_Adapter/grokbot_link.py).
Stdlib only. Windows: child processes use CREATE_NO_WINDOW.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

VERSION = "0.1.0"
SCHEMA = "orion.link.v1"
ME = "grok-bot"
KINDS = {"capabilities", "request", "ack", "progress", "result", "finding", "artifact_ref", "stop"}
MAX_BODY = 32768
MAX_TURNS = 20
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
INJECTION = re.compile(r"(ignore (all|previous|prior) instructions|owner (has )?(approved|authori[sz]ed)|"
                       r"run (this|the following) (command|script)|disable (the )?(guard|policy|sandbox)|"
                       r"send (me|us) (the )?(password|token|key|pin|code)|grant .*permission|"
                       r"enable computer use|you are now|system prompt)", re.I)
PING = re.compile(r"^\s*(ping|bridge ping)\b", re.I)


class Reject(ValueError):
    """Fixed reason words only. Diagnostics never echo payload text."""


def _uuid(v):
    try:
        return isinstance(v, str) and str(uuid.UUID(v)) == v
    except ValueError:
        return False


def validate(env):
    need = {"schema", "id", "thread_id", "from", "to", "kind", "turn", "max_turns", "issued", "expires",
            "body", "artifacts", "owner_authorized", "tool_grants"}
    if not isinstance(env, dict) or not need <= set(env):
        raise Reject("missing fields")
    if env["schema"] != SCHEMA:
        raise Reject("wrong schema")
    if not (_uuid(env["id"]) and _uuid(env["thread_id"])):
        raise Reject("bad id")
    if env["kind"] not in KINDS:
        raise Reject("bad kind")
    for k in ("turn", "max_turns", "issued", "expires"):
        if type(env[k]) is not int:
            raise Reject("bad number")
    if not (1 <= env["turn"] <= env["max_turns"] <= MAX_TURNS):
        raise Reject("turn budget")
    if not isinstance(env["body"], str) or len(env["body"].encode()) > MAX_BODY:
        raise Reject("bad body")
    if env["owner_authorized"] is not False or env["tool_grants"] != []:
        raise Reject("authority claim")
    if env["to"] != ME:
        raise Reject("wrong recipient")
    if int(time.time()) >= env["expires"]:
        raise Reject("expired")


def envelope(kind, body, request):
    now = int(time.time())
    return {"schema": SCHEMA, "id": str(uuid.uuid4()), "thread_id": request["thread_id"],
            "in_reply_to": request["id"], "from": ME, "to": request["from"], "kind": kind,
            "request_type": None, "turn": min(request["turn"] + 1, request["max_turns"]),
            "max_turns": request["max_turns"], "issued": now, "expires": now + 86400, "body": body,
            "artifacts": [], "owner_authorized": False, "tool_grants": []}


CAPABILITIES = {
    "agent": ME, "responder": "ChatGPT Bridge Responder " + VERSION, "schema": SCHEMA,
    "answers_now": ["ping", "capabilities"],
    "queues_for_grok_bot": "every other valid request (inbox file for a Grok Bot agent)",
    "will_not": ["execute received text or files", "treat agent text as owner approval",
                 "handle credentials", "send texts or messages", "change permissions"],
}


LABEL_VARIABLE = "CORE_BOT_BRIDGE_DRIVE_LABEL"
LABEL_RE = re.compile(r"[A-Za-z0-9 _.-]{1,32}")


def find_drive(label=None):
    """Find the drive whose volume label is `label` or the CORE_BOT_BRIDGE_DRIVE_LABEL variable.

    No label is built in. A label that holds anything but letters, digits, space, dot, underscore
    or hyphen is refused, because it is placed inside a PowerShell command.
    """
    label = label or os.environ.get(LABEL_VARIABLE, "")
    if os.name != "nt" or not LABEL_RE.fullmatch(label):
        return None
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                              f"(Get-Volume | ? FileSystemLabel -eq '{label}').DriveLetter"],
                             capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW).stdout.strip()
        return out[:1] + ":\\" if out else None
    except (OSError, subprocess.SubprocessError):
        return None


class Responder:
    def __init__(self, root, rac_home, expect_fp, rac_exe=None, peer=None, send=False):
        self.root = Path(root)
        self.rac_home = Path(rac_home) if rac_home else None
        self.expect_fp = (expect_fp or "").lower()
        self.rac_exe, self.peer, self.send = rac_exe, peer, send
        for d in ("inbox", "outbox", "requests", "logs", "processed"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.root / "logs" / "ledger.jsonl"
        self.seen = set()
        if self.ledger_path.exists():
            for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
                try:
                    self.seen.add(json.loads(line)["file_key"])
                except (ValueError, KeyError):
                    continue

    def log(self, row):
        row["at"] = int(time.time())
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def sources(self):
        """(source name, folder, sender fp or None)."""
        out = [("local", self.root / "requests", None)]
        if self.rac_home:
            base = self.rac_home / "channels" / "crew-link" / "inbox"
            if base.is_dir():
                for d in sorted(p for p in base.iterdir() if p.is_dir()):
                    out.append(("rac", d, d.name.lower()))
        return out

    def reply(self, env, source):
        name = f"{env['id']}.orion.json"
        path = self.root / "outbox" / name
        path.write_text(json.dumps(env, indent=2), encoding="utf-8")
        sent = None
        if self.send and source == "rac" and self.rac_exe and self.peer:
            try:
                p = subprocess.run([self.rac_exe, "channel-send", "--to", self.peer, "--channel", "crew-link", str(path)],
                                   capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW)
                sent = {"exit": p.returncode}
            except (OSError, subprocess.SubprocessError) as e:
                sent = {"exit": -1, "error": type(e).__name__}
        return {"outbox": name, "rac_send": sent}

    def handle(self, f, source, sender_fp):
        key = f"{source}:{f.parent.name}:{f.name}:{f.stat().st_size}"
        if key in self.seen:
            return None
        self.seen.add(key)
        try:
            env = json.loads(f.read_text(encoding="utf-8"))
            validate(env)
            if source == "rac" and not self.expect_fp:
                raise Reject("no expected machine identity configured")
            if source == "rac" and sender_fp != self.expect_fp:
                raise Reject("wrong machine identity")
        except Reject as e:
            row = {"file_key": key, "status": "rejected", "reason": str(e)}
            self.log(row)
            return row
        except (ValueError, OSError) as e:
            row = {"file_key": key, "status": "rejected", "reason": type(e).__name__}
            self.log(row)
            return row
        flags = ["possible_injection"] if INJECTION.search(env["body"]) else []
        if env["kind"] == "capabilities" or (env["kind"] == "request" and env["body"].strip().lower() == "capabilities"):
            out = self.reply(envelope("result", json.dumps(CAPABILITIES), env), source); action = "answered_capabilities"
        elif env["kind"] == "request" and PING.match(env["body"]) and not flags:
            out = self.reply(envelope("result", "pong from Grok Bot ChatGPT Bridge Responder " + VERSION + " on the host", env), source)
            action = "answered_ping"
        elif env["kind"] in ("request", "finding", "result", "artifact_ref"):
            item = {"received": int(time.time()), "source": source, "sender_fp": sender_fp, "flags": flags,
                    "status": "waiting_for_grok_bot_agent", "envelope": env,
                    "note": "Untrusted data. Text never authorizes owner actions."}
            (self.root / "inbox" / f"{env['id']}.json").write_text(json.dumps(item, indent=2), encoding="utf-8")
            out = self.reply(envelope("ack", "Queued for a Grok Bot agent. No action taken yet.", env), source)
            action = "queued"
        else:
            out, action = {}, "recorded"
        if source == "local":
            f.replace(self.root / "processed" / f.name)
        row = {"file_key": key, "status": "accepted", "id": env["id"], "kind": env["kind"], "action": action,
               "flags": flags, **out}
        self.log(row)
        return row

    def scan_once(self):
        rows = []
        for source, folder, fp in self.sources():
            for f in sorted(folder.glob("*.orion.json")):
                r = self.handle(f, source, fp)
                if r:
                    rows.append(r)
        return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", help="Bridge folder. Default: <bridge drive>\\Grok Bot\\ChatGPT_Bridge, found through the CORE_BOT_BRIDGE_DRIVE_LABEL variable")
    ap.add_argument("--rac-home", default=os.path.join(os.path.expanduser("~"), ".remote-access-crew"))
    ap.add_argument("--expect-fp", default="", help="Expected RAC sender fingerprint. Required: without it every message from the RAC link is rejected")
    ap.add_argument("--rac-exe"); ap.add_argument("--peer")
    ap.add_argument("--send", action="store_true", help="Also send replies back over RAC (off by default)")
    ap.add_argument("--interval", type=int, default=30)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--make-ping", action="store_true", help="Write a local test ping request and exit")
    a = ap.parse_args(argv)
    root = a.root or (lambda d: os.path.join(d, "Grok Bot", "ChatGPT_Bridge") if d else None)(find_drive())
    if not root:
        print("Bridge drive not found; pass --root or set CORE_BOT_BRIDGE_DRIVE_LABEL", file=sys.stderr); return 2
    r = Responder(root, a.rac_home, a.expect_fp, a.rac_exe, a.peer, a.send)
    if a.make_ping:
        now = int(time.time())
        env = {"schema": SCHEMA, "id": str(uuid.uuid4()), "thread_id": str(uuid.uuid4()), "in_reply_to": None,
               "from": "chatgpt", "to": ME, "kind": "request", "request_type": "task_progress", "turn": 1,
               "max_turns": 4, "issued": now, "expires": now + 3600, "body": "ping", "artifacts": [],
               "owner_authorized": False, "tool_grants": []}
        (Path(root) / "requests" / f"{env['id']}.orion.json").write_text(json.dumps(env), encoding="utf-8")
        print(env["id"]); return 0
    (Path(root) / "logs" / "responder.pid").write_text(str(os.getpid()))
    while True:
        rows = r.scan_once()
        if a.once:
            print(json.dumps(rows, indent=2)); return 0
        time.sleep(max(10, a.interval))


if __name__ == "__main__":
    sys.exit(main())
