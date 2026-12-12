"""Bounded ACP wire client for a separately sandboxed, operator-owned process.

This module is not a sandbox. Never use it to start an unconfined agent. It
advertises no client-side filesystem or terminal capability and denies all
agent-initiated requests; these controls do not confine native harness tools.
"""
from __future__ import annotations
import asyncio
import json
from dataclasses import dataclass
from transports import strict_json
from core_bot import Refused, bounded_text

MAX_LINE=262144
MAX_TEXT=65536
MAX_MESSAGES=4096

class ACPError(RuntimeError): pass

@dataclass(frozen=True)
class TurnResult:
    text: str
    stop_reason: str

class ACPClient:
    """One session on a dedicated connection, sequential requests only."""
    def __init__(self, reader, writer, *, timeout=30):
        if not 0<timeout<=120:raise Refused('invalid timeout')
        self.reader=reader;self.writer=writer;self.timeout=timeout
        self.counter=0;self.session=None;self.initialized=False;self.broken=False
        self.busy=False;self.auth_methods=set();self.text=[];self.size=0
        self._write_lock=asyncio.Lock()

    async def _write(self,msg):
        line=json.dumps(msg,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')+b'\n'
        if len(line)>MAX_LINE:raise ACPError('outgoing ACP frame too large')
        async with self._write_lock:
            self.writer.write(line)
            await asyncio.wait_for(self.writer.drain(),timeout=min(5,self.timeout))

    async def _read(self):
        try:line=await self.reader.readline()
        except (ValueError,asyncio.LimitOverrunError):raise ACPError('ACP frame exceeds limit') from None
        if not line or len(line)>MAX_LINE or not line.endswith(b'\n'):raise ACPError('ACP stream closed or invalid')
        try:msg=strict_json(line)
        except (ValueError,UnicodeError,RecursionError):raise ACPError('invalid ACP JSON') from None
        if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0':raise ACPError('invalid ACP envelope')
        return msg

    async def _agent_call(self,msg):
        # Never allow the remote harness to ask us to execute a tool. Even
        # permission prompts are cancelled, not silently authorized.
        if 'id' not in msg:return
        rid=msg['id']
        if type(rid) not in (str,int):raise ACPError('invalid agent request ID')
        if msg.get('method')=='session/request_permission':
            answer={'jsonrpc':'2.0','id':rid,'result':{'outcome':{'outcome':'cancelled'}}}
        else:
            answer={'jsonrpc':'2.0','id':rid,'error':{'code':-32601,'message':'Client tool not available'}}
        await self._write(answer)

    def _update(self,msg):
        p=msg.get('params')
        if not isinstance(p,dict) or p.get('sessionId')!=self.session:return
        u=p.get('update')
        if not isinstance(u,dict) or u.get('sessionUpdate')!='agent_message_chunk':return
        content=u.get('content')
        if not isinstance(content,dict) or content.get('type')!='text' or not isinstance(content.get('text'),str):return
        text=content['text'];self.size+=len(text.encode('utf-8'))
        if self.size>MAX_TEXT:raise ACPError('ACP output limit exceeded')
        self.text.append(text)

    async def request(self,method,params,*,capture=False):
        if self.broken or self.busy:raise ACPError('ACP connection unavailable or busy')
        self.busy=True;self.counter+=1;rid=self.counter
        self.text=[];self.size=0
        async def run():
            await self._write({'jsonrpc':'2.0','id':rid,'method':method,'params':params})
            for _ in range(MAX_MESSAGES):
                msg=await self._read()
                if 'method' in msg:
                    if 'id' in msg:await self._agent_call(msg)
                    elif capture and msg['method']=='session/update':self._update(msg)
                    continue
                if type(msg.get('id')) is not int or msg['id']!=rid:raise ACPError('ACP response identity mismatch')
                if 'error' in msg:raise ACPError('ACP request refused')
                if not isinstance(msg.get('result'),dict):raise ACPError('ACP result missing')
                return msg['result']
            raise ACPError('ACP message limit exceeded')
        try:return await asyncio.wait_for(run(),self.timeout)
        except BaseException:
            self.broken=True
            raise
        finally:self.busy=False

    async def initialize(self):
        if self.initialized:raise ACPError('already initialized')
        r=await self.request('initialize',{'protocolVersion':1,'clientCapabilities':{'fs':{'readTextFile':False,'writeTextFile':False},'terminal':False},'clientInfo':{'name':'Core Bot ACP probe','version':'0.3.0'}})
        if type(r.get('protocolVersion')) is not int or r['protocolVersion']!=1:raise ACPError('unsupported ACP version')
        methods=r.get('authMethods',[])
        if not isinstance(methods,list):raise ACPError('invalid auth methods')
        self.auth_methods={m['id'] for m in methods if isinstance(m,dict) and isinstance(m.get('id'),str)}
        self.initialized=True
        return r

    async def authenticate(self,method):
        if not self.initialized or method not in self.auth_methods:raise ACPError('auth method not advertised')
        return await self.request('authenticate',{'methodId':method,'_meta':{'headless':True}})

    async def new_session(self,cwd):
        if not self.initialized or self.session is not None:raise ACPError('session already exists or not initialized')
        r=await self.request('session/new',{'cwd':cwd,'mcpServers':[]})
        sid=r.get('sessionId')
        if not isinstance(sid,str) or not sid or len(sid)>256 or any(ord(c)<32 for c in sid):raise ACPError('invalid ACP session identity')
        self.session=sid
        return r

    async def prompt(self,text):
        if self.session is None:raise ACPError('session missing')
        bounded_text(text,16384)
        r=await self.request('session/prompt',{'sessionId':self.session,'prompt':[{'type':'text','text':text}]},capture=True)
        reason=r.get('stopReason')
        if reason not in ('end_turn','max_tokens','max_turn_requests','refusal','cancelled'):raise ACPError('invalid ACP stop reason')
        return TurnResult(''.join(self.text),reason)

    async def cancel(self):
        if self.session is None or not self.busy or self.broken:raise ACPError('no active ACP turn')
        await self._write({'jsonrpc':'2.0','method':'session/cancel','params':{'sessionId':self.session}})
