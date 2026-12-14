"""Guard for a public repository: no private host names, device models, personal paths or real emails.

The patterns use a bracket inside each word, so this file does not match its own patterns.
"""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'.git', 'node_modules', '__pycache__'}
SKIP_NAMES = {'SHA256SUMS.txt', 'pnpm-lock.secured.yaml'}
TEXT_SUFFIXES = {'.py', '.md', '.html', '.json', '.ps1', '.cmd', '.mjs', '.txt', '.patch', '.yaml', '.yml', '.gitignore', '.gitattributes'}

PRIVATE = {
    'private drive label': re.compile(r'S[l]eepyDrago'),
    'private host name': re.compile(r'\bM[i]ku\b', re.IGNORECASE),
    'device model': re.compile(r'Think[P]ad|X[t]reme|RTX ?5[0]70', re.IGNORECASE),
    'private data path': re.compile(r'[V]:[\\/]+(?:Core_Bot|Build|stage)', re.IGNORECASE),
    'personal user path': re.compile(r'[A-Za-z]:[\\/]+Users[\\/]+(?!owner\b|<|%|\$|\{|Public\b|Default\b)[A-Za-z0-9._-]+', re.IGNORECASE),
}
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
EMAIL_OK = re.compile(r'users\.noreply\.github\.com|@example\.(?:com|org|net)|\.example$|\.invalid$|\.test$|^i@izs\.me$', re.IGNORECASE)


def text_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = Path(base) / name
            if name in SKIP_NAMES or (path.suffix.lower() not in TEXT_SUFFIXES and name not in TEXT_SUFFIXES):
                continue
            yield path


class PublicPrivacyTests(unittest.TestCase):
    def scan(self, predicate):
        found = []
        for path in text_files():
            for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                for label, hit in predicate(line):
                    found.append(f'{path.relative_to(ROOT).as_posix()}:{number}: {label}')
        return found

    def test_no_private_names_models_or_personal_paths(self):
        found = self.scan(lambda line: [(label, m) for label, rx in PRIVATE.items() for m in rx.findall(line)])
        self.assertEqual(found, [], 'Replace private details with generic words or <PLACEHOLDER> values')

    def test_no_real_looking_email_addresses(self):
        def bad(line):
            return [('email address', m) for m in EMAIL.findall(line) if not EMAIL_OK.search(m)]
        self.assertEqual(self.scan(bad), [], 'Use an example.com address or a noreply address')


if __name__ == '__main__':
    unittest.main()
