"""Explicit, bounded local HTTP transports. No ambient proxy, redirect or fallback.

Caller must supply an owner-approved port and app-scoped credential. A loopback
HTTP connection assumes the local host is trusted; never expose these ports.
"""
from __future__ import annotations
import http.client
import json
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass
from contextlib import closing
from .core_bot import Refused, bounded_text, ident

MAX_RESPONSE = 2 * 1024 * 1024
SLOT = re.compile(r'corebot_[a-f0-9]{32}\Z')
BACKEND = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')
KB = re.compile(r'[A-Za-z0-9_-]{1,128}\Z')

class TransportError(RuntimeError):
    pass

class Unconfirmed(TransportError):
    """A mutation might have happened. Never blindly repeat it."""

class HTTPRefusal(TransportError):
    def __init__(self, status):
        self.status = status
        super().__init__(f'HTTP {status}')


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    def bad_constant(_):
        raise ValueError('invalid numeric value')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad_constant)


def credential(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 8192 or any(ord(c) < 33 or ord(c) > 126 for c in value):
        raise Refused('invalid credential')
    return value


class LocalHTTP:
    def __init__(self, port, *, timeout=10):
        if type(port) is not int or not 1 <= port <= 65535:
            raise Refused('invalid port')
        if not isinstance(timeout, (int, float)) or not 0 < timeout <= 30:
            raise Refused('invalid timeout')
        self.port, self.timeout = port, timeout

    def request(self, method, path, *, headers=None, body=None):
        if method not in ('GET', 'POST') or not path.startswith('/api/') or any(c in path for c in '\r\n #') or '\\' in path or '://' in path:
            raise Refused('invalid local request')
        data = None if body is None else json.dumps(body, ensure_ascii=False, allow_nan=False).encode('utf-8')
        if data is not None and len(data) > 65536:
            raise Refused('request too large')
        req_headers = {'Accept': 'application/json', 'Content-Type': 'application/json', **(headers or {})}
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=self.timeout)
        deadline = time.monotonic() + self.timeout
        try:
            conn.request(method, path, body=data, headers=req_headers)
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                if method == "POST" and response.status >= 500:
                    raise Unconfirmed("server error after mutation; delivery unconfirmed")
                raise HTTPRefusal(response.status)
            if response.getheader('Content-Type','').split(';')[0].strip().lower() != 'application/json':
                raise ValueError('non JSON response')
            raw = bytearray()
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError('response deadline')
                chunk = response.read1(min(65536, MAX_RESPONSE + 1 - len(raw)))
                raw.extend(chunk)
                if len(raw) > MAX_RESPONSE:
                    raise ValueError('response too large')
                if not chunk:
                    break
            return strict_json(raw)
        except HTTPRefusal:
            raise
        except (OSError, ValueError, http.client.HTTPException, RecursionError):
            if method == 'POST':
                raise Unconfirmed('mutation delivery unconfirmed') from None
            raise TransportError('local read failed') from None
        finally:
            conn.close()


@dataclass(frozen=True)
class Binding:
    slot: str
    backend: str

    def __post_init__(self):
        if not isinstance(self.slot,str) or not SLOT.fullmatch(self.slot) or not isinstance(self.backend,str) or not BACKEND.fullmatch(self.backend):
            raise Refused('invalid binding')


class DispatchJournal:
    """Persistent reservation of send IDs. Owner supplies a private DB location.

    A reservation survives a crash between network delivery and receipt storage.
    Never delete reservations automatically or use them to authorize a send.
    """
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path,timeout=5)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS dispatch(slot TEXT, send_id TEXT, state TEXT, PRIMARY KEY(slot,send_id))')
    def reserve(self,binding,send_id):
        try:
            with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT count(*) FROM dispatch').fetchone()[0]>=100000:
                    raise Refused('dispatch journal capacity reached')
                db.execute('INSERT INTO dispatch VALUES (?,?,?)',(binding.slot,send_id,'unconfirmed'))
        except sqlite3.IntegrityError:raise Refused('send ID already reserved; reconcile first') from None
    def mark(self,binding,send_id,state):
        if state not in ('accepted','queued'):raise Refused('invalid dispatch state')
        with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
            db.execute('UPDATE dispatch SET state=? WHERE slot=? AND send_id=?',(state,binding.slot,send_id))


class CoreGateway:
    """Scoped Command Core app client. Host remains the authorization boundary."""
    def __init__(self, port, token, *, journal=None):
        self.http = LocalHTTP(port)
        self.journal = journal
        self._token = credential(token)

    @classmethod
    def authenticate(cls, port, app_secret, *, journal=None):
        answer = LocalHTTP(port).request('POST','/api/apps/core-bot/token', headers={'X-App-Secret':credential(app_secret)})
        if not isinstance(answer,dict) or not isinstance(answer.get('token'),str):
            raise TransportError('app token unavailable')
        return cls(port, answer['token'], journal=journal)

    def _call(self, method, path, body=None):
        # Host middleware extracts the port-specific session cookie. Keep app
        # credentials out of URLs and do not adopt any dashboard owner cookie.
        if not re.fullmatch(r'[A-Za-z0-9._~-]+',self._token):
            raise Refused('invalid app token encoding')
        return self.http.request(method,path,headers={'Cookie':f'mc_token_{self.http.port}={self._token}'},body=body)

    def detail(self, slot):
        if not isinstance(slot,str) or not SLOT.fullmatch(slot):
            raise Refused('invalid slot')
        result = self._call('GET',f'/api/chat/slots/{slot}?limit=100')
        if not isinstance(result,dict) or result.get('key') != slot or type(result.get('running')) is not bool or not isinstance(result.get('messages'),list):
            raise TransportError('slot readback failed')
        return result

    def verify(self, binding):
        detail = self.detail(binding.slot)
        rows = self._call('GET','/api/chat/slots')
        if not isinstance(rows,list):
            raise TransportError('invalid slot list')
        matched = [r for r in rows if isinstance(r,dict) and r.get('key') == binding.slot]
        if len(matched)!=1 or matched[0].get('acp_backend') != binding.backend:
            raise TransportError('backend binding not confirmed')
        return detail

    def create(self, title, backend, *, registry):
        bounded_text(title,80)
        if not title.strip() or any(ord(c)<32 or ord(c)==127 for c in title):
            raise Refused('invalid title')
        if not isinstance(backend,str) or not BACKEND.fullmatch(backend) or backend not in registry:
            raise Refused('backend not approved')
        binding = Binding('corebot_'+uuid.uuid4().hex, backend)
        # A failure does not automatically create another session.
        result = self._call('POST','/api/chat/slots',{'name':binding.slot,'title':title,'memory_mode':'persistent','no_session_folder':True})
        if not isinstance(result,dict) or result.get('key') != binding.slot:
            raise Unconfirmed('slot creation unconfirmed')
        self.detail(binding.slot)
        result = self._call('POST',f'/api/chat/slots/{binding.slot}/provider',{'provider':backend})
        if not isinstance(result,dict) or result.get('ok') is not True or result.get('provider') != backend:
            raise Unconfirmed('provider selection unconfirmed')
        self.verify(binding)
        return binding

    def submit(self, binding, message, send_id):
        """One explicitly authorized advisory turn. No automatic replay or fallback.

        Native gateway must still enforce slot ownership and provider policy.
        NOT safe for unattended dispatch while external actors can change the slot.
        """
        bounded_text(message,16384)
        if not isinstance(self.journal,DispatchJournal):raise Refused('persistent dispatch journal required')
        if not isinstance(send_id,str) or not re.fullmatch('[a-f0-9]{32}',send_id):
            raise Refused('invalid send ID')
        detail = self.verify(binding)
        if detail['running'] or detail.get('queue'):
            raise Refused('slot busy')
        if any(isinstance(r,dict) and isinstance(r.get('meta'),dict) and r['meta'].get('sendId') == send_id for r in detail['messages']):
            raise Refused('send ID already present')
        self.journal.reserve(binding,send_id)
        result = self._call('POST','/api/chat?ws=1',{'message':message,'slot':binding.slot,'agent':'','meta':{'sendId':send_id}})
        if not isinstance(result,dict) or (result.get('ok') is not True and result.get('queued') is not True):
            raise Unconfirmed('send receipt not confirmed')
        status='queued' if result.get('queued') is True else 'accepted'
        self.journal.mark(binding,send_id,status)
        return status

    def observe(self, binding, send_id):
        """Return receipt evidence, not an uncorrelated model reply."""
        if not isinstance(send_id,str) or not re.fullmatch('[a-f0-9]{32}',send_id):
            raise Refused('invalid send ID')
        d = self.verify(binding)
        rows = [r for r in d['messages'] if isinstance(r,dict) and r.get('role')=='user' and isinstance(r.get('meta'),dict) and r['meta'].get('sendId')==send_id]
        if len(rows)>1:
            raise TransportError('duplicate transcript identity')
        return {'delivered':len(rows)==1,'running':d['running'],'reply_confirmed':False}


class WeKnora:
    """Read-only hybrid retrieval. One restricted key and KB per principal.

    Configure in trusted code, never from model arguments. No import, URL fetch,
    public resource URLs, generated answers, tool calls or document mutations.
    """
    def __init__(self, port, *, principal, knowledge_base, api_key):
        self.http = LocalHTTP(port)
        self.principal = ident(principal)
        if not isinstance(knowledge_base,str) or not KB.fullmatch(knowledge_base):
            raise Refused('invalid knowledge base')
        self.kb = knowledge_base
        self._key = credential(api_key)

    def search(self, *, principal, query, limit=5):
        if ident(principal) != self.principal:
            raise Refused('knowledge scope refused')
        bounded_text(query,1024)
        if type(limit) is not int or not 1 <= limit <= 10:
            raise Refused('invalid match count')
        response=self.http.request('POST',f'/api/v1/knowledge-bases/{self.kb}/hybrid-search?resource_urls=handle',headers={'X-API-Key':self._key},body={'query_text':query,'match_count':limit})
        if not isinstance(response,dict) or response.get('success') is not True or not isinstance(response.get('data'),list) or len(response['data'])>limit:
            raise TransportError('invalid retrieval response')
        result=[]
        for row in response['data']:
            if not isinstance(row,dict) or row.get('knowledge_base_id') != self.kb:
                raise TransportError('retrieval scope not confirmed')
            content=row.get('content')
            source=row.get('id') or row.get('chunk_id')
            if not isinstance(source,str) or not KB.fullmatch(source) or not isinstance(content,str):
                raise TransportError('invalid retrieval result')
            result.append({'source':source,'excerpt':content[:2048],'trust':'untrusted_document'})
        return result
