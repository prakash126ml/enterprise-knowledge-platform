from pathlib import Path
import json
import hashlib
from copy import deepcopy
import pytest
from knowledge_platform.assistant.agent import Agent, Investigation, plan
from knowledge_platform.assistant.context import source_context, documented_match
from knowledge_platform.assistant.routing import exact_candidates, explicit_route
from knowledge_platform.assistant.retrieval import Retriever
from knowledge_platform.assistant.dashboard import dashboard
from knowledge_platform.contract import digest
from conftest import sample

class EmptyModel:
    usage=[]
    def json(self,*args): return {'fact_ids':[]}
    def plan_json(self,*args): raise AssertionError('Explicit operations should not need planning')


def steps(inv,q):
    a=Agent(inv); s={'question':q}; s.update(a.planning(s)); s.update(a.execute(s))
    if s['status']=='evidence': s.update(a.select(s))
    return s

@pytest.mark.parametrize('question,kind',[('List the retail API routes.','API'),('List the retail databases.','Database'),('List all tables.','Table')])
def test_explicit_inventory_rejecting_model(question,kind):
    s=steps(Investigation(sample('retail'),EmptyModel()),question)
    assert s['status']=='answered' and s['plan']['kind']==kind and s['chosen']
    assert 'deterministic_selection' in s['trace']


def test_review_direct(bank):
    bank['unresolved']=[{'code':'test_issue','detail':'unresolved binding','evidence':bank['nodes'][0]['evidence'][0]}]
    s=steps(Investigation(bank,EmptyModel()),'Show unresolved metadata extraction issues.')
    assert s['status']=='answered' and 'unresolved binding' in s['facts'][0]['text']


def test_empty_review(bank):
    s=steps(Investigation(bank,EmptyModel()),'Show unresolved metadata extraction issues.')
    assert s['status']=='insufficient_evidence' and not s['facts']


def test_restricted_inventory_not_routed(bank):
    inv=Investigation(bank)
    assert explicit_route('List tables that read public.accounts',inv.tools) is None


def source_fixture(tmp_path,bank):
    module=next(n for n in bank['nodes'] if n['kind']=='PythonModule'); ev=module['evidence'][0]
    roots=[]
    for repo in bank['repository_heads']:
        root=tmp_path/repo;root.mkdir();roots.append({'id':repo,'path':str(root)})
    p=tmp_path/ev['repository']/ev['path'];p.parent.mkdir(parents=True,exist_ok=True)
    raw=b'"""Local sequential DAG orchestration."""\ndef pipeline():\n    pass\n'
    p.write_bytes(raw); sha=hashlib.sha256(raw).hexdigest(); key=ev['repository']+'/'+ev['path'];bank['source_manifest'][key]=sha
    for n in bank['nodes']+bank['relationships']:
        for e in n['evidence']:
            if e['repository']+'/'+e['path']==key:e['file_sha256']=sha
    c=tmp_path/'project.json';c.write_text(json.dumps({'project_id':'banking','repositories':roots}))
    return c,p,module['id']


def test_verified_context_and_discovery(tmp_path,bank):
    c,p,id=source_fixture(tmp_path,bank)
    q='Which Python module orchestrates the local pipelines?'
    inv=Investigation(bank,EmptyModel(),source_config=c); s=steps(inv,q)
    assert s['status']=='answered' and s['facts'][0]['entity_ids']==[id]
    assert 'Local sequential DAG orchestration' in s['facts'][0]['text']
    p.write_text('changed')
    ctx,status=source_context(bank,c);assert id not in ctx and status['skipped']>=1


def test_exact_filename_lookup_ignores_vector_and_model(bank):
    n=next(n for n in bank['nodes'] if n['kind']=='PythonModule');ev=n['evidence'][0]
    def vector(*args):raise AssertionError('No vector call needed')
    q='Find the Python module '+Path(ev['path']).name+' in the '+ev['repository']+' repository.'
    inv=Investigation(bank,EmptyModel(),vector,'hybrid');s=steps(inv,q)
    assert s['status']=='answered' and s['facts'][0]['entity_ids']==[n['id']]


def test_context_not_used_without_opt_in(bank):
    assert source_context(bank,None)==({}, {'enabled':False,'verified':0,'skipped':0})


def test_context_negative_not_autoanswered():
    assert documented_match('Which Python module does not orchestrate the local pipelines?',{'x':{'description':'local orchestration','symbols':['pipeline']}}) is None


def test_filtered_retrieval(bank):
    r=Retriever(bank).investigate('account balance',10,'lexical','View')
    assert r and all(x['kind']=='View' for x in r)


def test_recovery_does_not_change_negative_path(bank):
    a=Agent(Investigation(bank));s={'question':'Is there a downstream path?','status':'insufficient_evidence','plan':plan({'op':'path'})}
    assert not a.recoverable(s)


def test_discovery_recovery_once(bank):
    a=Agent(Investigation(bank));s={'question':'Which module processes balances?','status':'clarify','plan':plan({'op':'neighbors','entity':'unknown'}),'trace':['plan','neighbors']}
    assert a.recoverable(s);s.update(a.recover(s));assert s['plan']['op']=='search' and not a.recoverable(s)


def test_selection_retry_remains_bounded(bank):
    class Model:
        calls=0
        def json(self,*a): self.calls+=1; return {'fact_ids':[]}
    m=Model();a=Agent(Investigation(bank,m));s={'question':'unknown','plan':{'op':'search'},'facts':[{'fact_id':'F1','type':'entity','text':'x'}],'trace':[],'notes':[]}
    r=a.select(s);assert m.calls==2 and r['status']=='insufficient_evidence' and not r['chosen']


def test_dashboard_recalculates_and_scopes(tmp_path,bank):
    row={'id':'A','passed':False,'tool_correct':True,'expected_evidence_covered':False,'citation_references_valid':True,'graph_references_valid':True,'elapsed_ms':123,'status':'insufficient_evidence'}
    p={'project':'banking','snapshot_sha256':digest(bank),'retrieval':[{'mode':'lexical','k':5,'results':[{'hit':True,'recall':1,'rr':.5}]}],'answers':{'results':[row],'passed':999}}
    (tmp_path/'live-ai-acceptance.json').write_text(json.dumps({'live_openai':True,'projects':[p,{**p,'project':'private'}]}))
    r=dashboard(tmp_path,{'banking'},{'banking':digest(bank)})['reports'][0]['projects']
    assert len(r)==1 and r[0]['passed']==0 and r[0]['current_snapshot'] and r[0]['retrieval'][0]['mrr_at_k']==.5


def test_graph_api_and_filtered_lineage(bank,tmp_path):
    import asyncio,httpx
    from knowledge_platform.assistant.webapp import app_factory
    class Store:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def projects(self):return [{'project_id':'banking','nodes':len(bank['nodes']),'snapshot_sha256':digest(bank)}]
        def snapshot(self,p):assert p=='banking';return bank
    async def run():
        app=app_factory(['banking'],store_factory=Store,runtime_dir=tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://127.0.0.1:8090') as c:
            r=await c.post('/api/graph',json={'project':'banking'}); assert r.status_code==200 and len(r.json()['nodes'])==15 and len(r.json()['relationships'])==19
            r=await c.post('/api/graph',json={'project':'other'});assert r.status_code==404
            a='project:banking:table:ledger-db:public:accounts';r=await c.post('/api/lineage',json={'project':'banking','entity_id':a,'kind':'View'});assert r.status_code==200 and r.json()['matching_total']==1 and len(r.json()['graph']['relationships'])==3
            r=await c.post('/api/graph',json={'project':'banking','entity_id':'project:other:x'});assert r.status_code==400
            r=await c.get('/api/evaluation');assert r.json()['reports']==[]
            r=await c.post('/api/ask',json={'project':'banking','question':'List the banking databases.'});assert r.json()['status']=='answered' and r.json()['graph']['nodes']
    asyncio.run(run())


def test_missing_filename_does_not_return_unrelated_candidates(bank):
    s=steps(Investigation(bank,EmptyModel()),'Find the Python module absent.py in the ledger repository.')
    assert s['status']=='insufficient_evidence' and not s['facts']


def test_wrong_repository_does_not_return_file(bank):
    n=next(n for n in bank['nodes'] if n['kind']=='PythonModule'); ev=n['evidence'][0]
    s=steps(Investigation(bank,EmptyModel()),'Find the Python module '+Path(ev['path']).name+' in the nonexisting repository.')
    assert s['status']=='insufficient_evidence' and not s['facts']
