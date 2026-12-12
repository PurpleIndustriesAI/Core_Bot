"""Assemble a portable Windows host from reviewed Core Bot build outputs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from Windows_Icon import set_executable_icon


def sha256(path):
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def stage(source, archive, ui, server, destination):
    source = source.resolve(strict=True)
    ui = ui.resolve(strict=True)
    server = server.resolve(strict=True)
    electron = source / "node_modules" / "electron"
    manifest = json.loads((source / "package.json").read_bytes())
    version = json.loads((electron / "package.json").read_bytes())["version"]
    package_name = f"electron-v{version}-win32-x64.zip"
    checksums = json.loads((electron / "checksums.json").read_bytes())
    if archive.name != package_name or sha256(archive) != checksums[package_name]:
        raise ValueError("The Electron archive does not match the locked Windows build")

    cua = source / "dist-native" / "cua-win32-x64"
    items = (
        (source / "electron", "app/electron"),
        (ui, "ui"),
        (server, "server"),
        (source / "skills", "skills"),
        (cua / "cua-driver.exe", "cua-driver.exe"),
        (cua / "cua-driver-background.exe", "cua-driver-background.exe"),
        (cua / "cua-sdk", "cua-sdk"),
        (source / "LICENSE", "licenses/OpenMausBot-LICENSE.txt"),
        (source / "NOTICE", "licenses/OpenMausBot-NOTICE.txt"),
    )
    optional = (
        (source / "dist-companion", "companion"),
        (source / "dist-native/android-platform-tools", "android-platform-tools"),
        (source / "dist-native/browser/win32-x64", "browser"),
        (source / "dist-native/cloudflared/win32-x64/cloudflared.exe", "cloudflared.exe"),
        (source / "dist-native/duckdb/win32-x64/node_modules", "duckdb/node_modules"),
    )
    artifacts = (ui / "index.html", ui / "app-icon-512.png", server / "desktop-entry.mjs", server / "index.js")
    for artifact in artifacts:
        if not artifact.is_file():
            raise ValueError(f"Missing build artifact {artifact.name}")
    for path, _ in items:
        if not path.exists():
            raise ValueError(f"Missing Windows package resource {path.name}")

    destination.mkdir()
    with zipfile.ZipFile(archive) as packaged_electron:
        packaged_electron.extractall(destination)
    executable = destination / "Core Bot.exe"
    (destination / "electron.exe").rename(executable)
    set_executable_icon(executable, Path(__file__).with_name("Branding") / "Core_Bot.ico")
    resources = destination / "resources"
    (resources / "default_app.asar").unlink()
    for path, target in (*items, *(item for item in optional if item[0].exists())):
        output = resources / target
        if path.is_dir():
            shutil.copytree(path, output)
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)
    notices = source / "third_party"
    for pattern in ("**/LICENSE*", "**/NOTICE*", "cloudflared/README.md"):
        for path in notices.glob(pattern):
            if path.is_file():
                output = resources / "licenses" / "third_party" / path.relative_to(notices)
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, output)

    app = resources / "app"
    locales = app / "src" / "locales"
    locales.mkdir(parents=True)
    for locale in (source / "src" / "locales").glob("*.json"):
        shutil.copyfile(locale, locales / locale.name)
    shutil.copyfile(ui / "app-icon-512.png", app / "electron" / "resources" / "app-icon.png")
    (app / "package.json").write_text(json.dumps({
        "name": "core-bot",
        "productName": "Core Bot",
        "version": manifest["version"],
        "main": "electron/main.mjs",
        "private": True,
    }) + "\n", encoding="utf-8")
    return executable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "archive", "ui", "server", "destination"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    opts = parser.parse_args()
    print(stage(opts.source, opts.archive, opts.ui, opts.server, opts.destination))


if __name__ == "__main__":
    main()
