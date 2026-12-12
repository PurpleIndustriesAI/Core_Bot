import hashlib,json,sys,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from aiohttp import web
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Runtime'))
sys.path.insert(0,str(ROOT/'App'))
from core_bot import Refused
from vault_sync import publish_audit,read_status,REPORT,TTL
from backend.routes import rules_status

class SyncTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.data=self.root/'data';self.data.mkdir()
        self.canonical=self.root/'canonical.json';self.mirror=self.root/'export.json'
        self.row={'id':'R_GEN_001','title':'Private fixture title','path':'General/R_GEN_001.md','rule_text':'Private fixture rule','applies_to':['all'],'updated':'2026-12-08','status':'active','owner_approved':True,'provenance':'owner_direct'}
        self.canonical.write_text(json.dumps({'rules':[self.row]}));self.mirror.write_bytes(self.canonical.read_bytes())
        self.digest=hashlib.sha256(self.canonical.read_bytes()).hexdigest();self.now=int(time.time())
    def sync(self,**overrides):
        return publish_audit(**({'data_dir':self.data,'rules':self.canonical,'rules_export':self.mirror,'revision':'a'*40,'approved_digest':self.digest,'now':self.now}|overrides))
    async def test_healthy_and_text_free(self):
        self.sync();r=read_status(self.data,now=self.now);self.assertEqual(r['status'],'healthy');self.assertEqual(r['approved'],1)
        self.assertNotIn('Private fixture',(self.data/REPORT).read_text())
        async def gate(*_):return None
        v=await rules_status(None,SimpleNamespace(data_dir=self.data,require_owner=gate));self.assertEqual(v.status,200);self.assertEqual(v.headers['Cache-Control'],'no-store');self.assertEqual(json.loads(v.text)['status'],'healthy')
    async def test_drift(self):
        self.mirror.write_text('{"rules":[]}');self.sync();r=read_status(self.data,now=self.now);self.assertEqual(r['status'],'needs_review');self.assertEqual(r['missing'],1)
    async def test_stale(self):
        self.sync();self.assertEqual(read_status(self.data,now=self.now+TTL+1)['status'],'stale')
    async def test_approval_digest_changed(self):
        self.sync();before=(self.data/REPORT).read_bytes();self.canonical.write_text('{"rules":[]}')
        with self.assertRaises(Refused):self.sync()
        self.assertEqual((self.data/REPORT).read_bytes(),before)
    async def test_duplicate_review(self):
        self.row2=self.row|{'id':'R_GEN_002','path':'General/R_GEN_002.md'}
        self.canonical.write_text(json.dumps({'rules':[self.row,self.row2]}));self.mirror.write_bytes(self.canonical.read_bytes())
        self.sync(approved_digest=hashlib.sha256(self.canonical.read_bytes()).hexdigest());r=read_status(self.data,now=self.now);self.assertEqual(r['duplicates'],1);self.assertEqual(r['status'],'needs_review')
    async def test_denied(self):
        self.sync()
        async def gate(*_):return web.json_response({'error':'denied'},status=403)
        self.assertEqual((await rules_status(None,SimpleNamespace(data_dir=self.data,require_owner=gate))).status,403)
        self.assertEqual((await rules_status(None,SimpleNamespace(data_dir=self.data))).status,403)
    async def test_missing(self):
        self.assertEqual(read_status(self.data)['status'],'not_connected')
    async def test_malformed(self):
        (self.data/REPORT).write_text('{"schema":1,"authority":"diagnostic_only","revision":"secret"}')
        async def gate(*_):return None
        self.assertEqual((await rules_status(None,SimpleNamespace(data_dir=self.data,require_owner=gate))).status,409)
    async def test_future(self):
        self.sync(now=self.now+100)
        with self.assertRaises(Refused):read_status(self.data,now=self.now)
    async def test_symlink(self):
        try:(self.data/REPORT).symlink_to(self.canonical)
        except OSError:self.skipTest('Symlink creation needs Developer Mode or SeCreateSymbolicLinkPrivilege on Windows')
        with self.assertRaises(Refused):self.sync()
        with self.assertRaises(Refused):read_status(self.data,now=self.now)
    async def test_no_echo(self):
        self.sync();p=self.data/REPORT;j=json.loads(p.read_text());j['audit']['arbitrary']='private';p.write_text(json.dumps(j));self.assertNotIn('private',json.dumps(read_status(self.data,now=self.now)))
