"""Launch the actual modified native web UI in an isolated local trial.
Requires a reviewed checkout and installed locked dependencies. No auto install.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Runtime'))


def acp_command(python, adapter):
    # Only canonical absolute paths, not arbitrary CLI strings. Quotes preserve spaces.
    paths=[str(Path(x).resolve(strict=True)) for x in (python,adapter)]
    if any(re.search(r'["\r\n\x00&|<>^%!`$;]',p) for p in paths):
        raise ValueError('Use a simple local path for the reviewed ACP adapter')
    return ' '.join('"'+p.replace('\\','/')+'"' for p in paths[:1])+' -I '+ '"'+paths[1].replace('\\','/')+'"'


def trial_env(data_dir, command):
    # No provider secrets passed from ambient environment. ACP reads only the canonical Basalt session itself.
    env={k:v for k,v in os.environ.items() if not re.search(r'TOKEN|SECRET|PASSWORD|API_KEY|ACCESS_KEY|PRIVATE_KEY|^AWS_|^AZURE_|^GH_|^GITHUB_|^OMB_|^CORE_BOT_',k,re.I)}
    env.update(OMB_DATA_DIR=str(data_dir),OMB_DEV_TRUST_LOCAL_BROWSER='0',OMB_OFF_THE_GRID='1',OMB_TELEMETRY='0',OMB_DAILY_CHECKIN='0',DO_NOT_TRACK='1',OMB_DISABLE_ANNOUNCEMENTS='1',CORE_BOT_BASALT_ACP_COMMAND=command)
    return env


def port_free(port):
    with socket.socket() as s:
        try: s.bind(('127.0.0.1',port))
        except OSError: return False
    return True


def fetch_json(port, path):
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with http.open(f'http://127.0.0.1:{port}{path}', timeout=1.5) as response:
        return json.load(response)


def static_ready(port, pid):
    try:
        health = fetch_json(port, '/api/health')
        return health.get('app') == 'openmausbot' and health.get('pid') == pid and health.get('static') is True
    except (OSError, ValueError):
        return False


def start_windows_host(executable, profile, env, port, webhook_port, output, hidden=False):
    """Launch the packaged Electron owner for an existing Core Bot workspace."""
    executable = executable.resolve(strict=True)
    manifest = executable.parent / 'resources' / 'app' / 'package.json'
    if executable.name != 'Core Bot.exe' or json.loads(manifest.read_bytes()).get('productName') != 'Core Bot':
        raise ValueError('Select a packaged Core Bot Windows host')
    options = [str(executable), f'--user-data-dir={profile.absolute()}']
    if hidden:
        options.append('--omb-hidden')
    child_env = {
        **env,
        'CORE_BOT_DESKTOP_PORT': str(port),
        'OMB_WEBHOOK_PORT': str(webhook_port),
    }
    return subprocess.Popen(
        options, cwd=executable.parent, env=child_env, stdin=subprocess.DEVNULL,
        stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT.parent / 'OpenMausBot_Source')
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--port', type=int, default=5199)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--rac-client-package', type=Path, help='Use the existing pinned RAC Client AI credential')
    parser.add_argument('--windows-host', type=Path, help='Open a packaged Core Bot Windows host')
    parser.add_argument('--windows-profile', type=Path, help='Use the existing native desktop profile directory')
    args = parser.parse_args()

    source = args.source.resolve(strict=True)
    if not (source / 'Core_Bot_Addon' / 'UPSTREAM.json').is_file():
        raise RuntimeError('Prepare the native source first')
    if args.windows_host:
        if os.name != 'nt' or not args.data_dir or not args.windows_profile:
            raise ValueError('Use a Windows host with an explicit workspace and desktop profile')
        if not 1024 <= args.port <= 65534:
            raise ValueError('Use a port between 1024 and 65534')
        data = args.data_dir.resolve(strict=True)
        adapter = ROOT / 'Native' / 'Basalt_ACP.py'
        python = Path(sys.executable).with_name('python.exe')
        env = trial_env(data, acp_command(python, adapter))
        if args.rac_client_package:
            package = args.rac_client_package.resolve(strict=True)
            if not (package / 'rac_ai' / 'client_store.py').is_file():
                raise RuntimeError('Choose the existing RAC Client AI package directory')
            env.update(CORE_BOT_BASALT_MODE='rac_remote', CORE_BOT_RAC_CLIENT_PACKAGE=str(package))
        webhook_port = 8800 if args.port == 5199 else args.port + 1
        with (data / 'native-launch.log').open('ab') as output:
            start_windows_host(args.windows_host, args.windows_profile, env, args.port, webhook_port, output,
                               hidden=args.no_browser)
        return
    node = shutil.which('node')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    if not node or int(subprocess.check_output(
        [node, '--version'], text=True, timeout=10, creationflags=flags,
    ).strip().split('.')[0][1:]) < 24:
        raise RuntimeError('Node 24 or newer is required')

    server = source / 'dist-server' / 'index.js'
    web = source / 'dist'
    if not server.is_file() or not (web / 'index.html').is_file():
        raise RuntimeError('Build the native server and UI first. See Native/README.md.')

    port = args.port
    if not 1024 <= port <= 65534:
        raise ValueError('Use a port between 1024 and 65534')
    webhook_port = 8800 if port == 5199 else port + 1
    if not all(port_free(p) for p in (port, webhook_port)):
        raise RuntimeError('A Core Bot port is already in use')

    data = (args.data_dir or source.parent / 'Core_Bot_Trial_Data').absolute()
    if data.exists() and (data.is_symlink() or data.resolve() != data):
        raise RuntimeError('Unsafe trial data directory')
    data.mkdir(mode=0o700, exist_ok=True)

    # Preparing a window is independent of whether the selected provider is online.
    adapter = ROOT / 'Native' / 'Basalt_ACP.py'
    env = trial_env(data, acp_command(sys.executable, adapter))
    env.update(OMB_PORT=str(port), OMB_WEBHOOK_PORT=str(webhook_port), OMB_STATIC_DIR=str(web))
    if args.rac_client_package:
        package = args.rac_client_package.resolve(strict=True)
        if not (package / 'rac_ai' / 'client_store.py').is_file():
            raise RuntimeError('Choose the existing RAC Client AI package directory')
        env.update(CORE_BOT_BASALT_MODE='rac_remote', CORE_BOT_RAC_CLIENT_PACKAGE=str(package))

    print(f'Opening the local Core Bot service on port {port}.', flush=True)
    with (data / 'server.log').open('ab') as output:
        child = subprocess.Popen(
            [node, str(server)], cwd=source, env=env, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, creationflags=flags,
        )
        try:
            timeout = time.monotonic() + 100
            while child.poll() is None and time.monotonic() < timeout:
                if static_ready(port, child.pid):
                    break
                time.sleep(0.35)
            else:
                raise RuntimeError('Core Bot did not serve its built UI. See server.log.')
            if not args.no_browser:
                webbrowser.open(f'http://127.0.0.1:{port}/')
            print(f'Core Bot is ready. Use corebot pair --port {port} if your browser asks for a code.', flush=True)
            raise RuntimeError(f'Core Bot server exited with status {child.wait()}')
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print('Core Bot stopped:', str(error), file=sys.stderr)
        sys.exit(1)
