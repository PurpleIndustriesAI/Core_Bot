"""Import an explicitly reviewed complete export into the existing projection.
No host memory mutation, automatic grant, external request or source discovery.
"""
import hashlib
import hmac
from pathlib import Path
import re
from core_bot import Refused
from transports import strict_json
from memory_catalog import MemoryCatalog

SLOT=re.compile(r'corebot_[a-f0-9]{32}\Z')
SHA=re.compile(r'[a-f0-9]{64}\Z')
MAX_EXPORT=32*1024*1024

def sync_catalog(*,data_dir,scope,export_path,approved_digest,expected_revision):
    if not isinstance(scope,str) or not SLOT.fullmatch(scope):raise Refused('valid bot slot required')
    if not isinstance(approved_digest,str) or not SHA.fullmatch(approved_digest):raise Refused('approved export digest required')
    root=Path(data_dir)
    if not root.is_dir() or root.is_symlink() or root.resolve()!=root.absolute():raise Refused('private app data directory required')
    p=Path(export_path)
    if not p.is_file() or p.is_symlink():raise Refused('regular reviewed export required')
    with p.open('rb') as stream:raw=stream.read(MAX_EXPORT+1)
    if len(raw)>MAX_EXPORT or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),approved_digest):raise Refused('export changed or exceeds limit')
    try:obj=strict_json(raw)
    except (ValueError,UnicodeError,RecursionError):raise Refused('invalid export') from None
    if not isinstance(obj,dict) or set(obj)!={'schema','scope','source','revision','complete','records'} or type(obj['schema']) is not int or obj['schema']!=1 or obj['scope']!=scope or obj['complete'] is not True:raise Refused('complete scoped export required')
    # Approved rule text stays in Bot Mind. No ordinary retrieval mirror of policy.
    if obj['source'] not in ('native','weknora'):raise Refused('only native and WeKnora memory exports supported')
    from memory_catalog import record,MAX_ROWS
    from core_bot import ident
    if not isinstance(obj['records'],list) or len(obj['records'])>MAX_ROWS:raise Refused('invalid record count')
    ident(obj['revision'])
    if expected_revision is not None:ident(expected_revision)
    # Validate before creating any file. Snapshot replacement checks category membership.
    rows=[record(r) for r in obj['records']]
    if len({r['id'] for r in rows})!=len(rows):raise Refused('duplicate record id')
    folder=root/'catalogs'
    if folder.is_symlink() or folder.resolve()!=folder:raise Refused('unsafe catalog folder')
    folder.mkdir(mode=0o700,exist_ok=True)
    dest=folder/(scope+'.sqlite3')
    if dest.is_symlink() or dest.resolve()!=dest:raise Refused('unsafe catalog destination')
    # The local app data directory must already be access controlled by the owner.
    if expected_revision is not None and not dest.is_file():raise Refused('expected existing projection missing')
    catalog=MemoryCatalog(dest,scope=scope)
    result=catalog.replace_snapshot(source=obj['source'],revision=obj['revision'],expected_revision=expected_revision,rows=rows,complete=True)
    return {'outcome':result,'source':obj['source'],'revision':obj['revision'],'scope':scope,'audit':catalog.audit(),'live_sync_verified':False}
