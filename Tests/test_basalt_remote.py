"""Remote Basalt (RAC) guard checks. Every failure must refuse to connect."""
import sys, os, json, pathlib, tempfile, unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'Runtime'))
import basalt_remote as br
from local_trial import TrialError, LocalModel

FP = 'ab' * 32
IMG = '/opt/rac/AI Connector/runtime/pythonw.exe'
KEY = 'k' * 40


@unittest.skipIf(os.name == 'nt', 'POSIX permission fixtures')
class RemoteGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name).resolve()
        env = patch.dict(os.environ, {'LOCALAPPDATA': str(self.base), br.MODE_ENV: br.MODE}); env.start(); self.addCleanup(env.stop)
        self.dir = self.base / 'PurpleIndustries' / 'CoreBot' / 'RemoteBasalt'; self.dir.mkdir(parents=True, mode=0o700)
        self.pin = self.write('pin.json', json.dumps({'schema': 1, 'host_name': 'AI_HOST', 'host_cert_sha256': FP, 'connector_image': IMG}))
        self.key = self.write('session.key', KEY)
        self.sess = self.write('session.json', json.dumps(self.session()))
        self.listener = lambda: {'pid': 42, 'image': IMG, 'started': 1}
        m = patch.object(LocalModel, 'models', return_value=[br.MODEL]); self.models = m.start(); self.addCleanup(m.stop)

    def session(self, **over):
        row = {'schema': 1, 'mode': br.MODE, 'host_cert_sha256': FP, 'model': br.MODEL, 'connector_port': 18080, 'key_file': str(self.dir / 'session.key'), 'issued': 1}
        row.update(over); return row

    def write(self, name, text, mode=0o600):
        p = self.dir / name; p.write_text(text); p.chmod(mode); return p

    def connect(self):
        return br.connect(self.pin, self.sess, self.listener)

    def test_all_checks_pass(self):
        model, ident = self.connect()
        self.assertEqual(model.port, 18080); self.assertEqual(model.token, KEY); self.assertEqual(ident['pid'], 42)

    def test_off_by_default(self):
        with patch.dict(os.environ, {br.MODE_ENV: ''}), self.assertRaises(TrialError):
            self.connect()

    def test_wrong_peer_refused(self):
        self.write('session.json', json.dumps(self.session(host_cert_sha256='cd' * 32)))
        with self.assertRaises(TrialError): self.connect()

    def test_wrong_model_in_session_refused(self):
        self.write('session.json', json.dumps(self.session(model='other-model')))
        with self.assertRaises(TrialError): self.connect()

    def test_live_catalog_must_be_exactly_qwen(self):
        self.models.return_value = [br.MODEL, 'extra']
        with self.assertRaises(TrialError): self.connect()
        self.models.return_value = ['other']
        with self.assertRaises(TrialError): self.connect()

    def test_listener_not_rac_refused(self):
        self.listener = lambda: {'pid': 9, 'image': '/usr/bin/evil', 'started': 1}
        with self.assertRaises(TrialError): self.connect()

    def test_listener_change_after_connect_refused(self):
        model, _ = self.connect()
        state = {'n': 0}
        def flip():
            state['n'] += 1
            return {'pid': 42, 'image': IMG, 'started': 1 if state['n'] == 1 else 2}
        self.listener = flip
        model, _ = self.connect()
        with self.assertRaises(TrialError): model.guard()

    def test_key_file_not_private_refused(self):
        self.key.chmod(0o644)
        with self.assertRaises(TrialError): self.connect()

    def test_pin_not_private_refused(self):
        self.pin.chmod(0o640)
        with self.assertRaises(TrialError): self.connect()

    def test_key_outside_localappdata_refused(self):
        other = tempfile.NamedTemporaryFile('w', delete=False); other.write(KEY); other.close(); os.chmod(other.name, 0o600)
        self.addCleanup(os.unlink, other.name)
        self.write('session.json', json.dumps(self.session(key_file=other.name)))
        with self.assertRaises(TrialError): self.connect()

    def test_bad_key_format_refused(self):
        self.write('session.key', 'short')
        with self.assertRaises(TrialError): self.connect()

    def test_errors_never_contain_key(self):
        self.write('session.json', json.dumps(self.session(host_cert_sha256='cd' * 32)))
        try: self.connect()
        except TrialError as e: self.assertNotIn(KEY, str(e))

    def test_session_id_is_stable_and_keyless(self):
        a = br.session(self.pin, self.sess, self.listener); b = br.session(self.pin, self.sess, self.listener)
        self.assertEqual(a[1], b[1]); self.assertEqual(len(a[1]), 64); self.assertNotIn(KEY, a[1])

    def test_end_session_deletes_key_and_session(self):
        br.end_session(self.sess)
        self.assertFalse(self.key.exists()); self.assertFalse(self.sess.exists())
        br.end_session(self.sess)


class RacStoreTests(unittest.TestCase):
    def setUp(self):
        self.package = tempfile.TemporaryDirectory()
        self.addCleanup(self.package.cleanup)
        self.pin = {'host_cert_sha256': FP, 'connector_image': IMG}
        self.identity = {'pid': 42, 'image': IMG, 'started': 1}
        self.entry = {'host_cert_sha256': FP, 'model': br.MODEL}
        self.store = Mock()
        self.store.entries.return_value = {FP: self.entry}
        self.store.key.return_value = KEY
        scope = patch.dict(os.environ, {br.MODE_ENV: br.MODE})
        scope.start()
        self.addCleanup(scope.stop)

    def connect(self, catalog=None):
        package = SimpleNamespace(ClientStore=lambda _: self.store, default_dir=lambda: self.package.name)
        with (
            patch.dict(sys.modules, {'rac_ai.client_store': package}),
            patch.object(sys, 'path', list(sys.path)),
            patch.object(br, 'load_pin', return_value=self.pin),
            patch.object(br, 'connector_listener', return_value=self.identity),
            patch.object(br, 'load_remote_session', side_effect=AssertionError('Session file access')),
            patch.object(LocalModel, 'models', return_value=catalog or [br.MODEL]),
        ):
            return br.connect_rac_store(self.package.name)

    def test_uses_existing_grant_without_reading_session_files(self):
        model, identity = self.connect()
        self.assertEqual(model.port, br.CONNECTOR_PORT)
        self.assertEqual(identity, self.identity)
        self.store.key.assert_called_once_with(FP)

    def test_revoked_grant_refuses_before_decrypting(self):
        self.entry['revoked'] = True
        with self.assertRaises(TrialError):
            self.connect()
        self.store.key.assert_not_called()

    def test_other_model_on_pinned_relay_refused(self):
        with self.assertRaises(TrialError):
            self.connect(['another-model'])


if __name__ == '__main__':
    unittest.main()
