"""Run all supplied v2 benchmark paths against snapshots or actual stored graphs."""
import argparse,json
from pathlib import Path
from knowledge_platform.contract import read_snapshot,digest
from knowledge_platform.graph import GraphTools
from knowledge_platform.store import Neo4jStore

p=argparse.ArgumentParser(); p.add_argument('--processing',type=Path,default=Path('../enterprise-data-processing')); p.add_argument('--live',action='store_true'); a=p.parse_args()
results=[]
for name in ('insurance','banking','retail'):
    g=read_snapshot(a.processing/'runtime'/name/'metadata.json',name)
    if a.live:
        with Neo4jStore.from_env() as s:
            s.load(g,name); actual=s.snapshot(name); assert digest(actual)==digest(g)
            s.load(g,name); actual=s.snapshot(name); assert digest(actual)==digest(g)
        g=actual
    tools=GraphTools(g); ev=tools.evaluate(json.loads((a.processing/'evaluation'/f'v2_{name}_path.json').read_text()))
    row={**tools.stats(),'paths_passed':ev['passed'],'paths_total':ev['total']};results.append(row)
    print(name, row['nodes'],'nodes',row['relationships'],'relationships',f"{ev['passed']}/{ev['total']} paths")
    if ev['passed']!=ev['total']: raise SystemExit(1)
if a.live:
    with Neo4jStore.from_env() as s:
        for r in results: assert digest(s.snapshot(r['project_id']))==r['snapshot_sha256']
print('LIVE NEO4J ACCEPTANCE PASSED' if a.live else 'OFFLINE SNAPSHOT ACCEPTANCE PASSED')
