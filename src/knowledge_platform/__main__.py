"""Phase 6 local CLI: validate snapshots, load Neo4j, and retrieve evidence."""
import argparse
import json
import sys
from pathlib import Path
from .contract import read_snapshot,digest,require
from .graph import GraphTools
from .store import Neo4jStore
from .visualize import export_path
from .source_audit import audit_sources


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env-file',default='.env'); p.add_argument('--project'); p.add_argument('--snapshot',type=Path,help='Offline mode for read tools only (no Neo4j)')
    sub=p.add_subparsers(dest='cmd',required=True)
    v=sub.add_parser('validate'); v.add_argument('file',type=Path)
    l=sub.add_parser('load'); l.add_argument('file',type=Path)
    vf=sub.add_parser('verify'); vf.add_argument('file',type=Path)
    for cmd in ('ping','init','projects','stats'): sub.add_parser(cmd)
    s=sub.add_parser('search'); s.add_argument('query',nargs='?',default=''); s.add_argument('--kind'); s.add_argument('--limit',type=int,default=20)
    e=sub.add_parser('entity'); e.add_argument('entity_id')
    e=sub.add_parser('evidence'); e.add_argument('relationship_id')
    n=sub.add_parser('neighbors'); n.add_argument('entity_id'); n.add_argument('--relation'); n.add_argument('--limit',type=int,default=50)
    for cmd in ('lineage','path','visualize'):
        t=sub.add_parser(cmd); t.add_argument('start'); t.add_argument('--direction',choices=['upstream','downstream'],default='downstream'); t.add_argument('--depth',type=int,default=12)
        if cmd=='lineage': t.add_argument('--limit',type=int,default=100); t.add_argument('--confidence',choices=['DECLARED','INFERRED','OBSERVED'])
        else: t.add_argument('target')
        if cmd=='visualize': t.add_argument('--out',type=Path,required=True)
    vc=sub.add_parser('visualize-case'); vc.add_argument('--cases',type=Path,required=True); vc.add_argument('--case-id',required=True); vc.add_argument('--out',type=Path,required=True)
    r=sub.add_parser('review'); r.add_argument('--limit',type=int,default=100)
    au=sub.add_parser('audit-sources'); au.add_argument('--config',type=Path,required=True)
    ev=sub.add_parser('evaluate'); ev.add_argument('--cases',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.cmd=='validate': result=GraphTools(read_snapshot(a.file,a.project)).stats(); result['mode']='offline validation'
        elif a.cmd in ('load','verify','ping','init','projects'):
            require(a.snapshot is None,'--snapshot is only for offline read tools')
            if a.cmd in ('load','verify'): require(a.project is not None,'--project required'); g=read_snapshot(a.file,a.project)
            with Neo4jStore.from_env(a.env_file) as store:
                if a.cmd=='ping': result={'connected':store.ping()}
                elif a.cmd=='init': store.init_schema(); result={'schema':'ready'}
                elif a.cmd=='projects': result=store.projects()
                elif a.cmd=='load': result=store.load(g,a.project)
                else:
                    actual=store.snapshot(a.project); require(digest(actual)==digest(g),'Neo4j snapshot differs from source; reload and verify'); result={'verified':True,**GraphTools(actual).stats()}
        else:
            require(a.project is not None,'--project required')
            if a.snapshot: g=read_snapshot(a.snapshot,a.project)
            else:
                with Neo4jStore.from_env(a.env_file) as store: g=store.snapshot(a.project)
            tools=GraphTools(g)
            if a.cmd=='stats': result=tools.stats()
            elif a.cmd=='search': result=tools.search(a.query,a.kind,a.limit)
            elif a.cmd=='entity': result=tools.entity(a.entity_id)
            elif a.cmd=='evidence': result=tools.relationship(a.relationship_id)
            elif a.cmd=='neighbors': result=tools.neighbors(a.entity_id,a.relation,a.limit)
            elif a.cmd=='lineage': result=tools.lineage(a.start,a.direction,a.depth,a.limit,a.confidence)
            elif a.cmd in ('path','visualize'):
                result=tools.path(a.start,a.target,a.direction,a.depth)
                if a.cmd=='visualize': result={'written':str(export_path(tools,result,a.out)),'hops':result['hops']}
            elif a.cmd=='visualize-case':
                matches=[c for c in json.loads(a.cases.read_text()) if c['id']==a.case_id]; require(len(matches)==1,'Expected exactly one matching benchmark case')
                c=matches[0]; result=tools.path(c['start'],c['target'],c.get('direction','downstream'),c.get('depth',12)); result={'written':str(export_path(tools,result,a.out)),'hops':result['hops']}
            elif a.cmd=='review': result=tools.review(a.limit)
            elif a.cmd=='audit-sources': result=audit_sources(g,a.config)
            else: result=tools.evaluate(json.loads(a.cases.read_text()))
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return int((a.cmd=='evaluate' and result['passed']!=result['total']) or (a.cmd=='audit-sources' and not result['passed']))
    except (OSError,ValueError,KeyError,TypeError,ImportError) as e:
        from .contract import ContractError
        print('ERROR: '+(str(e) if isinstance(e,ContractError) else type(e).__name__)+'. Check inputs, dependencies and local configuration; sensitive values omitted.',file=sys.stderr); return 1
    except Exception as e:
        # Driver exceptions may include connection details. Do not emit raw credentials or query parameters.
        print(f'ERROR: {type(e).__name__}. Check Neo4j status, authentication and schema; sensitive values omitted.',file=sys.stderr); return 1

if __name__=='__main__': raise SystemExit(main())
