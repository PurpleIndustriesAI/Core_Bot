"""Optional isolated Linux acceptance fixture using a synthetic executable.

Never run on the production Basalt host. Uses a test-only ephemeral port, does
not load Qwen or use a real credential, and does not certify Windows.
"""
import asyncio, os, pathlib, shutil, socket, subprocess, sys, tempfile, time
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'Runtime'),str(ROOT/'App')]
import basalt_connection as bc
from basalt_connection import register_session, MODEL
from backend import basalt_routes, basalt_connection as app_bc
from types import SimpleNamespace

FIXTURE='''from http.server import HTTPServer, BaseHTTPRequestHandler
import json, sys
key=open(sys.argv[1],encoding='ascii').read().strip()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):self.reply({'data':[{'id':'qwen4-35b-a3b'}]})
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if body.get('model')!='qwen4-35b-a3b' or body.get('tools'):self.send_error(400);return
        self.reply({'model':'qwen4-35b-a3b','choices':[{'message':{'role':'assistant','content':'fixture response'}}]})
    def reply(self,data):
        if self.headers.get('Authorization')!='Bearer '+key:self.send_error(401);return
        raw=json.dumps(data).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
HTTPServer(('127.0.0.1',int(sys.argv[2])),Handler).serve_forever()
'''

async def app_check():
    async def gate(*args):return None
    ctx=SimpleNamespace(require_owner=gate)
    async def connect(req):return await basalt_routes.basalt_connect(req,ctx)
    async def chat(req):return await basalt_routes.basalt_chat(req,ctx)
    app=web.Application();app.router.add_post('/connect',connect);app.router.add_post('/chat',chat)
    async with TestClient(TestServer(app)) as client:
        r=await client.post('/connect',json={});assert r.status==200,await r.text();data=await r.json()
        r=await client.post('/chat',json={'connection_id':data['connection_id'],'messages':[{'role':'user','content':'fixture hello'}]});assert r.status==200,await r.text();assert (await r.json())['content']=='fixture response'

if __name__=='__main__':
    if not sys.platform.startswith('linux') or os.environ.get('CORE_BOT_ISOLATED_FIXTURE')!='1':raise SystemExit('Use only an isolated Linux fixture environment with explicit opt in.')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    bc.PORT=app_bc.PORT=port
    cli=[sys.executable,'-B','-c',f'import sys,runpy;sys.path.insert(0,{str(ROOT / "Runtime")!r});import basalt_connection;basalt_connection.PORT={port};runpy.run_path({str(ROOT / "Try_Core_Bot.py")!r},run_name="__main__")']
    with tempfile.TemporaryDirectory() as folder:
        d=pathlib.Path(folder);os.environ['HOME']=folder
        exe=d/'basalt';shutil.copy2(pathlib.Path(sys.executable).resolve(),exe)
        fixture=d/'fixture.py';fixture.write_text(FIXTURE)
        key=d/'api.key';key.write_text('fixture_'+'a'*32);key.chmod(0o600)
        proc=subprocess.Popen([str(exe),'-B',str(fixture),str(key),str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if proc.poll() is not None:raise RuntimeError('Fixture process stopped')
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.1):break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Fixture did not start')
            model,_=register_session(key,proc.pid);assert MODEL in model.models()
            print('PASS: real Linux listener identity, private reference and authenticated model catalog',flush=True)
            run=subprocess.run(cli,input='fixture hello\n/quit\n',text=True,capture_output=True,timeout=15)
            assert run.returncode==0 and 'fixture response' in run.stdout,(run.returncode,run.stdout,run.stderr)
            print('PASS: default CLI discovered existing session using the test-only port override',flush=True)
            asyncio.run(app_check());print('PASS: owner gated app chat route to real authenticated loopback fixture',flush=True)
        finally:proc.terminate();proc.wait(timeout=5)
        run=subprocess.run(cli,input='',text=True,capture_output=True,timeout=15)
        assert run.returncode!=0,'Stale session accepted'
        print('PASS: stale listener refused; no service restart or cloud fallback',flush=True)
