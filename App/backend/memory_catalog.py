"""Disposable, bounded search projection, not the canonical memory or policy store.
Only a trusted host may instantiate it, bind a scope, or certify a complete batch.
No network, autonomous publication, permission changes or writes to host memory.
"""
from __future__ import annotations
from contextlib import closing, contextmanager
import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path
from .core_bot import Refused, bounded_text, ident

MAX_ROWS = 20000
MAX_CATEGORIES = 256
MAX_PENDING = 500
MAX_AGE = 86400
KINDS = frozenset({'fact','event','document','lesson_candidate','failure'})
SOURCES = frozenset({'native','weknora','vault'})
CATEGORY = re.compile(r'[a-z][a-z0-9_]{0,39}(?:/[a-z][a-z0-9_]{0,39}){0,3}\Z')
BASE = ('general','projects','preferences','procedures','knowledge','failures','learning')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def category(value):
    if not isinstance(value,str) or not CATEGORY.fullmatch(value):
        raise Refused('invalid category')
    return value

def tags(value):
    if not isinstance(value,list) or not 1 <= len(value) <= 12:
        raise Refused('tags required')
    out = sorted(set(ident(x).lower() for x in value))
    return out

def record(row):
    if not isinstance(row,dict) or set(row) != {'id','kind','category','tags','excerpt','revision','observed_at'}:
        raise Refused('invalid projection record')
    rid = ident(row['id'])
    if not isinstance(row['kind'],str) or row['kind'] not in KINDS:
        raise Refused('unsupported memory kind; task state stays in the task ledger')
    if type(row['observed_at']) is not int or not 0 <= row['observed_at'] < 2**53:
        raise Refused('invalid observed time')
    return {'id':rid,'kind':row['kind'],'category':category(row['category']), 'tags':tags(row['tags']),
            'excerpt':bounded_text(row['excerpt'],4096),'revision':ident(row['revision']), 'observed_at':row['observed_at']}

class MemoryCatalog:
    def __init__(self,path,*,scope,read_only=False):
        self.scope=ident(scope)
        self.path=Path(path)
        self.read_only=read_only
        if self.path.is_symlink(): raise Refused('unsafe database path')
        if read_only:
            if not self.path.is_file():raise Refused('missing catalog')
            with self._db() as db:
                if db.execute('SELECT scope FROM identity').fetchall()!=[(self.scope,)]:raise Refused('catalog scope mismatch')
            return
        with self._db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
            CREATE TABLE IF NOT EXISTS identity(scope TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS categories(path TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS batches(source TEXT PRIMARY KEY, revision TEXT, digest TEXT, synced INTEGER);
            CREATE TABLE IF NOT EXISTS records(source TEXT,id TEXT,kind TEXT,category TEXT REFERENCES categories(path),tags TEXT,excerpt TEXT,revision TEXT,observed_at INTEGER,PRIMARY KEY(source,id));
            CREATE INDEX IF NOT EXISTS record_category ON records(category,kind);
            CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(source UNINDEXED,id UNINDEXED,excerpt,tags,category);
            CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY,kind TEXT,body TEXT,evidence TEXT,digest TEXT,status TEXT,created INTEGER);
            ''')
            with self._tx(db):
                owners=db.execute('SELECT scope FROM identity').fetchall()
                if owners and owners != [(self.scope,)]:raise Refused('catalog scope mismatch')
                db.execute('INSERT OR IGNORE INTO identity VALUES(?)',(self.scope,))
                db.executemany('INSERT OR IGNORE INTO categories VALUES(?)',[(x,) for x in BASE])
    @contextmanager
    def _db(self):
        target=self.path.resolve().as_uri()+'?mode=ro' if self.read_only else self.path
        with closing(sqlite3.connect(target,uri=self.read_only,timeout=5,isolation_level=None)) as db:
            db.execute('PRAGMA foreign_keys=ON')
            if self.read_only:db.execute('PRAGMA query_only=ON')
            yield db
    @contextmanager
    def _tx(self,db):
        db.execute('BEGIN' if self.read_only else 'BEGIN IMMEDIATE')
        try:yield;db.execute('COMMIT')
        except BaseException:db.execute('ROLLBACK');raise
    def replace_snapshot(self,*,source,revision,expected_revision,rows,complete,now=None):
        """Host certifies complete, authorized, redacted export. CAS against previous revision.
        A failed or partial page must never call this method with complete=True.
        """
        if self.read_only:raise Refused('read only catalog')
        if not isinstance(source,str) or source not in SOURCES or complete is not True:raise Refused('complete approved export required')
        revision=ident(revision)
        if expected_revision is not None:ident(expected_revision)
        if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise Refused('snapshot capacity')
        values=sorted([record(r) for r in rows],key=lambda r:r['id'])
        if len({r['id'] for r in values})!=len(values):raise Refused('duplicate record id')
        fingerprint=digest(values);now=int(time.time()) if now is None else now
        if type(now) is not int or now<0:raise Refused('invalid clock')
        with self._db() as db,self._tx(db):
            old=db.execute('SELECT revision,digest,synced FROM batches WHERE source=?',(source,)).fetchone()
            if old and old[0]==revision:
                if old[1]!=fingerprint:raise Refused('revision content conflict')
                if expected_revision==revision and now>=old[2]:
                    db.execute('UPDATE batches SET synced=? WHERE source=?',(now,source))
                return 'unchanged'
            if (old[0] if old else None)!=expected_revision:raise Refused('snapshot changed; reconcile')
            if old and now<old[2]:raise Refused('snapshot clock regressed')
            valid={r[0] for r in db.execute('SELECT path FROM categories')}
            if any(r['category'] not in valid for r in values):raise Refused('unapproved taxonomy')
            remaining=db.execute('SELECT count(*) FROM records WHERE source<>?',(source,)).fetchone()[0]
            if remaining+len(values)>MAX_ROWS:raise Refused('catalog capacity; review projection limits')
            db.execute('DELETE FROM records WHERE source=?',(source,));db.execute('DELETE FROM search WHERE source=?',(source,))
            db.executemany('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',[(source,r['id'],r['kind'],r['category'],json.dumps(r['tags']),r['excerpt'],r['revision'],r['observed_at']) for r in values])
            db.executemany('INSERT INTO search VALUES(?,?,?,?,?)',[(source,r['id'],r['excerpt'],' '.join(r['tags']),r['category']) for r in values])
            db.execute('INSERT INTO batches VALUES(?,?,?,?) ON CONFLICT(source) DO UPDATE SET revision=excluded.revision,digest=excluded.digest,synced=excluded.synced',(source,revision,fingerprint,now))
        return 'replaced'
    def search(self,query,*,authorized_revisions,limit=10,now=None,max_age=MAX_AGE,category_path=None):
        bounded_text(query,1024)
        if type(limit) is not int or not 1<=limit<=20 or type(max_age) is not int or not 1<=max_age<=MAX_AGE:raise Refused('invalid search bounds')
        if not isinstance(authorized_revisions,dict) or any(k not in SOURCES for k in authorized_revisions):raise Refused('verified source revisions required')
        for rev in authorized_revisions.values():ident(rev)
        if not authorized_revisions:return []
        if category_path is not None:category(category_path)
        now=int(time.time()) if now is None else now
        terms=re.findall(r'[^\W_]+',query,flags=re.UNICODE)[:12]
        if not terms:return []
        expr=' OR '.join('"'+t+'"' for t in terms)
        clauses=' OR '.join('(b.source=? AND b.revision=?)' for _ in authorized_revisions)
        params=[v for pair in authorized_revisions.items() for v in pair]
        with self._db() as db:
            rows=db.execute('''SELECT r.source,r.id,r.kind,r.category,r.tags,r.excerpt,r.revision,r.observed_at
            FROM search JOIN records r ON r.source=search.source AND r.id=search.id JOIN batches b ON b.source=r.source
            WHERE search MATCH ? AND b.synced BETWEEN ? AND ? AND (? IS NULL OR r.category=?) AND (''' + clauses + ''')
            ORDER BY bm25(search),r.source,r.id LIMIT ?''',(expr,now-max_age,now,category_path,category_path,*params,limit)).fetchall()
        return [dict(zip(('source','id','kind','category','tags','excerpt','revision','observed_at'),(*r[:4],json.loads(r[4]),*r[5:])),trust='untrusted_document') for r in rows]
    def propose(self,*,proposal_id,kind,body,evidence):
        """Proposal only, including for lesson/skill changes. Evidence is a reference, not authority."""
        if self.read_only:raise Refused('read only catalog')
        proposal_id=ident(proposal_id);evidence=bounded_text(evidence,512)
        if kind=='category':body=category(body)
        elif kind in ('lesson','skill'):body=bounded_text(body,4096)
        else:raise Refused('invalid proposal type')
        fingerprint=digest([kind,body,evidence])
        with self._db() as db,self._tx(db):
            old=db.execute('SELECT digest,status FROM proposals WHERE id=?',(proposal_id,)).fetchone()
            if old:
                if old[0]!=fingerprint:raise Refused('proposal id conflict')
                return {'digest':fingerprint,'status':old[1]}
            if db.execute('SELECT count(*) FROM proposals').fetchone()[0]>=MAX_PENDING:raise Refused('proposal capacity; review required')
            db.execute('INSERT INTO proposals VALUES(?,?,?,?,?,?,?)',(proposal_id,kind,body,evidence,fingerprint,'pending',int(time.time())))
        return {'digest':fingerprint,'status':'pending'}
    def approve_category(self,*,proposal_id,expected_digest,owner_gate):
        # The callback MUST be supplied by trusted host code and verify actual owner.
        # A bool/model field is not a valid owner gate. Never expose this as an MCP tool.
        if self.read_only:raise Refused('read only catalog')
        if not callable(owner_gate) or owner_gate() is not True:raise Refused('owner authorization required')
        with self._db() as db,self._tx(db):
            row=db.execute('SELECT kind,body,digest,status FROM proposals WHERE id=?',(ident(proposal_id),)).fetchone()
            if not row or row[0]!='category' or row[2]!=expected_digest or row[3]!='pending':raise Refused('proposal stale or invalid')
            name=row[1];parent=name.rpartition('/')[0]
            if parent and not db.execute('SELECT 1 FROM categories WHERE path=?',(parent,)).fetchone():raise Refused('parent category missing')
            if db.execute('SELECT count(*) FROM categories').fetchone()[0]>=MAX_CATEGORIES:raise Refused('taxonomy capacity')
            db.execute('INSERT OR IGNORE INTO categories VALUES(?)',(name,));db.execute('UPDATE proposals SET status=? WHERE id=?',('approved',proposal_id))
    def audit(self,*,now=None):
        now=int(time.time()) if now is None else now
        with self._db() as db,self._tx(db):
            if db.execute('SELECT count(*) FROM records').fetchone()[0]>MAX_ROWS or db.execute('SELECT count(*) FROM search').fetchone()[0]>MAX_ROWS:
                raise Refused('catalog exceeds audit capacity')
            integrity=db.execute('PRAGMA quick_check').fetchall()==[('ok',)]
            # Linear bounded scan, no correlated scan of the virtual table.
            # Compare content hashes rather than keep another copy of text in RAM.
            expected={ (source,rid):digest([excerpt,cat,' '.join(json.loads(tag_json))])
                       for source,rid,excerpt,cat,tag_json in db.execute('SELECT source,id,excerpt,category,tags FROM records') }
            seen=set();mismatch=0
            for source,rid,excerpt,tag_text,cat in db.execute('SELECT source,id,excerpt,tags,category FROM search'):
                key=(source,rid)
                if key in seen or expected.get(key)!=digest([excerpt,cat,tag_text]):mismatch+=1
                seen.add(key)
            mismatch+=len(expected.keys()-seen)
            count=len(expected)
            stale=[r[0] for r in db.execute('SELECT source FROM batches WHERE synced<? OR synced>?',(now-MAX_AGE,now))]
            unbatched=db.execute('SELECT count(*) FROM records r LEFT JOIN batches b ON r.source=b.source WHERE b.source IS NULL').fetchone()[0]
            source_count=db.execute('SELECT count(*) FROM batches').fetchone()[0]
            return {'scope':self.scope,'integrity':integrity,'records':count,'source_count':source_count,'index_mismatch':mismatch+unbatched,'stale_sources':stale,'pending':db.execute("SELECT count(*) FROM proposals WHERE status='pending'").fetchone()[0],'healthy':bool(source_count) and integrity and not (mismatch+unbatched) and not stale}
    def inventory(self):
        """Human and machine readable counts. No text or secret fields."""
        with self._db() as db:
            return [{'category':r[0],'count':r[1]} for r in db.execute('SELECT c.path,count(r.id) FROM categories c LEFT JOIN records r ON c.path=r.category GROUP BY c.path ORDER BY c.path')]
