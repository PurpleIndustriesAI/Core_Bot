import json
import pathlib
import sys
import threading
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'Runtime'))
from transports import (CoreGateway, Binding, LocalHTTP, WeKnora, Refused,
                        TransportError, Unconfirmed, HTTPRefusal, strict_json, DispatchJournal)

SLOT='corebot_'+'a'*32
MID='b'*32

class FakeGateway:
    def __init__(self):
        self.rows={}; self.calls=[]; self.override=None
        fixture=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_GET(self): self.dispatch()
            def do_POST(self): self.dispatch()
            def dispatch(self):
                length=int(self.headers.get('Content-Length','0'))
                body=json.loads(self.rfile.read(length)) if length else None
                fixture.calls.append((self.command,self.path,body))
                result=fixture.response(self.command,self.path,body,self.headers)
                status,payload=result[:2]
                mime=result[2] if len(result)>2 else 'application/json'
                raw=payload if isinstance(payload,bytes) else json.dumps(payload).encode()
                self.send_response(status);self.send_header('Content-Type',mime)
                self.send_header('Content-Length',str(len(raw)));self.end_headers()
                try:self.wfile.write(raw)
                except BrokenPipeError:pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.01},daemon=True);self.thread.start()
    @property
    def port(self):return self.server.server_address[1]
    def close(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def response(self,method,path,body,headers):
        if self.override is not None:
            result=self.override(method,path,body,headers)
            if result is not None:return result
        if path=='/api/apps/core-bot/token':
            return (200,{'token':'fixture'}) if headers.get('X-App-Secret')=='fixture' else (403,{})
        if path.startswith('/api/v1/'):
            if headers.get('X-API-Key')!='fixture':return 403,{}
            return 200,{'success':True,'data':[{'id':'chunk_1','knowledge_base_id':'kb_1','content':'relevant document','secret_extra':'discard'}]}
        if headers.get('Cookie')!=f'mc_token_{self.port}=fixture':return 403,{}
        if path=='/api/chat/slots':
            if method=='POST':
                key=body['name'];self.rows[key]={'key':key,'acp_backend':'codex','running':False,'messages':[],'queue':[]};return 200,{'key':key}
            return 200,[{'key':r['key'],'acp_backend':r['acp_backend']} for r in self.rows.values()]
        if path=='/api/chat?ws=1':
            row=self.rows.get(body['slot']);
            if row is None:return 404,{}
            row['messages'].append({'role':'user','meta':body['meta'],'content':body['message']});return 200,{'ok':True}
        if path.startswith('/api/chat/slots/'):
            key=path.split('/')[4].split('?')[0];row=self.rows.get(key)
            if row is None:return 404,{}
            if path.endswith('/provider'):
                if row['running']:return 409,{}
                row['acp_backend']=body['provider'];return 200,{'ok':True,'provider':body['provider']}
            return 200,row
        return 404,{}

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.f=FakeGateway();self.temp=tempfile.TemporaryDirectory();self.journal_path=pathlib.Path(self.temp.name)/'dispatch.db';self.journal=DispatchJournal(self.journal_path);self.g=CoreGateway.authenticate(self.f.port,'fixture',journal=self.journal);self.k=WeKnora(self.f.port,principal='bot1',knowledge_base='kb_1',api_key='fixture')
    def tearDown(self):self.f.close();self.temp.cleanup()
    def create(self):return self.g.create('Test bot','grok_build',registry={'grok_build'})
    def test_core_roundtrip_receipt(self):
        b=self.create();self.assertEqual(self.g.submit(b,'test',MID),'accepted');self.assertEqual(self.g.observe(b,MID),{'delivered':True,'running':False,'reply_confirmed':False})
    def test_no_duplicate_send(self):
        b=self.create();self.g.submit(b,'test',MID)
        with self.assertRaises(Refused):self.g.submit(b,'again',MID)
        self.assertEqual(sum(p=='/api/chat?ws=1' for _,p,_ in self.f.calls),1)
    def test_backend_drift_refused(self):
        b=self.create();self.f.rows[b.slot]['acp_backend']='codex'
        with self.assertRaises(TransportError):self.g.submit(b,'test',MID)
        self.assertFalse(any(p=='/api/chat?ws=1' for _,p,_ in self.f.calls))
    def test_busy_refused(self):
        b=self.create();self.f.rows[b.slot]['running']=True
        with self.assertRaises(Refused):self.g.submit(b,'test',MID)
    def test_foreign_slot_rejected(self):
        with self.assertRaises(Refused):self.g.detail('../foreign')
    def test_unknown_provider_rejected(self):
        with self.assertRaises(Refused):self.g.create('test','grok_bot',registry={'codex'})
    def test_wrong_auth(self):
        with self.assertRaises(HTTPRefusal):CoreGateway.authenticate(self.f.port,'bad')
    def test_no_false_reply_proof(self):
        b=self.create();self.f.rows[b.slot]['messages']=[{'role':'assistant','content':'old answer'}]
        self.assertFalse(self.g.observe(b,MID)['reply_confirmed']);self.assertFalse(self.g.observe(b,MID)['delivered'])
    def test_uncertain_no_retry(self):
        b=self.create();self.f.override=lambda m,p,d,h:(200,b'broken') if p=='/api/chat?ws=1' else None
        with self.assertRaises(Unconfirmed):self.g.submit(b,'test',MID)
        self.assertEqual(sum(p=='/api/chat?ws=1' for _,p,_ in self.f.calls),1)
    def test_weknora_scope(self):
        self.assertEqual(self.k.search(principal='bot1',query='query'),[{'source':'chunk_1','excerpt':'relevant document','trust':'untrusted_document'}]);self.assertEqual(self.f.calls[-1][1],'/api/v1/knowledge-bases/kb_1/hybrid-search?resource_urls=handle')
    def test_weknora_other_principal(self):
        n=len(self.f.calls)
        with self.assertRaises(Refused):self.k.search(principal='bot2',query='query')
        self.assertEqual(len(self.f.calls),n)
    def test_weknora_wrong_kb(self):
        self.f.override=lambda *a:(200,{'success':True,'data':[{'id':'x','knowledge_base_id':'other','content':'private'}]})
        with self.assertRaises(TransportError):self.k.search(principal='bot1',query='query')
    def test_weknora_missing_kb(self):
        self.f.override=lambda *a:(200,{'success':True,'data':[{'id':'x','content':'private'}]})
        with self.assertRaises(TransportError):self.k.search(principal='bot1',query='query')
    def test_weknora_limit(self):
        with self.assertRaises(Refused):self.k.search(principal='bot1',query='query',limit=100)
    def test_redirect_not_followed(self):
        self.f.override=lambda *a:(302,{})
        with self.assertRaises(HTTPRefusal):self.k.search(principal='bot1',query='query')
    def test_html_not_json(self):
        self.f.override=lambda *a:(200,b'<html>login</html>','text/html')
        with self.assertRaises(TransportError):self.g.detail(SLOT)
    def test_duplicate_json_fields(self):
        with self.assertRaises(ValueError):strict_json('{"x":1,"x":2}')
    def test_nonfinite_json(self):
        with self.assertRaises(ValueError):strict_json('{"x":NaN}')
    def test_journal_survives_uncertain_receipt(self):
        b=self.create();self.f.override=lambda m,p,d,h:(500,{}) if p=='/api/chat?ws=1' else None
        with self.assertRaises(Unconfirmed):self.g.submit(b,'test',MID)
        self.f.override=None
        replacement=CoreGateway.authenticate(self.f.port,'fixture',journal=DispatchJournal(self.journal_path))
        with self.assertRaises(Refused):replacement.submit(b,'test',MID)
        self.assertEqual(sum(p=='/api/chat?ws=1' for _,p,_ in self.f.calls),1)
    def test_no_journal_no_send(self):
        b=self.create();replacement=CoreGateway(self.f.port,'fixture')
        with self.assertRaises(Refused):replacement.submit(b,'test',MID)
    def test_bad_port(self):
        with self.assertRaises(Refused):LocalHTTP('https://example.invalid')
    def test_http_oversize(self):
        self.f.override=lambda *a:(200,b'x'*(2*1024*1024+1))
        with self.assertRaises(TransportError):self.g.detail(SLOT)
    def test_header_injection(self):
        with self.assertRaises(Refused):CoreGateway(self.f.port,'fixture\r\nInjected: value')

if __name__=='__main__':unittest.main()
