import sys, unittest, tempfile, pathlib, json, os, hashlib
from unittest.mock import patch, Mock
from types import SimpleNamespace
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'Runtime'))
sys.path.insert(0,str(root/'App'))
import basalt_connection as bc
from local_trial import TrialError,LocalHTTPError
from backend import basalt_routes as br
from backend.local_trial import TrialError as BackendError
PEER={'pid':77,'image':'fixture/basalt','started':'123'}
KEY='a'*32
CID='a'*64

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=pathlib.Path(self.tmp.name).resolve();self.key=self.folder/'api.key';self.key.write_text(KEY);self.key.chmod(0o600)
        self.ref=self.folder/'session.json';self.ref.write_text(json.dumps({'schema':1,'peer':PEER,'key_file':str(self.key)}));self.ref.chmod(0o600)
    def test_reuses_exact_reference(self):
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER):
            model,cid=bc.load_session();self.assertEqual(model.port,8080);self.assertEqual(model.token,KEY);self.assertEqual(len(cid),64)
    def test_stale_reference_no_key_read(self):
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value={**PEER,'started':'new'}),patch.object(bc,'read_private',wraps=bc.read_private) as read:
            with self.assertRaises(TrialError):bc.load_session()
            self.assertEqual(read.call_count,1)
    def test_guard_rejects_changed_listener(self):
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER) as ident:
            model,_=bc.load_session();ident.return_value={**PEER,'started':'new'}
            with self.assertRaises(TrialError):model.models()
    def test_no_secret_scanning_when_missing(self):
        self.ref.unlink()
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity') as ident:
            with self.assertRaises(TrialError):bc.load_session()
            ident.assert_not_called()
    def test_invalid_key_format(self):
        self.key.write_text('not-a-secret-file')
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER),self.assertRaises(TrialError):bc.load_session()
    @unittest.skipUnless(os.name=='nt','Windows ACL fixture')
    def test_other_principal_refused(self):
        # OWNER RIGHTS, SYSTEM and Administrators are accepted; any other grant (here Everyone) is still refused.
        import subprocess
        subprocess.run(['icacls',str(self.ref),'/grant','*S-1-1-0:R'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER),self.assertRaises(TrialError):bc.load_session()
    @unittest.skipIf(os.name=='nt','POSIX mode fixture')
    def test_public_key_file_refused(self):
        self.key.chmod(0o644)
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER),self.assertRaises(TrialError):bc.load_session()
    def test_link_refused(self):
        other=self.folder/'other';other.write_text(KEY);self.key.unlink()
        try:self.key.symlink_to(other)
        except OSError:self.skipTest('Symlink creation not available')
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER),self.assertRaises(TrialError):bc.load_session()
    def test_connect_requires_auth_and_exact_model(self):
        model=Mock();model.models.return_value=[bc.MODEL];anonymous=Mock();anonymous.models.side_effect=LocalHTTPError(401)
        with patch.object(bc,'load_session',return_value=(model,CID)),patch.object(bc,'LocalModel',return_value=anonymous):
            self.assertEqual(bc.connect(),(model,CID))
            anonymous.models.side_effect=None;anonymous.models.return_value=[bc.MODEL]
            with self.assertRaises(TrialError):bc.connect()
            anonymous.models.side_effect=LocalHTTPError(403);model.models.return_value=['other']
            with self.assertRaises(TrialError):bc.connect()
    def test_auth_failure_no_alternative(self):
        model=Mock();model.models.side_effect=LocalHTTPError(401);anonymous=Mock();anonymous.models.side_effect=LocalHTTPError(401)
        with patch.object(bc,'load_session',return_value=(model,CID)),patch.object(bc,'LocalModel',return_value=anonymous),self.assertRaises(LocalHTTPError):bc.connect()
        model.models.assert_called_once()

    def test_register_existing_schema_no_key_copy(self):
        model=Mock();model.token=KEY;cid=hashlib.sha256(json.dumps(PEER,sort_keys=True).encode()).hexdigest()
        with patch.object(bc,'reference',return_value=self.ref),patch.object(bc,'identity',return_value=PEER),patch.object(bc,'connect',return_value=(model,cid)):
            self.assertEqual(bc.register_session(self.key),(model,cid));record=json.loads(self.ref.read_text());self.assertEqual(record['peer'],PEER);self.assertEqual(record['key_file'],str(self.key));self.assertNotIn(KEY,self.ref.read_text())

class AppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.allow=True
        async def gate(*_):return None if self.allow else web.json_response({'error':'denied'},status=403)
        ctx=SimpleNamespace(require_owner=gate)
        async def conn(r):return await br.basalt_connect(r,ctx)
        async def chat(r):return await br.basalt_chat(r,ctx)
        app=web.Application();app.router.add_post('/connect',conn);app.router.add_post('/chat',chat)
        self.client=TestClient(TestServer(app));await self.client.start_server();self.addAsyncCleanup(self.client.close)
    async def test_owner_gate_before_session_access(self):
        self.allow=False
        with patch.object(br,'connect') as connect,patch.object(br,'load_session') as load:
            self.assertEqual((await self.client.post('/connect',json={})).status,403);self.assertEqual((await self.client.post('/chat',json={})).status,403)
            connect.assert_not_called();load.assert_not_called()
    async def test_chat_roundtrip_and_no_credential_return(self):
        model=Mock();model.chat.return_value='fixture answer'
        with patch.object(br,'connect',return_value=(model,CID)),patch.object(br,'load_session',return_value=(model,CID)):
            connect=await self.client.post('/connect',json={});self.assertEqual(connect.status,200);data=await connect.json();self.assertFalse(data['inference_verified'])
            r=await self.client.post('/chat',json={'connection_id':data['connection_id'],'messages':[{'role':'user','content':'hello'}]});self.assertEqual(r.status,200);reply=await r.json();self.assertEqual(reply['content'],'fixture answer');self.assertNotIn('token',reply);model.chat.assert_called_once();self.assertEqual(model.chat.call_args.args[0],br.MODEL)
    async def test_changed_session_blocks_chat(self):
        model=Mock()
        with patch.object(br,'load_session',return_value=(model,'b'*64)):
            r=await self.client.post('/chat',json={'connection_id':CID,'messages':[{'role':'user','content':'hello'}]});self.assertEqual(r.status,409);model.chat.assert_not_called()
    async def test_invalid_payload_never_dispatches(self):
        with patch.object(br,'load_session') as load:
            for bad in [{'connection_id':CID,'messages':[{'role':'system','content':'x'}]},{'connection_id':CID,'messages':[{'role':'user','content':'x'*25000}]},{'connection_id':CID,'messages':[{'role':'user','content':'hi'}],'url':'https://example.test'}]:
                self.assertEqual((await self.client.post('/chat',json=bad)).status,400)
            load.assert_not_called()
    async def test_busy_no_second_inference(self):
        br._lock.acquire()
        try:
            with patch.object(br,'connect') as connect:
                self.assertEqual((await self.client.post('/connect',json={})).status,409);connect.assert_not_called()
        finally:br._lock.release()
    async def test_failure_is_sanitized(self):
        with patch.object(br,'connect',side_effect=RuntimeError('secret exception')):
            r=await self.client.post('/connect',json={});self.assertEqual(r.status,409);self.assertNotIn('secret exception',await r.text())
