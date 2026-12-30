"""Local demonstration UI. No external bindings, arbitrary queries or user-supplied file paths."""
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from ..contract import project_id
from ..store import Neo4jStore
from ..graph import GraphTools
from .agent import Agent,Investigation
from .provider import OpenAIProvider
from .vector import Neo4jVectors
from .dashboard import dashboard
from .agent import display
from ..contract import RELATIONS

class Question(BaseModel):
    project:str; question:str=Field(min_length=1,max_length=2000)

class Browse(BaseModel):
    project:str; query:str=Field(default='',max_length=500); kind:str|None=None

class Lineage(BaseModel):
    project:str; entity_id:str=Field(max_length=4096); direction:str='downstream'; kind:str|None=None; depth:int=Field(default=12,ge=1,le=20)

class GraphRequest(BaseModel):
    project:str; entity_id:str|None=Field(default=None,max_length=4096); relation:str|None=None; limit:int=Field(default=60,ge=1,le=120)


def graph_payload(t, edges, ids):
    return {'nodes':[{**t.nodes[i],'display':display(t.nodes[i])} for i in sorted(ids)],'relationships':edges}


def app_factory(projects,env_file='.env',allow_openai=False,mode='lexical',port=8090,store_factory=None,provider_factory=None,source_configs=None,runtime_dir='runtime'):
    source_configs=source_configs or {}
    allowed={project_id(p) for p in projects};app=FastAPI(title='Enterprise Knowledge Assistant',docs_url=None,redoc_url=None,openapi_url=None)
    store_factory=store_factory or (lambda:Neo4jStore.from_env(env_file));provider_factory=provider_factory or (lambda:OpenAIProvider(env_file))
    @app.middleware('http')
    async def local_only(request:Request,call_next):
        from starlette.responses import JSONResponse
        hosts={f'127.0.0.1:{port}',f'localhost:{port}'};origins={'http://'+h for h in hosts}
        if request.headers.get('host') not in hosts or (request.headers.get('origin') and request.headers['origin'] not in origins): return JSONResponse({'detail':'Local origin required'},status_code=403)
        if request.method=='POST' and 'application/json' not in request.headers.get('content-type',''):return JSONResponse({'detail':'JSON required'},status_code=415)
        if request.method=='POST':
            length=request.headers.get('content-length','')
            if not length.isdigit() or int(length)>20000:return JSONResponse({'detail':'Request too large or missing length'},status_code=413)
        response=await call_next(request);response.headers['Cache-Control']='no-store';response.headers['X-Content-Type-Options']='nosniff';response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; connect-src 'self'";return response
    def check(p):
        if p not in allowed:raise HTTPException(404,'Project not available')
    @app.get('/',response_class=HTMLResponse)
    def home():return Path(__file__).with_name('index.html').read_text()
    @app.get('/api/projects')
    def listed():
        with store_factory() as store: return {'projects':[r for r in store.projects() if r['project_id'] in allowed],'openai_enabled':allow_openai,'mode':mode,'source_context_projects':sorted(set(source_configs)&allowed),'release':'0.3.0'}
    @app.post('/api/ask')
    def ask(req:Question):
        check(req.project)
        try:
            with store_factory() as store:
                g=store.snapshot(req.project);provider=provider_factory() if allow_openai else None;vector=Neo4jVectors(store,g,provider) if provider else None
                inv=Investigation(g,provider,vector.search if vector else None,mode,source_configs.get(req.project))
                result=Agent(inv).ask(req.question,offline=not allow_openai)
                ids={i for f in result['facts'] for i in f['entity_ids']}; eids={i for f in result['facts'] for i in f['relationship_ids']}
                result['graph']=graph_payload(inv.tools,[inv.tools.edges[i] for i in sorted(eids)],ids)
                return result
        except Exception:raise HTTPException(503,'Assistant unavailable; check local service and configuration')
    @app.post('/api/browse')
    def browse(req:Browse):
        check(req.project)
        try:
            with store_factory() as store:return GraphTools(store.snapshot(req.project)).search(req.query,req.kind,30)
        except Exception:raise HTTPException(503,'Graph unavailable')
    @app.post('/api/lineage')
    def lineage(req:Lineage):
        check(req.project)
        try:
            with store_factory() as store:
                t=GraphTools(store.snapshot(req.project));r=t.lineage(req.entity_id,req.direction,req.depth,1000)
                rows=[x for x in r['results'] if not req.kind or x['kind']==req.kind]
                r['matching_total']=len(rows); r['results']=rows[:25];r['truncated']=r['truncated'] or len(rows)>25
                ids={req.entity_id}; edge_ids=set()
                for x in r['results']:
                    for step in x['path']: ids.update((step['from'],step['to']));edge_ids.add(step['relationship_id'])
                r['graph']=graph_payload(t,[t.edges[i] for i in sorted(edge_ids)],ids)
                return r
        except Exception:raise HTTPException(400,'Invalid graph request or unavailable graph')
    @app.post('/api/graph')
    def graph(req:GraphRequest):
        check(req.project)
        if req.relation is not None and req.relation not in RELATIONS: raise HTTPException(400,'Invalid relationship type')
        try:
            with store_factory() as store:
                t=GraphTools(store.snapshot(req.project))
                if req.entity_id: t.entity(req.entity_id); edges=t.adj[req.entity_id]
                else: edges=t.edges.values()
                rows=sorted((e for e in edges if not req.relation or e['relation']==req.relation),key=lambda e:e['id'])
                selected=rows[:req.limit];ids={i for e in selected for i in (e['source'],e['target'])}
                if req.entity_id: ids.add(req.entity_id)
                elif not req.relation:
                    # For small projects include disconnected nodes as well.
                    if len(t.nodes)<=120: ids.update(t.nodes)
                    elif not ids: ids.update(sorted(t.nodes)[:60])
                return {**graph_payload(t,selected,ids),'stats':t.stats(),'relationship_matches':len(rows),'truncated':len(rows)>len(selected) or (not req.entity_id and len(ids)<len(t.nodes)),'focus':req.entity_id}
        except Exception: raise HTTPException(400,'Invalid graph request or unavailable graph')
    @app.get('/api/evaluation')
    def evaluation():
        with store_factory() as store: current={r['project_id']:r.get('snapshot_sha256') for r in store.projects() if r['project_id'] in allowed}
        return dashboard(runtime_dir,allowed,current)
    return app
