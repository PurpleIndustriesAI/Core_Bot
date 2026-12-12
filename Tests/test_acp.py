import asyncio
import json
import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'Runtime'))
from acp_client import ACPClient, ACPError, MAX_LINE

# A real subprocess exercises framing, request identity, auth, permission denial,
# session updates and cancellation without opening a real model account.
FIXTURE=r'''
import json,sys
mode=sys.argv[1]
def emit(x):print(json.dumps(x),flush=True)
def reply(m,r):emit({'jsonrpc':'2.0','id':m['id'],'result':r})
def update(s,t):emit({'jsonrpc':'2.0','method':'session/update','params':{'sessionId':s,'update':{'sessionUpdate':'agent_message_chunk','content':{'type':'text','text':t}}}})
for line in sys.stdin:
 m=json.loads(line);method=m.get('method');p=m.get('params',{})
 if method=='initialize':
  assert not p['clientCapabilities']['fs']['readTextFile'] and not p['clientCapabilities']['terminal']
  reply(m,{'protocolVersion':1,'authMethods':[{'id':'cached_token'}]})
 elif method=='authenticate':reply(m,{})
 elif method=='session/new':
  assert p['mcpServers']==[]
  reply(m,{'sessionId':'fixture-session'})
 elif method=='session/prompt':
  if mode=='mismatch':emit({'jsonrpc':'2.0','id':999,'result':{'stopReason':'end_turn'}});continue
  if mode=='badjson':print('not JSON',flush=True);continue
  if mode=='timeout':continue
  if mode=='cancel':
   c=json.loads(sys.stdin.readline());assert c['method']=='session/cancel' and c['params']['sessionId']=='fixture-session';reply(m,{'stopReason':'cancelled'});continue
  emit({'jsonrpc':'2.0','id':'agent-permission','method':'session/request_permission','params':{'sessionId':'fixture-session'}})
  denied=json.loads(sys.stdin.readline());assert denied['result']['outcome']['outcome']=='cancelled'
  emit({'jsonrpc':'2.0','id':'agent-file','method':'fs/read_text_file','params':{'path':'not-used'}})
  denied=json.loads(sys.stdin.readline());assert denied['error']['code']==-32601
  update('wrong-session','wrong answer')
  if mode=='large':update('fixture-session','x'*70000)
  else:
   update('fixture-session','ACK');update('fixture-session','123')
  reply(m,{'stopReason':'end_turn'})
'''
class ACPTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):self.p=None
    async def asyncTearDown(self):
        if self.p:
            if self.p.stdin:self.p.stdin.close()
            if self.p.returncode is None:self.p.kill()
            await self.p.wait()
    async def connect(self,mode='ok',timeout=5):
        self.p=await asyncio.create_subprocess_exec(sys.executable,'-u','-c',FIXTURE,mode,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=MAX_LINE)
        c=ACPClient(self.p.stdout,self.p.stdin,timeout=timeout);await c.initialize();await c.authenticate('cached_token');await c.new_session('fixture');return c
    async def test_roundtrip_and_deny_tools(self):
        c=await self.connect();r=await c.prompt('test');self.assertEqual((r.text,r.stop_reason),('ACK123','end_turn'))
    async def test_second_turn(self):
        c=await self.connect();await c.prompt('test');self.assertEqual((await c.prompt('test again')).text,'ACK123')
    async def test_mismatch(self):
        c=await self.connect('mismatch')
        with self.assertRaises(ACPError):await c.prompt('test')
        self.assertTrue(c.broken)
        with self.assertRaises(ACPError):await c.prompt('test')
    async def test_bad_json(self):
        c=await self.connect('badjson')
        with self.assertRaises(ACPError):await c.prompt('test')
    async def test_output_bound(self):
        c=await self.connect('large')
        with self.assertRaises(ACPError):await c.prompt('test')
    async def test_timeout(self):
        c=await self.connect('timeout',timeout=5);c.timeout=.2
        with self.assertRaises(asyncio.TimeoutError):await c.prompt('test')
        self.assertTrue(c.broken)
    async def test_cancel(self):
        c=await self.connect('cancel');task=asyncio.create_task(c.prompt('test'));await asyncio.sleep(.03);await c.cancel();self.assertEqual((await task).stop_reason,'cancelled')
    async def test_auth_not_advertised(self):
        c=await self.connect()
        with self.assertRaises(ACPError):await c.authenticate('other')
if __name__=='__main__':unittest.main()
