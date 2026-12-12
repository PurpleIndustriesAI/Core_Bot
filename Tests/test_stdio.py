import asyncio
import json
import os
import pathlib
import secrets
import socket
import sys
import tempfile
import time
import unittest
from aiohttp import web
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'Runtime'))
from mcp_bridge import Bridge,Peer,make_app
from mcp_stdio import forward

class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.a=Peer('core','grok',secrets.token_urlsafe(32));self.b=Peer('grok','core',secrets.token_urlsafe(32));self.bridge=Bridge(pathlib.Path(self.temp.name)/'mailbox.db',[self.a,self.b])
        self.sock=socket.socket();self.sock.bind(('127.0.0.1',0));self.port=self.sock.getsockname()[1]
        self.runner=web.AppRunner(make_app(self.bridge,self.port),access_log=None);await self.runner.setup();await web.SockSite(self.runner,self.sock).start()
        self.p=None
    async def asyncTearDown(self):
        if self.p:
            if self.p.stdin:self.p.stdin.close()
            await asyncio.wait_for(self.p.wait(),5)
        await self.runner.cleanup();self.temp.cleanup()
    async def test_actual_stdio_and_http_roundtrip(self):
        script=pathlib.Path(__file__).resolve().parents[1]/'Runtime'/'mcp_stdio.py'
        env=dict(os.environ,CORE_BOT_LOCAL_BEARER=self.a.token)
        self.p=await asyncio.create_subprocess_exec(sys.executable,str(script),'--port',str(self.port),env=env,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        async def call(i,m,p):
            self.p.stdin.write((json.dumps({'jsonrpc':'2.0','id':i,'method':m,'params':p})+'\n').encode());await self.p.stdin.drain()
            return json.loads(await asyncio.wait_for(self.p.stdout.readline(),5))
        self.assertEqual((await call(1,'initialize',{'protocolVersion':'2025-11-25'}))['result']['protocolVersion'],'2025-11-25')
        self.assertEqual(len((await call(2,'tools/list',{}))['result']['tools']),2)
        result=await call(3,'tools/call',{'name':'core_bot_advisory_send','arguments':{'id':'example','issued':int(time.time()),'body':'synthetic review'}})
        self.assertFalse(result['result']['isError']);self.assertEqual(self.bridge.call(self.b,'core_bot_advisory_inbox',{})['messages'][0]['body'],'synthetic review')
        self.bridge.call(self.b,'core_bot_advisory_send',{'id':'example','issued':int(time.time()),'body':'synthetic reply'})
        reply=await call(4,'tools/call',{'name':'core_bot_advisory_inbox','arguments':{}});self.assertEqual(json.loads(reply['result']['content'][0]['text'])['messages'][0]['body'],'synthetic reply')
        denied=await call(5,'tools/call',{'name':'shell','arguments':{}});self.assertIn('error',denied)
    async def test_bad_token(self):
        with self.assertRaises(ValueError):await asyncio.to_thread(forward,self.port,'invalid',{'jsonrpc':'2.0','id':1,'method':'tools/list'})
if __name__=='__main__':unittest.main()
