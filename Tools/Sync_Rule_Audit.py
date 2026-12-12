"""Owner local operation. Reads approved canonical rules and generated mirror.
Run after the canonical vault audit/export. Writes a text-free app diagnostic.
No network, automatic approvals, policy changes or remote writes.
"""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from vault_sync import publish_audit
from core_bot import Refused

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir',type=Path,required=True)
    p.add_argument('--rules',type=Path,required=True)
    p.add_argument('--rules-export',type=Path,required=True)
    p.add_argument('--revision',required=True)
    p.add_argument('--approved-digest',required=True)
    a=p.parse_args()
    try:
        result=publish_audit(data_dir=a.data_dir,rules=a.rules,rules_export=a.rules_export,revision=a.revision,approved_digest=a.approved_digest)
    except (Refused,OSError,ValueError,RecursionError):
        raise SystemExit('Rule audit refused; verify reviewed source and private app data directory') from None
    print(json.dumps(result,indent=2))
    if result['audit']['review_required'] or not result['export']['matches']:
        raise SystemExit(1)
if __name__=='__main__':main()
