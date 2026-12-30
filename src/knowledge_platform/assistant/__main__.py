import argparse,json,sys
from pathlib import Path
from contextlib import ExitStack
from ..contract import read_snapshot,require
from ..store import Neo4jStore
from .provider import OpenAIProvider
from .agent import Agent,Investigation
from .vector import Neo4jVectors
from .evaluate import retrieval_eval,answer_eval
from .context import config_map

def main(argv=None):
    p=argparse.ArgumentParser(description='Local enterprise AI assistant: Phases 7–11')
    p.add_argument('--env-file',default='.env');p.add_argument('--project');p.add_argument('--snapshot',type=Path);p.add_argument('--allow-openai',action='store_true',help='Permit questions and technical metadata to be sent to OpenAI (billable)');p.add_argument('--mode',choices=['lexical','vector','hybrid'],default='lexical')
    p.add_argument('--source-config',type=Path,action='append',default=[],help='Opt in to hash-verified local Python docstrings and symbols; selected context may be sent to OpenAI')
    sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('ask');a.add_argument('question');a.add_argument('--plan-json',help='Explicit deterministic plan for debugging (offline only)')
    sub.add_parser('index')
    e=sub.add_parser('evaluate');e.add_argument('--cases',type=Path,required=True);e.add_argument('--retrieval',action='store_true');e.add_argument('--out',type=Path)
    s=sub.add_parser('serve');s.add_argument('--projects',nargs='+',required=True);s.add_argument('--port',type=int,default=8090)
    a=p.parse_args(argv)
    try:
        if a.cmd=='serve':
            require(a.snapshot is None,'Server uses persisted Neo4j graph')
            from .webapp import app_factory
            import uvicorn
            uvicorn.run(app_factory(a.projects,a.env_file,a.allow_openai,a.mode,a.port,source_configs=config_map(a.source_config)),host='127.0.0.1',port=a.port,access_log=False); return 0
        require(a.project is not None,'--project is required')
        with ExitStack() as stack:
            provider=OpenAIProvider(a.env_file) if a.allow_openai else None
            store=None
            if a.snapshot: g=read_snapshot(a.snapshot,a.project)
            else:
                store=stack.enter_context(Neo4jStore.from_env(a.env_file));g=store.snapshot(a.project)
            vectors=Neo4jVectors(store,g,provider) if provider and store else None
            if a.cmd=='index':
                require(vectors is not None,'Index requires live Neo4j and --allow-openai')
                result=vectors.build(); result['usage']=provider.usage
            else:
                inv=Investigation(g,provider,vectors.search if vectors else None,a.mode,config_map(a.source_config).get(a.project));agent=Agent(inv)
                if a.cmd=='ask':
                    require(not a.plan_json or not provider,'Manual plan is for offline debugging only')
                    result=agent.ask(a.question,json.loads(a.plan_json) if a.plan_json else None,offline=not a.allow_openai)
                else:
                    cases=json.loads(a.cases.read_text())
                    result=retrieval_eval(inv.retriever,cases,a.mode) if a.retrieval else answer_eval(agent,cases,offline=not a.allow_openai)
                    if provider: result['total_usage']=provider.usage
                    if a.out:
                        a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2))
            print(json.dumps(result,indent=2,ensure_ascii=False))
            return int(a.cmd=='evaluate' and not a.retrieval and result['passed']!=result['cases'])
    except Exception as exc:
        print('ERROR: '+type(exc).__name__+'. Verify project, local database, dependencies, model access and index. Sensitive values omitted.',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
