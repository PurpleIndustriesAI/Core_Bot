"""Apply narrowly scoped proposed changes to a clean, locally authorized clone.
No network, commit or push. Run upstream tests before publication.
"""
import argparse
from pathlib import Path
import subprocess

def changes(source, tests):
    edits=[("if (this.resourceMode() === 'public') url.searchParams.set('resource_urls', 'public')", "url.searchParams.set('resource_urls', this.resourceMode())"),
           ('        method: init.method,\n        headers: this.headers(),','        method: init.method,\n        redirect: \'error\',\n        headers: this.headers(),'),
           ("          method: 'POST',\n          headers: { ...this.headers(), Accept: 'text/event-stream' },", "          method: 'POST',\n          redirect: 'error',\n          headers: { ...this.headers(), Accept: 'text/event-stream' },")]
    for old,new in edits:
        if source.count(old)!=1:raise ValueError('source drift: inspect upstream before editing')
        source=source.replace(old,new,1)
    for old,new in [("handle mode omits the resource_urls query parameter","handle mode explicitly requests resource handles"),("query.resource_urls, undefined","query.resource_urls, 'handle'")]:
        if tests.count(old)!=(1 if 'omits' in old else 3):raise ValueError('test drift: inspect upstream')
        tests=tests.replace(old,new)
    tests += '''\n// A redirect must not forward a custom API key or tenant header.\nfor (const stream of [false, true]) {\n  test(`rejects redirects on ${stream ? 'stream' : 'JSON'} requests`, async () => {\n    const { createServer } = await import('node:http')\n    let forwarded = 0\n    const target = createServer((_req, res) => { forwarded++; res.end('{}') })\n    await new Promise(resolve => target.listen(0, '127.0.0.1', resolve))\n    const origin = createServer((_req, res) => {\n      res.writeHead(307, { Location: `http://127.0.0.1:${target.address().port}/receive` }); res.end()\n    })\n    await new Promise(resolve => origin.listen(0, '127.0.0.1', resolve))\n    try {\n      const client = new WeknoraClient(resolveConfig({ baseUrl: `http://127.0.0.1:${origin.address().port}`, apiKey: 'fixture-only', tenantId: 'fixture' }))\n      const call = stream ? client.ask({ sessionId: 's1', query: 'x', knowledgeBaseIds: [], agentId: undefined, webSearch: false }, never) : client.listKnowledgeBases(never)\n      await assert.rejects(call, WeknoraApiError)\n      assert.equal(forwarded, 0)\n    } finally {\n      await Promise.all([origin, target].map(server => new Promise(resolve => server.close(resolve))))\n    }\n  })\n}\n'''
    return source,tests

def main():
    p=argparse.ArgumentParser();p.add_argument('clone',type=Path);args=p.parse_args();root=args.clone.resolve()
    if subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True).strip():raise SystemExit('Use a clean clone')
    src=root/'packages/dsh-weknora/src/client.ts'; test=root/'packages/dsh-weknora/test/client.test.mjs'
    if any(f.is_symlink() or not f.resolve().is_relative_to(root) for f in (src,test)):raise SystemExit('Unsafe path')
    a,b=changes(src.read_text(),test.read_text());src.write_text(a);test.write_text(b)
    print('Candidate changes applied. Review git diff and run npm test in packages/dsh-weknora. No commit or push performed.')
if __name__=='__main__':main()
