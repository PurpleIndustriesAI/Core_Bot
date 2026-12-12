"""Owner local import of a reviewed complete, scope-bound native or WeKnora export."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from catalog_sync import sync_catalog
from core_bot import Refused

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir',type=Path,required=True)
    p.add_argument('--scope',required=True)
    p.add_argument('--export',type=Path,required=True)
    p.add_argument('--approved-digest',required=True)
    p.add_argument('--expected-revision',required=True,help='Previous source revision, or none for first import')
    a=p.parse_args()
    try:r=sync_catalog(data_dir=a.data_dir,scope=a.scope,export_path=a.export,approved_digest=a.approved_digest,expected_revision=None if a.expected_revision=='none' else a.expected_revision)
    except (Refused,OSError,ValueError,TypeError,RecursionError):raise SystemExit('Import refused; verify source, scope, revision and local permissions') from None
    print(json.dumps(r,indent=2))
    if not r['audit']['healthy']:raise SystemExit(1)
if __name__=='__main__':main()
