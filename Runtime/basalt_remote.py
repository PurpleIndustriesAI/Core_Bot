"""Opt in remote Basalt over the Remote Access Core paired AI channel.

Off unless CORE_BOT_BASALT_MODE=rac_remote. Basalt stays on 127.0.0.1:8080 on
the AI Host. Core Bot talks only to the local RAC Client connector on
127.0.0.1:18080, which forwards over mutual TLS with the Host certificate pinned
(Remote_Access_Core windows-host/Add_Paired_AI_Access). Every check fails closed.
No key is ever logged, printed or returned to the web UI.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import re
import sys
from pathlib import Path
from local_trial import LocalModel, TrialError
from transports import strict_json
import basalt_connection as bc

MODE_ENV = 'CORE_BOT_BASALT_MODE'
MODE = 'rac_remote'
MODEL = 'qwen4-35b-a3b'
CONNECTOR_PORT = 18080
_FP = re.compile(r'[0-9a-f]{64}')
_KEY = re.compile(r'[A-Za-z0-9_-]{32,128}')
PIN_KEYS = {'schema', 'host_name', 'host_cert_sha256', 'connector_image'}
SESSION_KEYS = {'schema', 'mode', 'host_cert_sha256', 'model', 'connector_port', 'key_file', 'issued'}


def enabled(environ=None):
    return (environ if environ is not None else os.environ).get(MODE_ENV, '') == MODE


def folder():
    if os.name != 'nt':
        raise TrialError('Remote Basalt mode is for Windows only')
    return Path(os.environ['LOCALAPPDATA']) / 'PurpleIndustries' / 'CoreBot' / 'RemoteBasalt'


def local_only(path):
    """Session data must live under %LOCALAPPDATA% on a fixed local NTFS path."""
    p = Path(path).absolute()
    base = Path(os.environ.get('LOCALAPPDATA', '')).absolute() if os.environ.get('LOCALAPPDATA') else None
    if base is None or base not in (p, *p.parents):
        raise TrialError('Remote Basalt files must be under LOCALAPPDATA')
    return p


def load_pin(path=None):
    """Owner written pin of the one allowed Host. Private ACL required."""
    p = local_only(path or folder() / 'pin.json')
    row = strict_json(bc.read_private(p, 4096))
    if not isinstance(row, dict) or set(row) != PIN_KEYS or row['schema'] != 1:
        raise TrialError('Invalid remote Basalt pin')
    if not isinstance(row['host_cert_sha256'], str) or not _FP.fullmatch(row['host_cert_sha256']):
        raise TrialError('Invalid pinned Host fingerprint')
    if not isinstance(row['host_name'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,63}', row['host_name']):
        raise TrialError('Invalid pinned Host name')
    img = row['connector_image']
    if not isinstance(img, str) or not Path(img).is_absolute():
        raise TrialError('Invalid pinned connector program')
    return row


def load_remote_session(path=None):
    p = local_only(path or folder() / 'session.json')
    row = strict_json(bc.read_private(p, 4096))
    if not isinstance(row, dict) or set(row) != SESSION_KEYS or row['schema'] != 1 or row['mode'] != MODE:
        raise TrialError('Invalid remote Basalt session')
    if type(row['connector_port']) is not int or row['connector_port'] != CONNECTOR_PORT:
        raise TrialError('Unexpected connector port')
    if row['model'] != MODEL:
        raise TrialError('Remote session model is not qwen4-35b-a3b')
    if not isinstance(row['host_cert_sha256'], str) or not _FP.fullmatch(row['host_cert_sha256']):
        raise TrialError('Invalid remote Host fingerprint')
    return row


def check_peer(pin, session):
    if not hmac.compare_digest(pin['host_cert_sha256'], session['host_cert_sha256']):
        raise TrialError('Remote Host is not the pinned Host')


def check_connector(pin, listener=None):
    """The 127.0.0.1:18080 listener must be the pinned RAC connector of this user."""
    info = (listener or connector_listener)()
    if not isinstance(info, dict) or set(info) != {'pid', 'image', 'started'}:
        raise TrialError('Cannot verify the RAC connector')
    if os.path.normcase(os.path.normpath(info['image'])) != os.path.normcase(os.path.normpath(pin['connector_image'])):
        raise TrialError('Forwarded listener does not belong to the RAC connector')
    return info


def connector_listener():
    """Windows only: one IPv4 loopback listener on 18080, owned by this user. Reuses the Basalt checks."""
    if os.name != 'nt':
        raise TrialError('Remote Basalt mode is for Windows only')
    pid = bc.windows_listener(CONNECTOR_PORT)
    return _process(pid)


def _process(pid):
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL('kernel32', use_last_error=True)
    a = c.WinDLL('advapi32', use_last_error=True)
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]; k.OpenProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    k.GetCurrentProcess.restype = w.HANDLE
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)]
    a.GetTokenInformation.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
    a.EqualSid.argtypes = [c.c_void_p, c.c_void_p]

    def user(h):
        t = w.HANDLE()
        if not a.OpenProcessToken(h, 0x0008, c.byref(t)):
            raise TrialError('Cannot verify connector user')
        try:
            n = w.DWORD(0); a.GetTokenInformation(t, 1, None, 0, c.byref(n))
            if not 1 <= n.value <= 65536:
                raise TrialError('Cannot verify connector user')
            buf = c.create_string_buffer(n.value)
            if not a.GetTokenInformation(t, 1, buf, n, c.byref(n)):
                raise TrialError('Cannot verify connector user')
            return buf
        finally:
            k.CloseHandle(t)
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        raise TrialError('Cannot verify connector process')
    try:
        if not a.EqualSid(c.cast(user(h), c.POINTER(c.c_void_p))[0], c.cast(user(k.GetCurrentProcess()), c.POINTER(c.c_void_p))[0]):
            raise TrialError('Connector belongs to another user')
        size = w.DWORD(32768); name = c.create_unicode_buffer(size.value); times = [w.FILETIME() for _ in range(4)]
        if not k.QueryFullProcessImageNameW(h, 0, name, c.byref(size)) or not k.GetProcessTimes(h, *[c.byref(t) for t in times]):
            raise TrialError('Cannot verify connector identity')
        return {'pid': pid, 'image': name.value, 'started': (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime}
    finally:
        k.CloseHandle(h)


def read_key(session):
    p = local_only(session['key_file'])
    key = bc.read_private(p, 512).decode('ascii').strip()
    if not _KEY.fullmatch(key):
        raise TrialError('Invalid remote Basalt key format')
    return key


def connect(pin_path=None, session_path=None, listener=None, *, key_provider=None):
    """Fail closed unless every check passes. Returns (LocalModel, connector identity)."""
    if not enabled():
        raise TrialError('Remote Basalt mode is off. Set CORE_BOT_BASALT_MODE=rac_remote to opt in.')
    try:
        pin = load_pin(pin_path)
        if key_provider is None:
            session = load_remote_session(session_path)
            check_peer(pin, session)
        first = check_connector(pin, listener)
        key = read_key(session) if key_provider is None else key_provider(pin)
        if not isinstance(key, str) or not _KEY.fullmatch(key):
            raise TrialError('Invalid remote Basalt key format')

        def guard():
            try:
                again = check_connector(pin, listener)
            except (OSError, ValueError, KeyError, TypeError):
                raise TrialError('RAC connector changed; reconnect') from None
            if again != first:
                raise TrialError('RAC connector changed; reconnect')
        model = LocalModel(CONNECTOR_PORT, key, guard=guard)
        if model.models() != [MODEL]:
            raise TrialError('Remote Host must share exactly qwen4-35b-a3b')
        return model, first
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise TrialError('Remote Basalt checks failed; not connecting') from None


def connect_rac_store(package_dir):
    """Use the current user RAC Client credential without creating a session key file."""
    if not enabled():
        raise TrialError('Remote Basalt mode is off')
    source = str(Path(package_dir).resolve(strict=True))
    if source not in sys.path:
        sys.path.insert(0, source)
    from rac_ai.client_store import ClientStore, default_dir

    def stored_key(pin):
        store = ClientStore(default_dir())
        fingerprint = pin['host_cert_sha256']
        entry = store.entries().get(fingerprint)
        if (not entry or entry.get('revoked') or entry.get('host_cert_sha256') != fingerprint
                or entry.get('model') != MODEL):
            raise TrialError('The pinned Host has no current RAC Client AI grant')
        return store.key(fingerprint)

    return connect(key_provider=stored_key)


def session(pin_path=None, session_path=None, listener=None):
    """Same shape as basalt_connection.load_session: (model, connection_id)."""
    model, ident = connect(pin_path, session_path, listener)
    return model, hashlib.sha256(json.dumps(ident, sort_keys=True).encode()).hexdigest()


def end_session(session_path=None):
    """Delete the per session key and session file and any temp leftovers. Safe to call twice."""
    p = local_only(session_path or folder() / 'session.json')
    try:
        row = load_remote_session(p)
        kf = local_only(row['key_file'])
    except (TrialError, OSError, ValueError, KeyError, TypeError):
        kf = None
    # Also the fixed names in the session folder: a failed or interrupted start can leave a key or a temp file there.
    leftovers = [p.parent / name for name in ('session.key', 'session.key.tmp', 'session.json.tmp')]
    for f in (kf, p, *leftovers):
        if f is not None:
            try:
                f.unlink()
            except FileNotFoundError:
                pass
