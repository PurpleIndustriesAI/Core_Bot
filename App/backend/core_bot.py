"""Offline reference for authenticated advisory inbox and scoped text retrieval.

Not a network server, identity provider, sandbox or agent runner. Only the trusted
host may call these methods with a principal derived from its authentication layer.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ID = re.compile(r'[a-zA-Z0-9_]{1,64}\Z')
MAX_MESSAGE = 16_384
MAX_DOC = 65_536
MAX_ROWS = 1000
TTL = 300


class Refused(ValueError):
    pass


def ident(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise Refused('invalid identity')
    return value


def bounded_text(value, limit):
    if not isinstance(value, str) or not value or '\x00' in value:
        raise Refused('invalid text')
    try:
        length = len(value.encode('utf-8'))
    except UnicodeError:
        raise Refused('invalid text') from None
    if length > limit:
        raise Refused('text too large')
    return value


def canonical(envelope):
    if type(envelope) is not dict or set(envelope) != {'sender','recipient','id','issued','body','kind'}:
        raise Refused('invalid envelope')
    for field in ('sender','recipient','id'):
        ident(envelope[field])
    if type(envelope['issued']) is not int or not 0 <= envelope['issued'] < 2**53:
        raise Refused('invalid timestamp')
    if envelope['kind'] != 'advisory':
        raise Refused('only advisory messages permitted')
    bounded_text(envelope['body'], MAX_MESSAGE)
    return json.dumps(envelope, sort_keys=True, separators=(',',':'), ensure_ascii=False).encode('utf-8')


def mac(secret, envelope):
    if type(secret) is not bytes or len(secret) < 32:
        raise Refused('invalid signing key')
    return hmac.new(secret, b'corebot/advisory/v1\0' + canonical(envelope), hashlib.sha256).hexdigest()


class Store:
    def __init__(self, path: Path):
        # Host supplies a private path in its own data home. No path from a bot.
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS inbox(sender TEXT, recipient TEXT, id TEXT, issued INTEGER, body TEXT, digest TEXT,
            PRIMARY KEY(sender,id));
          CREATE INDEX IF NOT EXISTS inbox_target ON inbox(recipient,issued,id);
          CREATE TABLE IF NOT EXISTS docs(owner TEXT, source TEXT, body TEXT, PRIMARY KEY(owner,source));
          CREATE VIRTUAL TABLE IF NOT EXISTS search_docs USING fts5(owner UNINDEXED, source UNINDEXED, body);
        ''')

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def accept(self, envelope, signature, *, verified_sender, allowed_recipients, secret, now=None):
        """Return inserted or duplicate. A duplicate with changed content is refused."""
        payload = canonical(envelope)
        sender = ident(verified_sender)
        if sender != envelope['sender'] or envelope['recipient'] not in allowed_recipients:
            raise Refused('sender or recipient not authorized')
        if not isinstance(signature,str) or not re.fullmatch('[a-f0-9]{64}',signature) or not hmac.compare_digest(mac(secret,envelope),signature):
            raise Refused('authentication failed')
        now = int(time.time()) if now is None else now
        if abs(now-envelope['issued']) > TTL:
            raise Refused('timestamp outside window')
        digest = hashlib.sha256(payload).hexdigest()
        with self.transaction():
            old = self.db.execute('SELECT digest FROM inbox WHERE sender=? AND id=?',(sender,envelope['id'])).fetchone()
            if old:
                if not hmac.compare_digest(old[0],digest):
                    raise Refused('message identifier conflict')
                return 'duplicate'
            if self.db.execute('SELECT count(*) FROM inbox').fetchone()[0] >= MAX_ROWS:
                raise Refused('inbox capacity reached')
            self.db.execute('INSERT INTO inbox VALUES (?,?,?,?,?,?)',(sender,envelope['recipient'],envelope['id'],envelope['issued'],envelope['body'],digest))
        return 'inserted'

    def inbox(self, *, principal, limit=20):
        principal = ident(principal)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise Refused('invalid limit')
        return [dict(zip(('sender','id','issued','body'),r)) for r in self.db.execute('SELECT sender,id,issued,body FROM inbox WHERE recipient=? ORDER BY issued DESC,id LIMIT ?', (principal,limit))]

    def ingest(self, *, principal, source, body):
        owner, source = ident(principal), ident(source)
        body = bounded_text(body,MAX_DOC)
        with self.transaction():
            old = self.db.execute('SELECT 1 FROM docs WHERE owner=? AND source=?',(owner,source)).fetchone()
            if not old and self.db.execute('SELECT count(*) FROM docs').fetchone()[0]>=MAX_ROWS:
                raise Refused('document capacity reached')
            self.db.execute('INSERT INTO docs VALUES(?,?,?) ON CONFLICT(owner,source) DO UPDATE SET body=excluded.body',(owner,source,body))
            self.db.execute('DELETE FROM search_docs WHERE owner=? AND source=?',(owner,source))
            self.db.execute('INSERT INTO search_docs VALUES(?,?,?)',(owner,source,body))

    def forget(self, *, principal, source):
        owner, source = ident(principal), ident(source)
        with self.transaction():
            self.db.execute('DELETE FROM docs WHERE owner=? AND source=?',(owner,source))
            self.db.execute('DELETE FROM search_docs WHERE owner=? AND source=?',(owner,source))

    def retrieve(self, *, principal, query, limit=5):
        owner=ident(principal)
        bounded_text(query,1024)
        if type(limit) is not int or not 1 <= limit <= 20:
            raise Refused('invalid limit')
        terms=re.findall(r'[^\W_]+',query,flags=re.UNICODE)[:12]
        if not terms:
            return []
        # Literal terms only, no user supplied FTS operators or arbitrary SQL.
        expr=' OR '.join('"'+term.replace('"','""')+'"' for term in terms)
        return [{'source':r[0],'excerpt':r[1],'trust':'untrusted_document'} for r in self.db.execute('SELECT source,substr(body,1,2048) FROM search_docs WHERE search_docs MATCH ? AND owner=? ORDER BY source LIMIT ?',(expr,owner,limit))]

    def close(self):
        self.db.close()
