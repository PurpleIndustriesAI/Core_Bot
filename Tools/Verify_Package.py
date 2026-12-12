"""Verify this unchanged distribution and run local tests. No network or installs."""
from pathlib import Path
import hashlib
import os
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def verify():
    expected = {}
    for line in (ROOT / 'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'([a-f0-9]{64})  (.+)', line)
        if not match:
            raise SystemExit('Malformed integrity manifest')
        value, name = match.groups()
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or name in expected:
            raise SystemExit('Unsafe or duplicate manifest path')
        expected[name] = value
    actual = {}
    for path in ROOT.rglob('*'):
        if path.relative_to(ROOT).parts[0] == '.git':
            continue  # version control data of a clone, not package content
        if path.is_symlink():
            raise SystemExit('Unexpected symbolic link')
        if path.is_file() and path.name != 'SHA256SUMS.txt':
            actual[path.relative_to(ROOT).as_posix()] = digest(path)
    if actual != expected:
        diff = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
        raise SystemExit('Integrity check failed: ' + ', '.join(diff))
    print(f'Integrity: {len(actual)} files matched', flush=True)

if __name__ == '__main__':
    verify()
    node = shutil.which('node')
    if not node:
        raise SystemExit('Node is required for verification; no installation attempted')
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    for args in ([sys.executable,'Tools/Build_App.py'], [node,'--check','App/dist/index.mjs'], [node,'--test','Tests/logic.test.mjs'], [sys.executable,'-W','error::ResourceWarning','-m','unittest','discover','-s','Tests','-v']):
        print('Run:', ' '.join(args[1:]), flush=True)
        subprocess.run(args,cwd=ROOT,env=env,check=True,timeout=180)
    verify()
    print('Offline package verification passed. Live integrations not tested.')
