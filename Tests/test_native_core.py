import json, os, sys, tempfile, time, unittest, threading, importlib.util
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Native'))
from Basalt_ACP import Agent, RpcError, MODEL, MAX_NATIVE_CONTEXT_BYTES
from local_trial import LocalHTTPError
from Prepare import transform, FLEET, BRAND, ENTRY, replace_once
from Task_Handoff import Journal, validate

class FakeModel:
    def chat(self, model, messages, max_tokens, *, max_context_bytes):
        assert model==MODEL
        assert max_context_bytes == MAX_NATIVE_CONTEXT_BYTES
        return 'fixture output'

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.events=[];self.agent=Agent(self.events.append,lambda:(FakeModel(),'fixture'))
        self.call('initialize',{'protocolVersion':1})
        self.sid=self.call('session/new',{})['sessionId']
    def call(self,method,params):return self.agent.handle({'jsonrpc':'2.0','id':1,'method':method,'params':params})
    def test_prompt(self):
        prompt = ('Workspace and persona instructions. ' * 1300) + '\n\nyo'
        self.call('session/prompt',{'sessionId':self.sid,'prompt':[{'type':'text','text':prompt}]})
        for _ in range(100):
            if self.agent.active is None:break
            time.sleep(.01)
        self.assertEqual(self.events[-1]['result']['stopReason'],'end_turn')
        self.assertEqual(self.events[0]['params']['update']['content']['text'],'fixture output')

    def test_empty_and_large_prompts_report_different_errors(self):
        cases = [(' ', 'Enter a message'), ('é' * MAX_NATIVE_CONTEXT_BYTES, 'conversation is too long')]
        for prompt, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(RpcError, error):
                self.call('session/prompt', {'sessionId': self.sid, 'prompt': [{'type': 'text', 'text': prompt}]})

    def test_remote_backend_failure_names_rac(self):
        completed = threading.Event()
        def emit(event):
            self.events.append(event)
            completed.set()
        def unavailable():
            raise LocalHTTPError(502)
        self.agent.emit = emit
        self.agent.connector = unavailable
        with patch.dict(os.environ, CORE_BOT_BASALT_MODE='rac_remote'):
            self.call('session/prompt', {'sessionId': self.sid, 'prompt': [{'type': 'text', 'text': 'yo'}]})
            self.assertTrue(completed.wait(2))
        self.assertIn('Basalt is unavailable over RAC', self.events[-1]['error']['message'])
    def test_tools_and_images_refused(self):
        for method,params in [('tools/call',{}),('session/prompt',{'sessionId':self.sid,'prompt':[{'type':'image','data':'x'}]}),('session/set_model',{'sessionId':self.sid,'modelId':'other'})]:
            with self.assertRaises(RpcError):self.call(method,params)
    def test_notification_no_mutation(self):
        with self.assertRaises(RpcError):self.agent.handle({'jsonrpc':'2.0','method':'session/new'})
        self.assertEqual(len(self.agent.sessions),1)
    def test_wrong_session(self):
        with self.assertRaises(RpcError):self.call('session/delete',{'sessionId':'bogus'})
    def test_cancel(self):
        ready=threading.Event();release=threading.Event()
        class Slow:
            def chat(self,*args,**kwargs):ready.set();release.wait(2);return 'late reply'
        self.agent.connector=lambda:(Slow(),'fixture')
        self.call('session/prompt',{'sessionId':self.sid,'prompt':[{'type':'text','text':'hello'}]})
        self.assertTrue(ready.wait(1)); self.call('session/cancel',{'sessionId':self.sid});release.set()
        for _ in range(100):
            if self.agent.active is None:break
            time.sleep(.01)
        self.assertEqual(self.events[-1]['result']['stopReason'],'cancelled');self.assertEqual(len(self.agent.sessions[self.sid]),1)
    def test_transform(self):
        original='export const DEFAULT_FLEET: InstanceConfigMap = {\n  old: {},\n};\nexport const PRODUCT_FLEET_ADDITIONS = {\n  old: {},\n};\n'
        patched=transform(FLEET,original);self.assertEqual(patched.count(ENTRY),2);self.assertEqual(patched.replace(ENTRY,''),original)
        with self.assertRaises(ValueError):transform(FLEET,patched.replace('export const DEFAULT_FLEET','unexpected'))

@unittest.skipIf(os.name=='nt','POSIX fixture ACL; Windows native ACL acceptance required')
class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.j=Journal(Path(self.tmp.name));self.raw=(ROOT/'Config'/'Task_Handoff_Example.json').read_bytes()
    def tearDown(self):self.j.close();self.tmp.cleanup()
    def test_dedup_and_conflict(self):
        self.assertEqual(self.j.import_task(self.raw),'imported');self.assertEqual(self.j.import_task(self.raw),'duplicate')
        o=json.loads(self.raw);o['goal']='changed'
        with self.assertRaises(ValueError):self.j.import_task(json.dumps(o).encode())
    def test_owner_workflow(self):
        self.j.import_task(self.raw); args=('grok_bot','EXAMPLE_001')
        with self.assertRaises(ValueError):self.j.draft(*args)
        with self.assertRaises(ValueError):self.j.transition(*args,'verified','claimed')
        self.j.transition(*args,'approved','reviewed');self.assertIn('untrusted',self.j.draft(*args))
        self.j.transition(*args,'dispatched','actual receipt');self.j.transition(*args,'verified','owner verified evidence')
        with self.assertRaises(ValueError):self.j.draft(*args)
        self.assertEqual(self.j.get(*args)[2],'verified')
    def test_malformed(self):
        for raw in (b'{"schema":1,"schema":1}',b'x'*65537,b'{}'):
            with self.assertRaises(ValueError):validate(raw)

if __name__=='__main__':unittest.main()
