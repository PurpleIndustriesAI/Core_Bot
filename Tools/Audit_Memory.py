"""Owner run local audit. Existing private projection only. No host writes."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from memory_catalog import MemoryCatalog
from vault_memory import VaultSnapshot
from rule_audit import audit_rules, compare_rows, read_rows

def main():
    p=argparse.ArgumentParser();p.add_argument('--catalog',type=Path,required=True);p.add_argument('--scope',required=True);p.add_argument('--rules',type=Path,required=True);p.add_argument('--revision',required=True);p.add_argument('--approved-digest',required=True);p.add_argument('--markdown',action='store_true');p.add_argument('--rules-export',type=Path);a=p.parse_args()
    if not a.catalog.is_file() or a.catalog.is_symlink():p.error('existing private catalog required')
    vault=VaultSnapshot.read(a.rules,revision=a.revision,approved_sha256=a.approved_digest)
    rules=vault.for_bot(authenticated_bot=a.scope)
    catalog=MemoryCatalog(a.catalog,scope=a.scope,read_only=True);report=catalog.audit();inventory=catalog.inventory()
    result={'rules_revision':vault.revision,'rules_digest':vault.digest,'applicable_rule_count':len(rules),'catalog':report,'categories':inventory,'authority':'host_policy_only'}
    result['rule_audit']=audit_rules(vault)
    if a.rules_export is not None:
        result['export_comparison']=compare_rows(read_rows(a.rules,expected_digest=vault.digest),read_rows(a.rules_export))
    if a.markdown:
        print('# Memory audit\n');print('Rule revision:',vault.revision);print('Applicable approved rules:',len(rules));print('Catalog healthy:',report['healthy']);print('Index mismatches:',report['index_mismatch']);print('Stale sources:',', '.join(report['stale_sources']) or 'none');print('Pending proposals:',report['pending']);print('\n## Categories\n')
        for r in inventory:print(f"{r['category']}: {r['count']}")
        print('\n## Rule review\n');print(json.dumps(result['rule_audit'],indent=2))
        if 'export_comparison' in result:print(json.dumps(result['export_comparison'],indent=2))
    else:print(json.dumps(result,indent=2))
    if not report['healthy'] or result['rule_audit']['review_required'] or not result.get('export_comparison',{'matches':True})['matches']:raise SystemExit(1)
if __name__=='__main__':main()
