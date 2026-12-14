"""Native/Swap_Host_Build.ps1 against a throwaway host folder: install with the native module tree, roll back, refuse."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'Native' / 'Swap_Host_Build.ps1'
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW: no console flashes up on the owner's screen


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def swap(*args: str) -> subprocess.CompletedProcess:
    # The result object goes out as JSON so the test reads it without parsing PowerShell's table output.
    command = f"& '{SCRIPT}' {' '.join(args)} | ConvertTo-Json -Compress"
    return subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', command],
                          capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW)


def quoted(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


@unittest.skipUnless(os.name == 'nt', 'Windows host script')
class SwapHostBuildTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='swap-host-'))
        self.host = self.root / 'host'
        write(self.host / 'resources/server/index.js', 'old server')
        write(self.host / 'resources/ui/index.html', 'old ui')
        write(self.root / 'new/server/index.js', 'new server')
        write(self.root / 'new/ui/index.html', 'new ui')
        self.native = self.root / 'native'
        for file in ('@anthropic-ai/claude-agent-sdk/sdk.mjs', '@duckdb/node-api/package.json', '@resvg/resvg-js/package.json'):
            write(self.native / 'node_modules' / file, '{}')
        self.archive = self.root / 'archive'
        self.addCleanup(shutil.rmtree, self.root, True)

    def install(self, native: Path) -> subprocess.CompletedProcess:
        return swap('-HostDir', quoted(self.host), '-Server', quoted(self.root / 'new/server'), '-Ui', quoted(self.root / 'new/ui'),
                    '-Native', quoted(native), '-Commit', 'abcdef1', '-ArchiveRoot', quoted(self.archive))

    def test_install_adds_native_tree_and_rollback_removes_it(self):
        done = self.install(self.native)
        self.assertEqual(done.returncode, 0, done.stderr)
        resources = self.host / 'resources'
        self.assertEqual((resources / 'server/index.js').read_text(encoding='utf-8'), 'new server')
        self.assertTrue((resources / 'duckdb/node_modules/@anthropic-ai/claude-agent-sdk/sdk.mjs').is_file())
        stamp = json.loads((resources / 'server/build-stamp.json').read_bytes())  # bytes: a BOM would fail here
        self.assertEqual(stamp['commit'], 'abcdef1')

        archived = json.loads(done.stdout)['Archived']
        self.assertFalse((Path(archived) / 'duckdb').exists(), 'the first install had no duckdb folder to archive')
        back = swap('-HostDir', quoted(self.host), '-Rollback', quoted(Path(archived)), '-ArchiveRoot', quoted(self.archive / 'second'))
        self.assertEqual(back.returncode, 0, back.stderr)
        self.assertEqual((resources / 'server/index.js').read_text(encoding='utf-8'), 'old server')
        self.assertFalse((resources / 'duckdb').exists())
        self.assertTrue((Path(json.loads(back.stdout)['Archived']) / 'duckdb/node_modules').is_dir())

    def test_archive_root_defaults_to_an_archive_folder_beside_the_host_folder(self):
        done = swap('-HostDir', quoted(self.host), '-Server', quoted(self.root / 'new/server'), '-Ui', quoted(self.root / 'new/ui'),
                    '-Native', quoted(self.native), '-Commit', 'abcdef1')
        self.assertEqual(done.returncode, 0, done.stderr)
        archived = Path(json.loads(done.stdout)['Archived'])
        self.assertEqual(archived.parent.resolve(), (self.root / 'archive').resolve())

    def test_native_tree_without_the_sdk_is_refused_before_anything_moves(self):
        (self.native / 'node_modules/@anthropic-ai/claude-agent-sdk/sdk.mjs').unlink()
        refused = self.install(self.native)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn('claude-agent-sdk', refused.stderr)
        self.assertEqual((self.host / 'resources/server/index.js').read_text(encoding='utf-8'), 'old server')
        self.assertFalse((self.host / 'resources/duckdb').exists())


if __name__ == '__main__':
    unittest.main()
