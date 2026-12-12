"""Guided setup of the actual pinned OpenMausBot source, with explicit dependency approval."""
from __future__ import annotations
import os
from pathlib import Path
import shutil
import subprocess
import sys
from Prepare import ROOT, prepare, REVISION, EXPECTED, transform, run_git, blob_id
from Launch import trial_env


def main():
    source = ROOT.parent / 'OpenMausBot_Source'
    node, pnpm = shutil.which('node'), shutil.which('pnpm')
    if not node or int(subprocess.check_output([node,'--version'],text=True,timeout=10).strip().split('.')[0][1:])<24:
        raise RuntimeError('Install Node 24 or newer from nodejs.org first.')
    if not pnpm or subprocess.check_output([pnpm,'--version'],text=True,timeout=30).strip()!='10.33.0':
        raise RuntimeError('Install the pinned pnpm 10.33.0 from pnpm.io first.')
    if not source.exists():
        if input('Fetch pinned public OpenMausBot source into a new folder? Type FETCH: ').strip()!='FETCH': return
        prepare(source)
    # A prior partial checkout must never be silently reused.
    marker=source/'Core_Bot_Addon'/'UPSTREAM.json'
    if not marker.is_file(): raise RuntimeError('Incomplete checkout. Inspect it; choose a fresh folder rather than overwrite.')
    import json
    info=json.loads(marker.read_text(encoding='utf-8'))
    if info.get('revision')!=REVISION or run_git(source,'rev-parse','HEAD',capture=True).strip()!=REVISION:
        raise RuntimeError('Checkout base changed; review local changes manually.')
    for rel,expected in EXPECTED.items():
        # Git content is exact; require the actual staged source transformation.
        original=subprocess.check_output([shutil.which('git'),'show','HEAD:'+rel],cwd=source,timeout=15)
        if blob_id(original)!=expected or (source/rel).read_bytes()!=transform(rel,original.decode('utf-8')).encode('utf-8'):
            raise RuntimeError('Pinned source modification changed; inspect before running.')
    print('Source is available. Review the source diff, lockfile and dependencies before continuing.')
    print('Dependency installation can run third party package lifecycle scripts. No admin rights are required.')
    if input('Install pinned dependencies and build? Type BUILD: ').strip()!='BUILD': return
    env=trial_env(source.parent/'Core_Bot_Build_Data','')
    for args in ([pnpm,'install','--frozen-lockfile'],[pnpm,'build']):
        subprocess.run(args,cwd=source,env=env,check=True,timeout=3600)
    print('Local build completed. Start_Native_Core_Bot.cmd starts the source trial; run native acceptance before packaging.')

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print('Setup stopped:',type(e).__name__,file=sys.stderr)
        if type(e) is RuntimeError:print(str(e),file=sys.stderr)
        sys.exit(1)
