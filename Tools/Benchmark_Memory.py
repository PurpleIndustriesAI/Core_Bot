"""Synthetic local benchmark. No provider calls, owner data or network.
Reports wall clock, not an end-to-end model benchmark.
"""
import argparse,json,platform,statistics,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Runtime'))
from memory_catalog import MemoryCatalog,MAX_ROWS

def ms(start):return (time.perf_counter()-start)*1000

def main():
    p=argparse.ArgumentParser();p.add_argument('--records',type=int,default=10000);p.add_argument('--queries',type=int,default=200);a=p.parse_args()
    if not 1<=a.records<=MAX_ROWS or not 20<=a.queries<=1000:p.error('invalid benchmark bounds')
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'benchmark.db';t=time.perf_counter();c=MemoryCatalog(path,scope='fixture');init=ms(t)
        rows=[dict(id=f'doc_{i}',kind='document',category='knowledge',tags=['fixture','topic'],excerpt=f'Synthetic corpus group{i%100} unique{i} example of a retrieval benchmark.',revision='r1',observed_at=100) for i in range(a.records)]
        t=time.perf_counter();c.replace_snapshot(source='native',revision='s1',expected_revision=None,rows=rows,complete=True,now=100);ingest=ms(t)
        durations=[];correct=0
        for i in range(a.queries):
            index=i*7919%a.records;t=time.perf_counter();result=c.search(f'unique{index}',now=101,authorized_revisions={'native':'s1'});durations.append(ms(t));correct+=len(result)==1 and result[0]['id']==f'doc_{index}'
        t=time.perf_counter();audit=c.audit(now=101);audit_ms=ms(t)
        print(json.dumps({'environment':{'python':platform.python_version(),'platform':platform.system()},'records':a.records,'queries':a.queries,'exact_hits':correct,'init_ms':round(init,3),'ingest_ms':round(ingest,3),'search_p50_ms':round(statistics.median(durations),3),'search_p95_ms':round(sorted(durations)[int(.95*len(durations))-1],3),'search_max_ms':round(max(durations),3),'audit_ms':round(audit_ms,3),'healthy':audit['healthy'],'database_bytes':sum(f.stat().st_size for f in Path(d).iterdir() if f.is_file())},indent=2))
        if correct!=a.queries or not audit['healthy']:raise SystemExit(1)
if __name__=='__main__':main()
