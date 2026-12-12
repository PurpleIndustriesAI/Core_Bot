"""Apply Core Bot security overrides to a prepared OpenMausBot checkout.

Edits package.json (exact direct versions) and the overrides block of
pnpm-workspace.yaml. Writes .npmrc for drives without links. Copies the
secured lockfile and applies the source patches in NATIVE_PATCHES that are present.
No network access. Run pnpm install afterwards to refresh the lockfile.
"""
from __future__ import annotations
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _links_supported(folder: Path) -> bool:
    probe = folder / ".core_bot_link_probe"
    link = folder / ".core_bot_link_probe_2"
    try:
        probe.write_bytes(b"x")
        os.link(probe, link)
        return True
    except OSError:
        return False
    finally:
        for p in (link, probe):
            try:
                p.unlink()
            except OSError:
                pass


# Source patches against the pinned revision, applied in this order. Basalt_Context_Refusal resends a turn Basalt
# refuses for its context window; Basalt_Model_Catalog reads Basalt's serving window from the bridge catalog.
# Browser_Reliability keeps the live browser panel typing through a frozen server, stops the PATH scan that froze it,
# gives uploads a deadline and keeps website logins out of the mailbox card
# (Notes/Browser_Reliability_2026-12-11.md, Notes/Core_Bot_Live_Failures_2026-12-11.md, Notes/Core_Bot_Readiness_2026-12-12.md).
# Engine_Listing lists every connected engine at the top of the model menu, including those that report no usage
# (Antigravity, Kimi, Basalt), and adds the basalt icon preset the fleet entry uses (Notes/Engine_Listing_2026-12-11.md).
# Core_Awareness gives every turn a capability registry and tool routing table read from runtime state, a persistent
# task ledger fed by runtime events, an idle lease on the shared computer seat, a typed purpose on mailbox cards and an
# owner only reliability report and panel (Notes/Core_Awareness_2026-12-12.md).
# Folder_Lock adds Settings → Privacy and security → Lock Core Bot's folders to this Windows account: the workspace,
# window profile and program folders keep only this account, SYSTEM and Administrators (Notes/Folder_Lock_and_No_Cloud_2026-12-12.md).
# Event_Path_Stall keeps the work every runtime event does small: assignment progress reads only the event thread's open
# rows, and secret masking keeps one frozen value list per bot until the Vault changes (Notes/Event_Path_Stall_2026-12-12.md).
# Notification_Masking masks saved values in every notification before it is kept, put in an inbox or sent to a screen or
# phone, and before any preview cut; it needs Event_Path_Stall before it (same note).
NATIVE_PATCHES = (
    "Tar_8_Migration.patch",
    "Basalt_Context_Refusal.patch",
    "Basalt_Model_Catalog.patch",
    "Browser_Reliability.patch",
    "Engine_Listing.patch",
    "Provider_Presentation.patch",
    "Core_Awareness.patch",
    "Folder_Lock.patch",
    "Event_Path_Stall.patch",
    "Notification_Masking.patch",
)


def apply_native_patches(source: Path, folder: Path = HERE, names: tuple[str, ...] = NATIVE_PATCHES) -> list[str]:
    """Apply each patch present in `folder`, in order. Returns the names applied.

    A Windows checkout of this package can turn a patch into CRLF (core.autocrlf), which git apply refuses
    against the LF pinned source, so the patch goes to git as LF."""
    git = shutil.which("git")
    applied = []
    for name in names:
        patch = folder / name
        if not patch.is_file():
            continue
        text = patch.read_bytes().replace(b"\r\n", b"\n")
        subprocess.run([git, "-c", "safe.directory=*", "apply", "--whitespace=nowarn", "-"], cwd=source, input=text, check=True, timeout=60)
        applied.append(name)
    return applied


def apply(source: Path) -> None:
    cfg = json.loads((HERE / "Security_Overrides.json").read_text(encoding="utf-8"))
    pkg_path = source / "package.json"
    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    for name, version in cfg["dependencies"].items():
        for group in ("dependencies", "devDependencies"):
            if name in pkg.get(group, {}):
                pkg[group][name] = version
    pkg_path.write_text(json.dumps(pkg, indent=2) + "\n", encoding="utf-8")
    ws_path = source / "pnpm-workspace.yaml"
    lines = ws_path.read_text(encoding="utf-8").splitlines()
    try:
        start = lines.index("overrides:")
    except ValueError:
        lines.append("overrides:")
        start = len(lines) - 1
    keys = {("@" + k[1:].split("@")[0]) if k.startswith("@") else k.split("@")[0] for k in cfg["overrides"]}
    # Remove plain overrides that the new set replaces (for example dompurify).
    body = []
    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or lines[end].strip() == ""):
        m = re.match(r'\s+"?(@?[^"@:\s][^"@:]*)"?(?:@[^:]*)?"?\s*:', lines[end])
        if "Core Bot security overrides" in lines[end]:
            pass
        elif not (m and m.group(1) in keys):
            body.append(lines[end])
        end += 1
    added = ["  # Core Bot security overrides (Core_Bot/Native/Security_Overrides.json)."]
    added += [f'  "{k}": {v}' for k, v in cfg["overrides"].items()]
    lines = lines[: start + 1] + added + body + lines[end:]
    ws_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # exFAT has no symlinks, junctions or hard links: flat node_modules, copied files, store inside the project.
    # NTFS keeps the normal pnpm layout.
    if not _links_supported(source):
        (source / ".npmrc").write_text("node-linker=hoisted\npackage-import-method=copy\nsymlink=false\nstore-dir=.pnpm-store\n", encoding="utf-8")
    lock = HERE / "pnpm-lock.secured.yaml"
    if lock.is_file():
        shutil.copyfile(lock, source / "pnpm-lock.yaml")
    apply_native_patches(source)
    print("Security overrides applied:", len(cfg["overrides"]), "overrides,", len(cfg["dependencies"]), "direct pins")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: Apply_Security_Overrides.py <prepared source folder>", file=sys.stderr)
        sys.exit(2)
    apply(Path(sys.argv[1]).resolve(strict=True))
