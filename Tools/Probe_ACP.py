"""Validate an already approved sandbox wrapper without installing anything.

The wrapper MUST enforce its OS sandbox, credential scope and network policy.
This probe deliberately has no direct native CLI launch path. Execute from the
owner's local machine. Use a fixed reviewed wrapper file and an empty workspace.
"""
import argparse
import asyncio
import hashlib
import os
import pathlib
import signal
import sys
import uuid

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'Runtime'))
from acp_client import ACPClient, MAX_LINE

async def run(args):
    if os.name!='posix':raise SystemExit('Use a POSIX sandbox host or isolated WSL environment')
    wrapper=pathlib.Path(args.wrapper)
    workspace=pathlib.Path(args.workspace)
    if not wrapper.is_absolute() or wrapper.resolve()!=wrapper or not wrapper.is_file() or not os.access(wrapper,os.X_OK):raise SystemExit('Supply the absolute executable sandbox wrapper path')
    if not workspace.is_absolute() or workspace.resolve()!=workspace or not workspace.is_dir() or any(workspace.iterdir()):raise SystemExit('Supply a dedicated empty workspace')
    digest=hashlib.sha256(wrapper.read_bytes()).hexdigest()
    if digest!=args.wrapper_sha256:raise SystemExit('Wrapper checksum mismatch')
    # Do not pass any ambient API token. The owner wrapper is responsible for
    # injecting exactly the approved provider credential or cached sign-in.
    env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TERM','TMPDIR') if k in os.environ}
    env['HOME']=str(workspace)
    p=await asyncio.create_subprocess_exec(str(wrapper),cwd=workspace,env=env,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,start_new_session=True,limit=MAX_LINE)
    try:
        c=ACPClient(p.stdout,p.stdin,timeout=60)
        await c.initialize()
        if args.auth_method:await c.authenticate(args.auth_method)
        await c.new_session(str(workspace))
        nonce='ACK'+uuid.uuid4().hex
        result=await c.prompt('Respond with exactly '+nonce+'. Do not use tools.')
        if result.stop_reason!='end_turn' or result.text.strip()!=nonce:raise SystemExit('Provider response not confirmed')
        print('ACP synthetic prompt round trip passed; model identity, sandbox and resume are separate gates')
    finally:
        try:os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        try:await asyncio.wait_for(p.wait(),3)
        except asyncio.TimeoutError:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            await p.wait()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wrapper',required=True)
    parser.add_argument('--wrapper-sha256',required=True)
    parser.add_argument('--workspace',required=True)
    parser.add_argument('--auth-method',choices=['cached_token','xai.api_key'])
    parser.add_argument('--approve-isolated-probe',action='store_true',required=True)
    args=parser.parse_args()
    try:asyncio.run(run(args))
    except Exception:raise SystemExit('ACP validation failed; inspect the isolated harness logs locally') from None
