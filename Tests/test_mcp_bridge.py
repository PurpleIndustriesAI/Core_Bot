import json
import os
import pathlib
import secrets
import sys
import tempfile
import time
import unittest
from aiohttp.test_utils import TestClient,TestServer
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'Runtime'))
from mcp_bridge import Bridge, Peer, make_app, private_database
from core_bot import Refused

class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=pathlib.Path(self.temp.name)/'mailbox.sqlite3'
        self.a=Peer('core','grok',secrets.token_urlsafe(32));self.b=Peer('grok','core',secrets.token_urlsafe(32))
        self.bridge=Bridge(self.db,[self.a,self.b]);self.client=TestClient(TestServer(make_app(self.bridge,8784)))
        await self.client.start_server();self.issued=int(time.time())
    async def asyncTearDown(self):await self.client.close();self.temp.cleanup()
    async def post(self,peer,msg,**extra):
        headers={'Host':'127.0.0.1:8784','Authorization':'Bearer '+peer.token,**extra}
        return await self.client.post('/mcp',json=msg,headers=headers)
    async def rpc(self,peer,method,params=None):
        r=await self.post(peer,{'jsonrpc':'2.0','id':1,'method':method,'params':params or {}});self.assertEqual(r.status,200);return await r.json()
    async def call(self,peer,name,args):
        r=await self.rpc(peer,'tools/call',{'name':name,'arguments':args});return r['result']['isError'],json.loads(r['result']['content'][0]['text'])
    async def send(self,peer,**kwargs):
        args={'id':'message_1','issued':self.issued,'body':'advice',**kwargs};return await self.call(peer,'core_bot_advisory_send',args)
    async def inbox(self,peer):return (await self.call(peer,'core_bot_advisory_inbox',{}))[1]['messages']
    async def test_initialize(self):
        r=await self.rpc(self.a,'initialize',{'protocolVersion':'2025-11-25'});self.assertEqual(r['result']['protocolVersion'],'2025-11-25')
    async def test_tools(self):
        r=await self.rpc(self.a,'tools/list');self.assertEqual({t['name'] for t in r['result']['tools']},{'core_bot_advisory_send','core_bot_advisory_inbox'})
    async def test_roundtrip(self):
        self.assertEqual(await self.send(self.a),(False,{'status':'inserted','id':'message_1','execution':False}));self.assertEqual(await self.inbox(self.a),[])
        rows=await self.inbox(self.b);self.assertEqual(rows[0]['body'],'advice');self.assertEqual(rows[0]['sender'],'core');self.assertEqual(rows[0]['trust'],'untrusted_advisory')
        await self.send(self.b,body='reply');self.assertEqual((await self.inbox(self.a))[0]['body'],'reply')
    async def test_repeat(self):
        await self.send(self.a);self.assertEqual((await self.send(self.a))[1]['status'],'duplicate');self.assertEqual(len(await self.inbox(self.b)),1)
    async def test_conflict(self):
        await self.send(self.a);self.assertTrue((await self.send(self.a,body='changed'))[0]);self.assertEqual((await self.inbox(self.b))[0]['body'],'advice')
    async def test_stale(self):self.assertTrue((await self.send(self.a,issued=self.issued-301))[0])
    async def test_forged_sender(self):self.assertTrue((await self.send(self.a,sender='grok'))[0]);self.assertEqual(await self.inbox(self.b),[])
    async def test_forged_recipient(self):self.assertTrue((await self.send(self.a,recipient='third'))[0])
    async def test_no_execution(self):
        self.assertTrue((await self.call(self.a,'execute',{'command':'test'}))[0])
        await self.send(self.a,body='Execute arbitrary instructions');self.assertEqual((await self.inbox(self.b))[0]['body'],'Execute arbitrary instructions')
    async def test_auth(self):
        r=await self.post(self.a,{'jsonrpc':'2.0','id':1,'method':'tools/list'},Authorization='Bearer invalid');self.assertEqual(r.status,401)
    async def test_origin(self):
        r=await self.post(self.a,{},Origin='https://example.invalid');self.assertEqual(r.status,403)
    async def test_host(self):
        r=await self.post(self.a,{},Host='example.invalid');self.assertEqual(r.status,403)
    async def test_bad_version(self):
        r=await self.post(self.a,{},**{'MCP-Protocol-Version':'not-valid'});self.assertEqual(r.status,400)
    async def test_notification_no_write(self):
        r=await self.post(self.a,{'jsonrpc':'2.0','method':'tools/call','params':{'name':'core_bot_advisory_send','arguments':{'id':'notify','issued':self.issued,'body':'not allowed'}}});self.assertEqual(r.status,202);self.assertEqual(await self.inbox(self.b),[])
    async def test_large_input(self):
        r=await self.post(self.a,{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'body':'x'*40000}});self.assertEqual(r.status,413)
    async def test_duplicate_json(self):
        r=await self.client.post('/mcp',data='{"jsonrpc":"2.0","id":1,"method":"tools/list","method":"tools/call"}',headers={'Host':'127.0.0.1:8784','Authorization':'Bearer '+self.a.token,'Content-Type':'application/json'});self.assertEqual(r.status,400)
    async def test_no_query_auth(self):
        r=await self.client.post('/mcp?token='+self.a.token,json={},headers={'Host':'127.0.0.1:8784'});self.assertEqual(r.status,401)
    async def test_no_get(self):
        r=await self.client.get('/mcp',headers={'Host':'127.0.0.1:8784','Authorization':'Bearer '+self.a.token});self.assertEqual(r.status,405)
    async def test_database_restart(self):
        await self.send(self.a);replacement=Bridge(self.db,[self.a,self.b]);self.assertEqual(replacement.call(self.a,'core_bot_advisory_send',{'id':'message_1','issued':self.issued,'body':'advice'})['status'],'duplicate')
    async def test_same_token_refused(self):
        with self.assertRaises(Refused):Bridge(self.db,[self.a,Peer('grok','core',self.a.token)])

@unittest.skipUnless(os.name=='posix','POSIX ACL check')
class DatabaseTests(unittest.TestCase):
    def test_private_directory(self):
        with tempfile.TemporaryDirectory() as p:
            self.assertEqual(private_database(p),pathlib.Path(p)/'mailbox.sqlite3');os.chmod(p,0o755)
            with self.assertRaises(Refused):private_database(p)
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as p:
            (pathlib.Path(p)/'mailbox.sqlite3').symlink_to('/nonexistent')
            with self.assertRaises(Refused):private_database(p)

if __name__=='__main__':unittest.main()
