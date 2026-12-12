import sys, pathlib, unittest, tempfile, json, threading, hashlib, subprocess, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'Runtime'))
from local_trial import LocalModel, TrialError, read_reviewed_text, MAX_CONTEXT

class TrialTests(unittest.TestCase):
    def setUp(self):
        self.calls=[];self.response_model='qwen';self.status=200;self.reply=None
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):self.respond()
            def do_POST(self):self.respond()
            def respond(self):
                raw=self.rfile.read(int(self.headers.get('Content-Length','0')))
                owner.calls.append((self.path, self.headers.get('Authorization'),json.loads(raw) if raw else None))
                if self.path=='/v1/models':payload={'data':[{'id':'qwen'}]};status=200
                else:payload=owner.reply if owner.reply is not None else {'model':owner.response_model,'choices':[{'message':{'role':'assistant','content':'verified fixture'}}]};status=owner.status
                raw=json.dumps(payload).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start()
        self.model=LocalModel(self.server.server_address[1],'fixture')
        self.msg=[{'role':'user','content':'Hello'}]
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def test_real_http_roundtrip(self):
        self.assertEqual(self.model.chat('qwen',self.msg),'verified fixture')
        self.assertEqual([r[0] for r in self.calls],['/v1/models','/v1/chat/completions'])
        self.assertEqual(self.calls[1][1],'Bearer fixture');self.assertFalse(self.calls[1][2]['stream']);self.assertNotIn('tools',self.calls[1][2])
    def test_wrong_model_not_sent(self):
        with self.assertRaises(TrialError):self.model.chat('unknown',self.msg)
        self.assertEqual(len(self.calls),1)
    def test_response_identity(self):
        self.response_model='wrong'
        with self.assertRaises(TrialError):self.model.chat('qwen',self.msg)
    def test_denial_no_retry(self):
        self.status=403
        with self.assertRaises(TrialError):self.model.chat('qwen',self.msg)
        self.assertEqual(len(self.calls),2)
    def test_redirect_no_follow(self):
        self.status=302
        with self.assertRaises(TrialError):self.model.chat('qwen',self.msg)
        self.assertEqual(len(self.calls),2)
    def test_tools_refused(self):
        self.reply={'model':'qwen','choices':[{'message':{'role':'assistant','content':'text','tool_calls':[{}]}}]}
        with self.assertRaises(TrialError):self.model.chat('qwen',self.msg)
    def test_context_bound(self):
        with self.assertRaises(TrialError):self.model.chat('qwen',[{'role':'user','content':'x'*(MAX_CONTEXT+1)}])
        self.assertEqual(len(self.calls),1)

    def test_native_context_limit_counts_bytes(self):
        messages = [{'role': 'user', 'content': 'é' * 23_000}]
        self.assertEqual(self.model.chat('qwen', messages, max_context_bytes=96 * 1024), 'verified fixture')
        with self.assertRaisesRegex(TrialError, 'Context exceeds'):
            self.model.chat('qwen', messages, max_context_bytes=45_999)
        self.assertEqual([row[0] for row in self.calls], ['/v1/models', '/v1/chat/completions', '/v1/models'])
    def test_invalid_port(self):
        with self.assertRaises(TrialError):LocalModel(80)
    def test_artifact_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d).resolve();p=root/'report.txt';p.write_bytes(b'report');item=read_reviewed_text(root,p.name)
            self.assertEqual(item['sha256'],hashlib.sha256(b'report').hexdigest());self.assertEqual(item['text'],'report')
    def test_artifact_escape(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ('../secret.txt','C:secret.txt','file.exe','file.txt:secret','CON.txt','LPT1.txt'):
                with self.subTest(name=name),self.assertRaises(TrialError):read_reviewed_text(pathlib.Path(d).resolve(),name)
    def test_artifact_link(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d).resolve();(root/'real.txt').write_text('private')
            try:(root/'link.txt').symlink_to(root/'real.txt')
            except OSError:self.skipTest('Symlink creation needs Developer Mode or SeCreateSymbolicLinkPrivilege on Windows')
            with self.assertRaises(TrialError):read_reviewed_text(root,'link.txt')
    def test_artifact_large(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d).resolve();(root/'large.txt').write_bytes(b'x'*12001)
            with self.assertRaises(TrialError):read_reviewed_text(root,'large.txt')

    def test_interactive_cli(self):
        root=pathlib.Path(__file__).resolve().parents[1]
        run=subprocess.run([sys.executable,'-B',str(root/'Try_Core_Bot.py'),'--port',str(self.server.server_address[1]),'--model','qwen'],input='hello\n/quit\n',text=True,capture_output=True,timeout=10,env={**os.environ,'CORE_BOT_MODEL_TOKEN':'fixture'})
        self.assertEqual(run.returncode,0,run.stderr);self.assertIn('Core Bot: verified fixture',run.stdout)
        self.assertEqual([r[0] for r in self.calls],['/v1/models','/v1/models','/v1/chat/completions'])
