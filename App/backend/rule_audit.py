"""Read only rule comparison. No rule text leaves the diagnostic interface.
Exact duplicate rendering is handled by VaultSnapshot; similarity is review only.
Neither a generated mirror nor a similarity score can grant authority.
"""
from collections import defaultdict
from pathlib import Path
import re
import hashlib
import hmac
from .vault_memory import VaultSnapshot, ID, MAX_BYTES
from .core_bot import Refused
from .transports import strict_json

FIELDS = ('title','rule_text','applies_to','status','owner_approved','provenance','updated','path')
MAX_COMPARE = 500
MAX_REPORT = 200

def read_rows(path, *, expected_digest=None):
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise Refused('regular local index required')
    with path.open('rb') as stream:
        raw = stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise Refused('index exceeds limit')
    if expected_digest is not None and not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),expected_digest):
        raise Refused('canonical index changed during audit')
    try:
        data = strict_json(raw)
    except (ValueError, RecursionError, UnicodeError):
        raise Refused('invalid index') from None
    if not isinstance(data,dict) or not isinstance(data.get('rules'),list) or len(data['rules'])>5000:
        raise Refused('invalid rule index')
    rows={}
    for row in data['rules']:
        if not isinstance(row,dict):raise Refused('invalid row')
        rid=row.get('id')
        if not isinstance(rid,str) or not ID.fullmatch(rid) or rid in rows:
            raise Refused('duplicate or invalid identity')
        rows[rid]=row
    return rows

def compare_rows(canonical, mirror):
    """Mirror is inspected for drift only; no rows flow into rule context."""
    a,b=set(canonical),set(mirror)
    changed=[]
    for rid in sorted(a&b):
        diff=[f for f in FIELDS if canonical[rid].get(f)!=mirror[rid].get(f)]
        if diff:changed.append({'id':rid,'fields':diff})
    return {'canonical_count':len(a),'export_count':len(b),'missing':sorted(a-b),'extra':sorted(b-a),'changed':changed,'matches':a==b and not changed}

def audit_rules(snapshot):
    if not isinstance(snapshot,VaultSnapshot):raise Refused('reviewed snapshot required')
    groups=defaultdict(list)
    for r in snapshot.rules:groups[(r.title,r.text,r.scopes)].append(r.id)
    duplicates=[v for v in groups.values() if len(v)>1]
    candidates=[]; count=0
    # Do not pretend exhaustive comparison for unbounded input.
    if len(snapshot.rules)>MAX_COMPARE:
        return {'approved_count':len(snapshot.rules),'exact_groups':duplicates,'candidate_count':None,'candidates':[],'comparison_complete':False,'review_required':True}
    tokens=[set(re.findall(r'[^\W_]+',r.text.casefold())) for r in snapshot.rules]
    for i,a in enumerate(snapshot.rules):
        for j in range(i+1,len(snapshot.rules)):
            b=snapshot.rules[j]
            if not ('all' in a.scopes or 'all' in b.scopes or set(a.scopes)&set(b.scopes)):continue
            if (a.title,a.text,a.scopes)==(b.title,b.text,b.scopes):continue
            union=tokens[i]|tokens[j]
            score=len(tokens[i]&tokens[j])/len(union) if union else 0
            if score>=0.4:
                count+=1
                if len(candidates)<MAX_REPORT:candidates.append({'ids':[a.id,b.id],'similarity':round(score,4),'disposition':'human_review'})
    return {'approved_count':len(snapshot.rules),'exact_groups':duplicates,'candidate_count':count,'candidates':candidates,'comparison_complete':True,'report_truncated':count>MAX_REPORT,'review_required':bool(duplicates or count)}
