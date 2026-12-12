"""Tools/Verify_Package.py must verify package files, not version control data."""
import contextlib
import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / 'Tools' / 'Verify_Package.py'


def load_tool():
    spec = importlib.util.spec_from_file_location('verify_package_under_test', TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VerifyIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tool = load_tool()
        self.tool.ROOT = self.root
        (self.root / 'a.txt').write_bytes(b'alpha\n')
        digest = hashlib.sha256(b'alpha\n').hexdigest()
        (self.root / 'SHA256SUMS.txt').write_text(f'{digest}  a.txt\n', encoding='utf-8', newline='\n')

    def run_verify(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.tool.verify()
        return out.getvalue()

    def test_matching_files_pass(self):
        self.assertIn('Integrity: 1 files matched', self.run_verify())

    def test_changed_file_fails(self):
        (self.root / 'a.txt').write_bytes(b'changed\n')
        with self.assertRaises(SystemExit) as caught:
            self.run_verify()
        self.assertIn('a.txt', str(caught.exception))

    def test_extra_file_fails(self):
        (self.root / 'extra.txt').write_bytes(b'x')
        with self.assertRaises(SystemExit) as caught:
            self.run_verify()
        self.assertIn('extra.txt', str(caught.exception))

    def test_git_metadata_folder_is_not_package_content(self):
        git = self.root / '.git'
        (git / 'objects').mkdir(parents=True)
        (git / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
        (git / 'objects' / 'pack.idx').write_bytes(b'\x00\x01')
        self.assertIn('Integrity: 1 files matched', self.run_verify())

    def test_a_git_named_folder_below_the_root_is_still_checked(self):
        nested = self.root / 'sub' / '.git'
        nested.mkdir(parents=True)
        (nested / 'config').write_bytes(b'x')
        with self.assertRaises(SystemExit):
            self.run_verify()


if __name__ == '__main__':
    unittest.main()
