"""Publish a bounded, text-free audit from an explicitly reviewed local vault.

The canonical vault is never modified. Its generated export is inspected only.
The report is a derived diagnostic, not a second ruleset or authority.
"""
from pathlib import Path
import json
import os
import re
import tempfile
import time
from .core_bot import Refused
from .vault_memory import VaultSnapshot
from .rule_audit import audit_rules, compare_rows, read_rows

REPORT = 'rules_audit.json'
TTL = 86400
MAX_REPORT_BYTES = 131072

def publish_audit(*, data_dir, rules, revision, approved_digest, rules_export, now=None):
    root = Path(data_dir)
    if not root.is_dir() or root.is_symlink() or root.resolve() != root.absolute():
        raise Refused('existing owner controlled app data directory required')
    now = int(time.time()) if now is None else now
    if type(now) is not int or now < 0:
        raise Refused('invalid clock')
    snapshot = VaultSnapshot.read(rules, revision=revision, approved_sha256=approved_digest)
    canonical = read_rows(rules, expected_digest=snapshot.digest)
    comparison = compare_rows(canonical, read_rows(rules_export))
    report = {'schema':1, 'generated_at':now, 'revision':snapshot.revision,
              'digest':snapshot.digest, 'audit':audit_rules(snapshot), 'export':comparison,
              'authority':'diagnostic_only'}
    raw = json.dumps(report, sort_keys=True, ensure_ascii=True, allow_nan=False).encode('utf-8')
    if len(raw)>MAX_REPORT_BYTES:
        raise Refused('audit exceeds report budget')
    dest = root / REPORT
    if dest.is_symlink():
        raise Refused('unsafe report destination')
    fd, name = tempfile.mkstemp(prefix='.rule_audit_', dir=root)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, dest)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return report


def read_status(data_dir, *, now=None):
    """Project only fixed diagnostic fields, never arbitrary report text."""
    root=Path(data_dir).resolve(); path=root/REPORT
    if path.is_symlink() or path.resolve()!=path:
        raise Refused('unsafe report')
    if not path.is_file():
        return {'status':'not_connected','authority':'diagnostic_only'}
    with path.open('rb') as stream:
        raw=stream.read(MAX_REPORT_BYTES+1)
    if len(raw)>MAX_REPORT_BYTES:
        raise Refused('oversized report')
    from .transports import strict_json
    obj=strict_json(raw)
    now=int(time.time()) if now is None else now
    if not isinstance(obj,dict) or obj.get('schema')!=1 or obj.get('authority')!='diagnostic_only':
        raise Refused('invalid report')
    revision, stamp=obj.get('revision'),obj.get('generated_at')
    if not isinstance(revision,str) or not re.fullmatch('[a-f0-9]{40}',revision) or type(stamp) is not int or stamp>now or stamp<0:
        raise Refused('invalid report identity or timestamp')
    audit,export=obj.get('audit'),obj.get('export')
    if not isinstance(audit,dict) or not isinstance(export,dict):
        raise Refused('invalid audit fields')
    def count(v):
        if type(v) is not int or not 0<=v<=5000:
            raise Refused('invalid audit count')
        return v
    def length(v):
        if not isinstance(v,list):raise Refused('invalid audit list')
        return count(len(v))
    complete=audit.get('comparison_complete'); review=audit.get('review_required'); match=export.get('matches')
    if any(type(v) is not bool for v in (complete,review,match)):
        raise Refused('invalid audit status')
    return {'status':'stale' if now-stamp>TTL else 'needs_review' if review or not complete or not match else 'healthy',
            'revision':revision,'generated_at':stamp,'approved':count(audit.get('approved_count')),
            'duplicates':length(audit.get('exact_groups')),'missing':length(export.get('missing')),
            'extra':length(export.get('extra')),'changed':length(export.get('changed')),
            'authority':'diagnostic_only','live_sync_verified':False}
