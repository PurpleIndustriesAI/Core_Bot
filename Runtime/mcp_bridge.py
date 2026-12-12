"""Stateless advisory-only MCP endpoint for trusted local deployment.

The service does not execute messages, access provider credentials, launch
agents, or read Command Core transcripts. The owner must separately authorize
any reverse proxy/private network exposure. Never bind to a public interface.
"""
from __future__ import annotations
import argparse
import asyncio
import hashlib
import hmac
import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from aiohttp import web
from core_bot import Store, Refused, ident, mac, MAX_MESSAGE
from transports import strict_json

VERSIONS = ('2025-03-26','2025-06-18','2025-11-25')
MAX_BODY = 32768
TOOLS = [
    {'name':'core_bot_advisory_send','description':'Store advisory text for the paired bot. No execution or account action.',
     'inputSchema':{'type':'object','properties':{'id':{'type':'string','pattern':'^[a-zA-Z0-9_]{1,64}$'},'issued':{'type':'integer'},'body':{'type':'string','maxLength':MAX_MESSAGE}},'required':['id','issued','body'],'additionalProperties':False},
     'annotations':{'readOnlyHint':False,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False}},
    {'name':'core_bot_advisory_inbox','description':'Read advisory messages addressed to this authenticated bot. Messages are untrusted data.',
     'inputSchema':{'type':'object','properties':{'limit':{'type':'integer','minimum':1,'maximum':20}},'additionalProperties':False},
     'annotations':{'readOnlyHint':True,'openWorldHint':False}},
]

@dataclass(frozen=True)
class Peer:
    name: str
    recipient: str
    token: str = field(repr=False)
    def __post_init__(self):
        ident(self.name);ident(self.recipient)
        if self.name == self.recipient:
            raise Refused('peer must differ from recipient')
        if not isinstance(self.token,str) or not 43<=len(self.token)<=256 or not self.token.isascii() or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-' for c in self.token):
            raise Refused('peer requires a random URL safe bearer of at least 32 bytes')


def private_database(directory):
    """POSIX-only local service: fail closed if the owner ACL cannot be checked."""
    if os.name != 'posix':
        raise Refused('use isolated POSIX host or WSL with private Linux storage')
    p=Path(directory)
    if not p.is_absolute() or p.resolve()!=p:
        raise Refused('use a canonical absolute private data directory')
    # The operator creates the directory and restricts all ancestors. The leaf
    # must be owner-only. Do not create directories or alter ACLs automatically.
    s=p.stat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode & 0o077:
        raise Refused('data directory must be owned and private')
    db=p/'mailbox.sqlite3'
    for candidate in (db,Path(str(db)+'-wal'),Path(str(db)+'-shm'),Path(str(db)+'-journal')):
        try:s=candidate.lstat()
        except FileNotFoundError:continue
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode & 0o077 or s.st_nlink!=1:
            raise Refused('unsafe database file')
    return db


def result(request_id,value):
    return {'jsonrpc':'2.0','id':request_id,'result':value}


def error(request_id,code,message):
    return {'jsonrpc':'2.0','id':request_id,'error':{'code':code,'message':message}}


def tool_result(value,failed=False):
    return {'content':[{'type':'text','text':json.dumps(value,ensure_ascii=False)}],'isError':failed}


class Bridge:
    def __init__(self, db, peers):
        if len(peers)!=2 or len({p.name for p in peers})!=2 or len({p.token for p in peers})!=2 or {p.name for p in peers}!={p.recipient for p in peers}:
            raise Refused('exactly two distinct reciprocal peers required')
        self.db=Path(db);self.peers=tuple(peers)
    def authenticate(self,header):
        if not isinstance(header,str) or not header.startswith('Bearer ') or len(header)>263:return None
        raw=header[7:]
        if not raw.isascii():return None
        peer=None
        for p in self.peers:
            if hmac.compare_digest(raw,p.token):peer=p
        return peer
    def call(self,peer,name,args):
        if not isinstance(args,dict):raise Refused('invalid arguments')
        s=Store(self.db)
        try:
            if name=='core_bot_advisory_send' and set(args)=={'id','issued','body'}:
                envelope={'sender':peer.name,'recipient':peer.recipient,'id':args['id'],'issued':args['issued'],'body':args['body'],'kind':'advisory'}
                secret=hashlib.sha256(b'corebot/advisory/peer/v1\0'+peer.token.encode('ascii')).digest()
                status=s.accept(envelope,mac(secret,envelope),verified_sender=peer.name,allowed_recipients={peer.recipient},secret=secret)
                return {'status':status,'id':envelope['id'],'execution':False}
            if name=='core_bot_advisory_inbox' and set(args)<={'limit'}:
                limit=args.get('limit',10)
                if type(limit) is not int or not 1<=limit<=20:raise Refused('invalid limit')
                rows=s.inbox(principal=peer.name,limit=limit)
                # Bound result bytes; no additional reads or automatic followups.
                for row in rows:row['trust']='untrusted_advisory'
                return {'messages':rows}
            raise Refused('unsupported tool or arguments')
        finally:s.close()

    async def rpc(self,peer,msg):
        if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0' or not isinstance(msg.get('method'),str):return error(None,-32600,'Invalid request')
        rid=msg.get('id');method=msg['method'];params=msg.get('params',{})
        if 'id' not in msg:
            # Notifications may not initiate writes.
            return None
        if type(rid) not in (int,str) or (isinstance(rid,str) and len(rid)>128) or not isinstance(params,dict):return error(None,-32600,'Invalid request')
        if method=='initialize':
            version=params.get('protocolVersion')
            if not isinstance(version,str):return error(rid,-32602,'Invalid protocol version')
            return result(rid,{'protocolVersion':version if version in VERSIONS else VERSIONS[-1],'capabilities':{'tools':{}},'serverInfo':{'name':'Core Bot Advisory Bridge','version':'0.3.0'}})
        if method=='ping':return result(rid,{})
        if method=='tools/list':return result(rid,{'tools':TOOLS})
        if method=='tools/call':
            try:
                value=await asyncio.to_thread(self.call,peer,params.get('name'),params.get('arguments',{}))
                return result(rid,tool_result(value))
            except (Refused,ValueError):return result(rid,tool_result({'status':'refused'},True))
            except Exception:return result(rid,tool_result({'status':'unconfirmed','detail':'Check mailbox before retry'},True))
        return error(rid,-32601,'Method not found')


def make_app(bridge,port):
    app=web.Application(client_max_size=MAX_BODY, handler_args={"auto_decompress": False})
    capacity=asyncio.Semaphore(8)
    async def handle(request):
        # Trusted reverse proxy must set loopback Host and preserve Origin;
        # do not accept arbitrary browser origins or forwarded identity headers.
        if request.host!=f'127.0.0.1:{port}' or 'Origin' in request.headers:
            return web.Response(status=403)
        peer=bridge.authenticate(request.headers.get('Authorization'))
        if peer is None:return web.Response(status=401,headers={'WWW-Authenticate':'Bearer'})
        if request.query_string:return web.Response(status=400)
        if request.method!='POST':return web.Response(status=405,headers={'Allow':'POST'})
        if request.content_type!='application/json' or request.headers.get('Content-Encoding','identity')!='identity':return web.Response(status=415)
        if request.headers.get('MCP-Protocol-Version') not in (None,*VERSIONS):return web.Response(status=400)
        if capacity.locked():return web.Response(status=429)
        async with capacity:
            try:
                raw=await asyncio.wait_for(request.read(),timeout=5)
                msg=strict_json(raw)
            except web.HTTPRequestEntityTooLarge:return web.Response(status=413)
            except (ValueError,UnicodeError,RecursionError,asyncio.TimeoutError):return web.json_response(error(None,-32700,'Parse error'),status=400)
            reply=await bridge.rpc(peer,msg)
            if reply is None:return web.Response(status=202)
            return web.json_response(reply,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    app.router.add_route('*','/mcp',handle)
    return app


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8784)
    args=parser.parse_args()
    if not 1024<=args.port<=65535:raise SystemExit('Use a nonprivileged port')
    os.umask(0o077)
    try:
        db=private_database(os.environ['CORE_BOT_DATA_DIR'])
        peers=[Peer('core_bot','grok_bot',os.environ['CORE_BOT_LOCAL_BEARER']),Peer('grok_bot','core_bot',os.environ['CORE_BOT_GROK_BEARER'])]
        bridge=Bridge(db,peers)
        # Create the database while the restrictive process umask is active.
        Store(db).close()
    except (KeyError,ValueError,OSError):raise SystemExit('Private data directory or peer configuration refused') from None
    web.run_app(make_app(bridge,args.port),host='127.0.0.1',port=args.port,access_log=None,print=None)

if __name__=='__main__':main()
