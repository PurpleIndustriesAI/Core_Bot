"""Read only readiness check for a Windows PC that will run Core Bot.

It changes nothing, installs nothing and downloads nothing. It reads tool versions, the drive the
package sits on, whether the app ports are free and, with --remote-basalt, whether the Remote Access
Core connector this PC uses for Basalt is the pinned one. No key or key file is opened.

    py -3 -B Native\\Laptop_Preflight.py [--remote-basalt] [--json]

Exit 0 when nothing failed, 1 otherwise. A WARN does not fail the run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_PYTHON = (3, 11)
MIN_NODE = 24
PNPM = (10, 33, 0)
MIN_FREE_GB = 15
APP_PORTS = (8799, 5199)
CREATE_NO_WINDOW = 0x08000000


@dataclass(frozen=True)
class Result:
    status: str  # PASS, WARN or FAIL
    name: str
    detail: str


def version_of(text: str | None) -> tuple[int, ...] | None:
    match = re.search(r'(\d+)\.(\d+)(?:\.(\d+))?', text or '')
    return tuple(int(part or 0) for part in match.groups()) if match else None


def shown(version: tuple[int, ...] | None) -> str:
    return '.'.join(map(str, version)) if version else 'not found'


def evaluate(facts: dict) -> list[Result]:
    """Every verdict, from facts gathered beforehand, so the rules are testable without this PC."""
    out: list[Result] = []

    def add(ok: bool, name: str, detail: str, warn_only: bool = False) -> None:
        out.append(Result('PASS' if ok else ('WARN' if warn_only else 'FAIL'), name, detail))

    add(facts['windows'], 'Windows', facts['os'])
    add(not facts['admin'], 'Normal user', 'running elevated: run setup from a normal window' if facts['admin'] else 'not elevated', warn_only=True)
    add(tuple(facts['python'][:2]) >= MIN_PYTHON, 'Python', f"{shown(facts['python'])}, need {shown(MIN_PYTHON)} or newer")
    add(facts['git'] is not None, 'Git', shown(facts['git']))
    node = facts['node']
    add(node is not None and node[0] >= MIN_NODE, 'Node', f'{shown(node)}, need {MIN_NODE} or newer')
    add(facts['pnpm'] == PNPM, 'pnpm', f"{shown(facts['pnpm'])}, need exactly {shown(PNPM)}")
    fs = facts['filesystem'] or 'unknown'
    add(fs == 'NTFS', 'Drive format', f'{fs} at {facts["drive"]}: NTFS keeps the normal pnpm layout and fast file checks', warn_only=True)
    add(not facts['removable'], 'Internal drive', 'USB or other removable drive: slow writes there stall the server' if facts['removable'] else 'fixed drive', warn_only=True)
    free = facts['free_gb']
    add(free >= MIN_FREE_GB, 'Free space', f'{free:.1f} GB free, need {MIN_FREE_GB} GB for the source, dependencies and build')
    for port, busy in sorted(facts['ports'].items()):
        add(not busy, f'Port {port}', 'already in use: the launcher refuses occupied ports' if busy else 'free')
    remote = facts.get('remote_basalt')
    if remote is not None:
        add(remote['ok'], 'Remote Basalt', remote['detail'])
    return out


def tool_version(name: str, *args: str) -> tuple[int, ...] | None:
    exe = shutil.which(name)
    if not exe:
        return None
    try:
        done = subprocess.run([exe, *args], capture_output=True, text=True, timeout=30,
                              creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return version_of(done.stdout + done.stderr)


def volume(path: Path) -> tuple[str, str | None, bool]:
    """Drive root, file system name and whether Windows calls it removable, from the Win32 volume calls."""
    anchor = path.anchor or str(path)
    if os.name != 'nt':
        return anchor, None, False
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.GetVolumeInformationW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                          ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
    k32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    name = ctypes.create_unicode_buffer(64)
    ok = k32.GetVolumeInformationW(anchor, None, 0, None, None, None, name, len(name))
    drive_removable = 2
    return anchor, name.value if ok else None, k32.GetDriveTypeW(anchor) == drive_removable or _usb_disk(anchor)


def _usb_disk(anchor: str) -> bool:
    """A USB SSD reports as a fixed drive; the storage bus says USB (IOCTL_STORAGE_QUERY_PROPERTY, BusTypeUsb)."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.CreateFileW('\\\\.\\' + anchor.rstrip('\\'), 0, 3, None, 3, 0, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        return False
    try:
        query = (ctypes.c_ubyte * 12)()  # StorageDeviceProperty, PropertyStandardQuery
        out = (ctypes.c_ubyte * 1024)()
        got = wintypes.DWORD(0)
        ioctl_storage_query_property = 0x2D1400
        if not k32.DeviceIoControl(handle, ioctl_storage_query_property, query, len(query), out, len(out), ctypes.byref(got), None):
            return False
        bus_type_offset, bus_type_usb = 28, 7
        return got.value > bus_type_offset and out[bus_type_offset] == bus_type_usb
    finally:
        k32.CloseHandle(handle)


def is_admin() -> bool:
    if os.name != 'nt':
        return hasattr(os, 'geteuid') and os.geteuid() == 0
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def port_busy(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(('127.0.0.1', port)) == 0


def remote_basalt() -> dict:
    """The owner's pin and the 127.0.0.1:18080 listener, through the same checks a remote Basalt chat runs."""
    sys.path.insert(0, str(ROOT / 'Runtime'))
    try:
        import basalt_remote as br
        from local_trial import TrialError
    except ImportError as error:
        return {'ok': False, 'detail': f'Runtime modules missing: {error.name}'}
    try:
        br.check_connector(br.load_pin())
    except TrialError as error:
        return {'ok': False, 'detail': f'{error}. Pair this PC in Remote Access Core and start its AI connector first'}
    except (OSError, ValueError, KeyError):
        return {'ok': False, 'detail': 'Cannot read the pinned Host. Pair this PC in Remote Access Core first'}
    return {'ok': True, 'detail': 'pinned Host and this user\'s RAC connector on 127.0.0.1:18080'}


def gather(want_remote: bool) -> dict:
    drive, filesystem, removable = volume(ROOT)
    return {
        'windows': os.name == 'nt',
        'os': f'{sys.platform} {os.environ.get("PROCESSOR_ARCHITECTURE", "")}'.strip(),
        'admin': is_admin(),
        'python': tuple(sys.version_info[:3]),
        'git': tool_version('git', '--version'),
        'node': tool_version('node', '--version'),
        'pnpm': tool_version('pnpm', '--version'),
        'drive': drive,
        'filesystem': filesystem,
        'removable': removable,
        'free_gb': shutil.disk_usage(ROOT).free / 1024**3,
        'ports': {port: port_busy(port) for port in APP_PORTS},
        'remote_basalt': remote_basalt() if want_remote else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Read only Core Bot readiness check')
    parser.add_argument('--remote-basalt', action='store_true', help='also check the RAC connector for remote Basalt')
    parser.add_argument('--json', action='store_true', help='print the results as JSON')
    args = parser.parse_args(argv)
    results = evaluate(gather(args.remote_basalt or os.environ.get('CORE_BOT_BASALT_MODE') == 'rac_remote'))
    if args.json:
        print(json.dumps([asdict(result) for result in results], indent=2))
    else:
        for result in results:
            print(f'{result.status:<5} {result.name:<15} {result.detail}')
    failed = sum(result.status == 'FAIL' for result in results)
    if not args.json:
        print('Ready for Setup_Native_Core_Bot.cmd' if not failed else f'{failed} check(s) failed: fix them, then run this again')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
