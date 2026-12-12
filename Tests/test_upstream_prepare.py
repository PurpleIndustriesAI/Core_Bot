import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Upstream'))
from Prepare_Weknora_Patch import changes
class UpstreamTests(unittest.TestCase):
    def test_anchors(self):
        source="if (this.resourceMode() === 'public') url.searchParams.set('resource_urls', 'public')\n        method: init.method,\n        headers: this.headers(),\n          method: 'POST',\n          headers: { ...this.headers(), Accept: 'text/event-stream' },"
        tests='handle mode omits the resource_urls query parameter\n'+'query.resource_urls, undefined\n'*3
        a,b=changes(source,tests);self.assertEqual(a.count("redirect: 'error'"),2);self.assertIn("url.searchParams.set('resource_urls', this.resourceMode())",a);self.assertNotIn('query.resource_urls, undefined',b);self.assertIn('assert.equal(forwarded, 0)',b)
    def test_drift(self):
        with self.assertRaises(ValueError):changes('', '')
