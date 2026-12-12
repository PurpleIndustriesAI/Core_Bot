import sys, unittest, tempfile, json, hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from vault_memory import VaultSnapshot
from rule_audit import audit_rules,compare_rows,read_rows
from core_bot import Refused

class RuleAuditTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.path=Path(d.name)/'rules.json'
    def row(self,n,**kw):
        rid=f'R_GEN_{n:03d}'
        return dict(id=rid,title='Rule',path=f'General/{rid}.md',rule_text='Always verify the correct route',applies_to=['all'],updated='2026-12-08',status='active',owner_approved=True,provenance='owner_direct')|kw
    def load(self,rows):
        raw=json.dumps({'rules':rows}).encode();self.path.write_bytes(raw)
        return VaultSnapshot.read(self.path,revision='a'*40,approved_sha256=hashlib.sha256(raw).hexdigest())
    def test_exact_alias(self):
        v=self.load([self.row(2),self.row(1)]);r=v.for_bot(authenticated_bot='Bob');self.assertEqual(len(r),1);self.assertEqual(r[0]['id'],'R_GEN_001');self.assertEqual(r[0]['aliases'][0]['id'],'R_GEN_002');self.assertEqual(audit_rules(v)['exact_groups'],[['R_GEN_001','R_GEN_002']])
    def test_scope_order_is_not_distinct(self):
        v=self.load([self.row(1,applies_to=['bob','scout']),self.row(2,applies_to=['Scout','BOB','bob'])]);self.assertEqual(len(v.for_bot(authenticated_bot='Bob')),1)
    def test_narrower_and_negation_retained(self):
        v=self.load([self.row(1),self.row(2,rule_text='Never verify the correct route'),self.row(3,applies_to=['Bob'])]);self.assertEqual(len(v.for_bot(authenticated_bot='Bob')),3);self.assertGreater(audit_rules(v)['candidate_count'],0)
    def test_title_qualifier_retained(self):
        v=self.load([self.row(1),self.row(2,title='Exception')]);self.assertEqual(len(v.for_bot(authenticated_bot='Bob')),2)
    def test_disjoint_scopes(self):
        v=self.load([self.row(1,applies_to=['Bob']),self.row(2,applies_to=['Scout'])]);self.assertEqual(audit_rules(v)['candidate_count'],0)
    def test_draft_not_authority(self):
        v=self.load([self.row(1),self.row(2,status='draft')]);self.assertEqual(audit_rules(v)['approved_count'],1)
    def test_export_drift(self):
        a,b,c=self.row(1),self.row(2),self.row(3);r=compare_rows({a['id']:a,b['id']:b},{a['id']:a|{'updated':'2026-12-01'},c['id']:c});self.assertFalse(r['matches']);self.assertEqual(r['missing'],[b['id']]);self.assertEqual(r['extra'],[c['id']]);self.assertEqual(r['changed'],[{'id':a['id'],'fields':['updated']}]);self.assertNotIn('Always',json.dumps(r))
    def test_export_identical(self):
        a=self.row(1);self.assertTrue(compare_rows({a['id']:a},{a['id']:a})['matches'])
    def test_duplicate_export_refused(self):
        self.path.write_text(json.dumps({'rules':[self.row(1),self.row(1)]}));self.assertRaises(Refused,read_rows,self.path)
    def test_no_rule_text_in_audit(self):
        v=self.load([self.row(1),self.row(2,rule_text='Never verify the correct route')]);self.assertNotIn('verify the correct route',json.dumps(audit_rules(v)))
    def test_audit_rejects_changed_canonical_index(self):
        v=self.load([self.row(1)]);self.path.write_text(json.dumps({'rules':[self.row(2)]}));self.assertRaises(Refused,read_rows,self.path,expected_digest=v.digest)
