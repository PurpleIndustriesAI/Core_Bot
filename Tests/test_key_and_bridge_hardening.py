"""Key file handling and the ChatGPT bridge responder: nothing secret before the ACL, nothing left behind, fail closed.

These run on every platform: the ACL tool and the RAC link are replaced by fakes.
"""
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Runtime'))
import basalt_remote as br  # noqa: E402


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deliver = load('deliver_remote_basalt_key', 'Native/Deliver_Remote_Basalt_Key.py')
responder = load('chatgpt_bridge_responder_hardening', 'Bridge/chatgpt_bridge_responder.py')


class WritePrivateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_the_key_is_written_only_after_the_acl_is_in_place(self):
        seen = {}

        def fake_acl(path):
            seen['size_when_locked'] = Path(path).stat().st_size

        with mock.patch.object(deliver, 'owner_only', fake_acl):
            deliver.write_private(self.dir / 'session.key', 'secret-value')
        self.assertEqual(seen['size_when_locked'], 0, 'the file must still be empty when its ACL is set')
        self.assertEqual((self.dir / 'session.key').read_text(encoding='utf-8'), 'secret-value')
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ['session.key'])

    def test_when_the_acl_cannot_be_set_no_key_is_written_and_nothing_is_left(self):
        with mock.patch.object(deliver, 'owner_only', side_effect=SystemExit('Could not set an owner only ACL')):
            with self.assertRaises(SystemExit):
                deliver.write_private(self.dir / 'session.key', 'secret-value')
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_a_stale_temp_file_with_old_content_is_replaced_not_reused(self):
        (self.dir / 'session.key.tmp').write_text('old-secret', encoding='utf-8')
        with mock.patch.object(deliver, 'owner_only', lambda path: None):
            deliver.write_private(self.dir / 'session.key', 'new-secret')
        self.assertEqual((self.dir / 'session.key').read_text(encoding='utf-8'), 'new-secret')
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ['session.key'])


class EndSessionTests(unittest.TestCase):
    def test_end_removes_the_key_the_session_and_any_temp_leftovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            folder = base / 'PurpleIndustries' / 'CoreBot' / 'RemoteBasalt'
            folder.mkdir(parents=True)
            names = ('session.json', 'session.key', 'session.key.tmp', 'session.json.tmp')
            for name in names:
                (folder / name).write_text('x', encoding='utf-8')
            (folder / 'pin.json').write_text('{}', encoding='utf-8')
            with mock.patch.dict(os.environ, {'LOCALAPPDATA': str(base)}):
                br.end_session(folder / 'session.json')
                br.end_session(folder / 'session.json')  # safe to call twice
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['pin.json'], 'the owner written pin stays')


def rac_message(**over):
    now = int(time.time())
    row = {'schema': responder.SCHEMA, 'id': str(uuid.uuid4()), 'thread_id': str(uuid.uuid4()), 'from': 'chatgpt',
           'to': responder.ME, 'kind': 'request', 'turn': 1, 'max_turns': 3, 'issued': now, 'expires': now + 600,
           'body': 'please look at this', 'artifacts': [], 'owner_authorized': False, 'tool_grants': []}
    row.update(over)
    return row


class ResponderIdentityTests(unittest.TestCase):
    FP = 'ab' * 32

    def run_responder(self, expect_fp, sender_fp):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inbox = base / 'rac' / 'channels' / 'crew-link' / 'inbox' / sender_fp
            inbox.mkdir(parents=True)
            (inbox / 'one.json').write_text(json.dumps(rac_message()), encoding='utf-8')
            bot = responder.Responder(base / 'bridge', base / 'rac', expect_fp)
            rows = [bot.handle(f, source, fp) for source, folder, fp in bot.sources() if source == 'rac' for f in sorted(folder.glob('*.json'))]
            queued = list((base / 'bridge' / 'inbox').glob('*.json'))
            return rows, queued

    def test_without_an_expected_fingerprint_nothing_from_the_link_is_accepted(self):
        rows, queued = self.run_responder('', self.FP)
        self.assertEqual([r['status'] for r in rows], ['rejected'])
        self.assertEqual(queued, [])

    def test_the_wrong_machine_is_rejected(self):
        rows, queued = self.run_responder(self.FP, 'cd' * 32)
        self.assertEqual([r['reason'] for r in rows], ['wrong machine identity'])
        self.assertEqual(queued, [])

    def test_the_expected_machine_is_accepted(self):
        rows, queued = self.run_responder(self.FP, self.FP)
        self.assertEqual([r['status'] for r in rows], ['accepted'])
        self.assertEqual(len(queued), 1)


if __name__ == '__main__':
    unittest.main()
