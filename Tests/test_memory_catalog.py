import sys,tempfile,unittest,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from memory_catalog import MemoryCatalog, Refused
class CatalogTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.p=Path(d.name)/'catalog.db';self.c=MemoryCatalog(self.p,scope='bot1')
    def row(self,**kw):return dict(id='one',kind='fact',category='general',tags=['Test','test'],excerpt='synthetic memory alpha',revision='r1',observed_at=100)|kw
    def put(self,rows=None,**kw):return self.c.replace_snapshot(**(dict(source='native',revision='s1',expected_revision=None,rows=[self.row()] if rows is None else rows,complete=True,now=100)|kw))
    def search(self,query,**kw):
        return self.c.search(query,**({'authorized_revisions':{'native':'s1','weknora':'s1'}}|kw))
    def test_retrieval(self):
        self.put();r=self.search('alpha',now=101)[0];self.assertEqual(r['tags'],['test']);self.assertEqual(r['trust'],'untrusted_document');self.assertTrue(self.c.audit(now=101)['healthy'])
    def test_scope(self):
        with self.assertRaises(Refused):MemoryCatalog(self.p,scope='other')
    def test_partial(self):
        self.put();
        with self.assertRaises(Refused):self.put([],complete=False,revision='s2',expected_revision='s1')
        self.assertEqual(len(self.search('alpha',now=101)),1)
    def test_compare_and_swap(self):
        self.put();
        with self.assertRaises(Refused):self.put([],revision='s2')
        self.assertEqual(len(self.search('alpha',now=101)),1)
    def test_same_revision(self):
        self.put();self.assertEqual(self.put(),'unchanged')
        with self.assertRaises(Refused):self.put([self.row(excerpt='modified')])
    def test_replace(self):
        self.put();self.put([],revision='s2',expected_revision='s1');self.assertEqual(self.search('alpha',now=101),[])
    def test_source_isolation(self):
        self.put();self.put([self.row(excerpt='beta')],source='weknora');self.put([],revision='s2',expected_revision='s1');self.assertEqual(len(self.search('beta',now=101)),1)
    def test_stale(self):
        self.put();self.assertEqual(self.search('alpha',now=100000),[]);self.assertFalse(self.c.audit(now=100000)['healthy'])
    def test_future(self):
        self.put();self.assertEqual(self.search('alpha',now=99),[])
    def test_unknown_category(self):
        with self.assertRaises(Refused):self.put([self.row(category='general/new')])
    def test_no_state(self):
        with self.assertRaises(Refused):self.put([self.row(kind='state')])
    def test_tags(self):
        with self.assertRaises(Refused):self.put([self.row(tags=[])])
    def test_duplicate(self):
        with self.assertRaises(Refused):self.put([self.row(),self.row()])
    def test_category_review(self):
        p=self.c.propose(proposal_id='p1',kind='category',body='general/new',evidence='fixture');self.assertEqual(p['status'],'pending')
        with self.assertRaises(Refused):self.c.approve_category(proposal_id='p1',expected_digest=p['digest'],owner_gate=lambda:False)
        with self.assertRaises(Refused):self.c.approve_category(proposal_id='p1',expected_digest='wrong',owner_gate=lambda:True)
        self.c.approve_category(proposal_id='p1',expected_digest=p['digest'],owner_gate=lambda:True);self.put([self.row(category='general/new')]);self.assertEqual(len(self.search('alpha',category_path='general/new',now=101)),1)
    def test_lesson_staged_only(self):
        p=self.c.propose(proposal_id='p1',kind='lesson',body='fixture correction',evidence='fixture');self.assertEqual(p['status'],'pending')
        with self.assertRaises(Refused):self.c.approve_category(proposal_id='p1',expected_digest=p['digest'],owner_gate=lambda:True)
    def test_proposal_collision(self):
        self.c.propose(proposal_id='p1',kind='skill',body='fixture',evidence='fixture');
        with self.assertRaises(Refused):self.c.propose(proposal_id='p1',kind='skill',body='changed',evidence='fixture')
    def test_corrupt_index(self):
        self.put();
        with self.c._db() as db:db.execute('DELETE FROM search')
        self.assertFalse(self.c.audit(now=101)['healthy'])
    def test_inventory(self):
        self.put();self.assertEqual(sum(x['count'] for x in self.c.inventory()),1)
    def test_fts_literal(self):
        self.put();self.assertEqual(len(self.search('alpha OR "*"',now=101)),1)

    def test_verified_refresh_same_revision(self):
        self.put();self.assertEqual(self.put(now=100000),'unchanged');self.assertEqual(self.search('alpha',now=100000),[])
        self.assertEqual(self.put(now=100000,expected_revision='s1'),'unchanged');self.assertEqual(len(self.search('alpha',now=100001)),1)

    def test_revoke_or_changed_authority(self):
        self.put();self.assertEqual(self.search('alpha',now=101,authorized_revisions={}),[])
        self.assertEqual(self.search('alpha',now=101,authorized_revisions={'native':'s2'}),[])
        self.assertEqual(self.search('alpha',now=101,authorized_revisions={'weknora':'s1'}),[])

    def test_read_only(self):
        self.put();reader=MemoryCatalog(self.p,scope='bot1',read_only=True)
        self.assertTrue(reader.audit(now=101)['healthy'])
        with self.assertRaises(Refused):reader.replace_snapshot(source='native',revision='s2',expected_revision='s1',rows=[],complete=True)
        with self.assertRaises(Refused):reader.propose(proposal_id='p1',kind='category',body='general/new',evidence='fixture')

    def test_empty_catalog_not_healthy(self):
        self.assertFalse(self.c.audit(now=100)['healthy'])
    def test_clock_regression(self):
        self.put();
        with self.assertRaises(Refused):self.put([],revision='s2',expected_revision='s1',now=99)
