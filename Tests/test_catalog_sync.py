import hashlib,json,sys,tempfile,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from catalog_sync import sync_catalog
from memory_catalog import MemoryCatalog
from core_bot import Refused
SLOT='corebot_'+'a'*32
class CatalogSyncTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.data=self.root/'data';self.data.mkdir();self.exp=self.root/'export.json'
        self.payload={'schema':1,'scope':SLOT,'source':'native','revision':'r1','complete':True,'records':[{'id':'id1','kind':'fact','category':'general','tags':['fixture'],'excerpt':'synthetic evidence','revision':'r1','observed_at':int(time.time())}]}
    def sync(self,expected=None,**overrides):
        raw=json.dumps(self.payload).encode();self.exp.write_bytes(raw)
        return sync_catalog(**({'data_dir':self.data,'scope':SLOT,'export_path':self.exp,'approved_digest':hashlib.sha256(raw).hexdigest(),'expected_revision':expected}|overrides))
    def test_import_update(self):
        self.assertEqual(self.sync()['outcome'],'replaced');self.assertEqual(self.sync('r1')['outcome'],'unchanged')
        self.payload['revision']='r2';self.payload['records'][0]['excerpt']='revised evidence';self.assertEqual(self.sync('r1')['outcome'],'replaced')
        c=MemoryCatalog(self.data/'catalogs'/(SLOT+'.sqlite3'),scope=SLOT,read_only=True);self.assertEqual(c.search('revised',authorized_revisions={'native':'r2'})[0]['excerpt'],'revised evidence')
    def test_scope(self):
        self.payload['scope']='corebot_'+'b'*32;self.assertRaises(Refused,self.sync);self.assertFalse((self.data/'catalogs').exists())
    def test_digest(self):
        self.assertRaises(Refused,self.sync,approved_digest='0'*64)
    def test_policy_not_mirrored(self):
        self.payload['source']='vault';self.assertRaises(Refused,self.sync)
    def test_partial(self):
        self.payload['complete']=False;self.assertRaises(Refused,self.sync)
    def test_revision_conflict(self):
        self.sync();self.payload['revision']='r2';self.assertRaises(Refused,self.sync,'wrong')
    def test_invalid_category(self):
        self.payload['records'][0]['category']='unapproved';self.assertRaises(Refused,self.sync)
    def test_duplicate(self):
        self.payload['records']*=2;self.assertRaises(Refused,self.sync)
    def test_missing_prior(self):
        self.assertRaises(Refused,self.sync,'r0')
