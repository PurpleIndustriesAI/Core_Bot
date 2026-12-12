"""Offline regression test for the pinned Core Bot Windows icon."""
import hashlib
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class WindowsIconTests(unittest.TestCase):
    def test_pinned_artwork_and_dimensions(self):
        data = (ROOT / 'Native/Branding/Core_Bot.ico').read_bytes()
        git_blob = b'blob ' + str(len(data)).encode() + b'\0' + data
        self.assertEqual(hashlib.sha1(git_blob).hexdigest(),
                         'deafd8aca63a5901986690a254e5cf9185aa4d76')
        reserved, kind, count = struct.unpack_from('<HHH', data)
        self.assertEqual((reserved, kind, count), (0, 1, 6))
        sizes = set()
        for i in range(count):
            w, h, _, _, _, bits, length, offset = struct.unpack_from('<BBBBHHII', data, 6 + 16*i)
            self.assertEqual(w, h)
            self.assertEqual(bits, 32)
            self.assertGreaterEqual(offset, 6 + 16*count)
            self.assertLessEqual(offset + length, len(data))
            sizes.add(w or 256)
        self.assertEqual(sizes, {16, 32, 48, 64, 128, 256})
