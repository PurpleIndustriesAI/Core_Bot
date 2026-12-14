"""Start or end a remote Basalt session for Core Bot over Remote Access Core.

start: asks the pinned AI Host, over the RAC paired mutual TLS channel, to
       regenerate this device's API key (one fresh key per Basalt session),
       stores it in the RAC Client store (DPAPI) and writes Core Bot's session
       file and key file under %LOCALAPPDATA% with an owner only ACL.
end:   deletes Core Bot's key file and session file.

Needs the RAC paired AI package (rac_ai) on this PC and this PC paired with the
Host. Never prints, logs or returns the key. Windows only. Run hidden.
Usage: py -3 Deliver_Remote_Basalt_Key.py start --rac-ai <folder holding rac_ai>
       py -3 Deliver_Remote_Basalt_Key.py end
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Runtime'))
import basalt_remote as br  # noqa: E402


def owner_only(path):
    """Remove inherited access and grant only the current user. Hidden icacls."""
    user = os.environ['USERDOMAIN'] + '\\' + os.environ['USERNAME']
    r = subprocess.run(['icacls', str(path), '/inheritance:r', '/grant:r', user + ':F'],
                       capture_output=True, timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if r.returncode != 0:
        raise SystemExit('Could not set an owner only ACL')


def write_private(path, text):
    """Create the file empty, lock its ACL, and only then write the secret into it."""
    tmp = path.with_suffix(path.suffix + '.tmp')
    try:
        try:
            tmp.unlink()  # a leftover from an earlier run is replaced, never reused
        except FileNotFoundError:
            pass
        os.close(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        owner_only(tmp)
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise


def start(rac_ai_dir):
    if os.name != 'nt':
        raise SystemExit('Windows only')
    pin = br.load_pin()
    sys.path.insert(0, str(Path(rac_ai_dir).resolve()))
    from rac_ai.client_identity import ClientIdentity  # reviewed package, Add_Paired_AI_Access 0.1.0
    from rac_ai.client_store import ClientStore, default_dir
    from rac_ai.host_client import HostClient
    store = ClientStore(default_dir())
    entry = store.entries().get(pin['host_cert_sha256'])
    if not entry or entry.get('revoked'):
        raise SystemExit('Pinned Host is not in the RAC Client AI list or is revoked')
    client = HostClient(entry['address'], entry['port'], ClientIdentity.from_client_settings(), pin['host_cert_sha256'])
    info = client.info()
    if info.get('models') != [br.MODEL]:
        raise SystemExit('Host does not share exactly qwen4-35b-a3b')
    key = client.issue_key(regenerate=True)
    store.put(pin['host_cert_sha256'], {'model': br.MODEL}, key=key)
    d = br.folder(); d.mkdir(parents=True, exist_ok=True); owner_only(d)
    kf = d / 'session.key'
    write_private(kf, key)
    del key
    write_private(d / 'session.json', json.dumps({'schema': 1, 'mode': br.MODE, 'host_cert_sha256': pin['host_cert_sha256'],
                                                  'model': br.MODEL, 'connector_port': br.CONNECTOR_PORT,
                                                  'key_file': str(kf), 'issued': int(time.time())}))
    print('Remote Basalt session ready')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['start', 'end'])
    ap.add_argument('--rac-ai')
    a = ap.parse_args()
    if a.action == 'end':
        br.end_session()
        print('Remote Basalt session ended')
    else:
        if not a.rac_ai:
            raise SystemExit('--rac-ai is required')
        start(a.rac_ai)


if __name__ == '__main__':
    main()
