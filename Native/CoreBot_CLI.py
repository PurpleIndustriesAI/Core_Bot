from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    if not arguments:
        arguments = ["open"]
    if arguments in (["open"], ["pair", "--open"]):
        desktop = os.environ.get("COREBOT_DESKTOP_LAUNCHER")
        if desktop and Path(desktop).is_file():
            runtime = Path(sys.executable).with_name("pythonw.exe")
            args = [str(runtime), desktop]
            if arguments[0] == "pair":
                args.append("--sign-in")
            else:
                args.append("--desktop")
            subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return 0
        if arguments == ["open"]:
            arguments = ["start", "--local"]
        else:
            print("Run corebot pair on the Core Bot server and open the link it prints.", file=sys.stderr)
            return 2

    source = Path(os.environ.get("COREBOT_SOURCE", ROOT.parent / "OpenMausBot_Source"))
    bundle = Path(os.environ.get("COREBOT_SERVER_DIR", source / "dist-server"))
    entry = bundle / "openmausbot.js"
    node = shutil.which("node")
    if not node or not entry.is_file():
        print("Core Bot needs Node 24 or newer and a built native source checkout.", file=sys.stderr)
        return 2
    env = os.environ.copy()
    env["OMB_CLI_PREFIX"] = "corebot"
    for name in ("URL", "TOKEN"):
        if value := env.get("COREBOT_" + name):
            env["OPENMAUSBOT_" + name] = value
    env.setdefault("OMB_PORT", env.get("COREBOT_PORT", "5199"))
    if env.get("COREBOT_DATA_DIR"):
        env["OMB_DATA_DIR"] = env["COREBOT_DATA_DIR"]
    return subprocess.call([node, str(entry), *arguments], cwd=source, env=env)


if __name__ == "__main__":
    sys.exit(main())
