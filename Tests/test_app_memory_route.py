import asyncio,json,sys,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from aiohttp import web
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'App'))
from backend.routes import memory_status,register_routes
from backend.memory_catalog import MemoryCatalog
SLOT='corebot_'+'a'*32
class AppMemoryRouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def request(self,slot=SLOT):return SimpleNamespace(match_info={'slot':slot})
    async def test_no_owner_gate(self):
        r=await memory_status(self.request(),SimpleNamespace(data_dir=self.root));self.assertEqual(r.status,403)
    async def test_denied(self):
        async def gate(*_):return web.json_response({'error':'denied'},status=403)
        r=await memory_status(self.request(),SimpleNamespace(data_dir=self.root,require_owner=gate));self.assertEqual(r.status,403)
    async def test_missing_and_invalid(self):
        async def gate(*_):return None
        ctx=SimpleNamespace(data_dir=self.root,require_owner=gate)
        self.assertEqual(json.loads((await memory_status(self.request(),ctx)).text)['status'],'not_connected')
        self.assertEqual((await memory_status(self.request('../secret'),ctx)).status,400)
        self.assertFalse((self.root/'catalogs').exists())
    async def test_owner_read_counts_not_text(self):
        async def gate(*_):return None
        folder=self.root/'catalogs';folder.mkdir();c=MemoryCatalog(folder/(SLOT+'.sqlite3'),scope=SLOT)
        c.replace_snapshot(source='native',revision='s1',expected_revision=None,rows=[dict(id='one',kind='fact',category='general',tags=['fixture'],excerpt='synthetic private content',revision='r1',observed_at=int(time.time()))],complete=True)
        ctx=SimpleNamespace(data_dir=self.root,require_owner=gate)
        r=await memory_status(self.request(),ctx);v=json.loads(r.text);self.assertEqual(r.status,200);self.assertEqual(v['audit']['records'],1);self.assertFalse(v['live_sync_verified']);self.assertNotIn('synthetic private content',r.text);self.assertEqual(r.headers['Cache-Control'],'no-store')
    async def test_wrong_scope(self):
        async def gate(*_):return None
        folder=self.root/'catalogs';folder.mkdir();MemoryCatalog(folder/(SLOT+'.sqlite3'),scope='wrong')
        r=await memory_status(self.request(),SimpleNamespace(data_dir=self.root,require_owner=gate));self.assertEqual(r.status,409)
    async def test_routes_are_exact(self):
        self.assertEqual([(r.method,r.path) for r in register_routes(None)],[('GET','/memory/status/{slot}'),('GET','/rules/status'),('POST','/basalt/connect'),('POST','/basalt/chat')])
