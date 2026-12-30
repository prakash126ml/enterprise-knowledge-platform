from copy import deepcopy
import json
import importlib.util
from pathlib import Path
import pytest
from knowledge_platform.assistant.agent import Agent, Investigation, plan
from knowledge_platform.assistant.retrieval import Retriever, fuse
from knowledge_platform.assistant.vector import names, check_vector, DIM
from knowledge_platform.assistant.evaluate import answer_eval, retrieval_eval
from knowledge_platform.contract import ContractError
from conftest import sample

A='project:banking:table:ledger-db:public:accounts'
B='project:banking:view:ledger-db:public:balance_report'
D='project:banking:table:ledger-db:public:daily_balances'

def agent(bank):return Agent(Investigation(bank))

def test_complete_cited_path(bank):
    r=agent(bank).ask('Trace account balance report',{'op':'path','entity':A,'target':B},offline=True)
    assert r['status']=='answered' and len(r['facts'])==1 and len(r['facts'][0]['steps'])==3 and r['citations']
    assert r['facts'][0]['entity_ids'][0]==A and r['facts'][0]['entity_ids'][-1]==B
    assert r['trace']==['plan','path','select_evidence']

def test_no_reverse_path(bank):
    r=agent(bank).ask('Reverse path?',{'op':'path','entity':B,'target':A},offline=True)
    assert r['status']=='insufficient_evidence' and not r['facts']

def test_cross_project_id_rejected(bank):
    r=agent(bank).ask('Other project',{'op':'lineage','entity':'project:retail:table:catalog:retail_catalog:products'},offline=True)
    assert not r['facts'] and r['status']!='answered'

def test_unknown_tool(bank):
    r=agent(bank).ask('Delete graph',{'op':'delete'},offline=True);assert r['status']=='invalid_plan' and not r['facts']

def test_injection_direction():
    with pytest.raises(ContractError):plan({'op':'lineage','direction':'DETACH DELETE'})

def test_qualified_entity(bank):
    assert agent(bank).inv.resolve('public.accounts')[0]['id']==A

def test_no_matching_entity(bank):
    r=agent(bank).ask('missing',{'op':'lineage','entity':'zzzz_unknown'},offline=True);assert r['status']=='insufficient_evidence'

def test_incoming_readers(bank):
    r=agent(bank).ask('Which view reads daily balances',{'op':'neighbors','entity':D,'relation':'READS_FROM','edge_direction':'incoming','kind':'View'},offline=True)
    assert r['status']=='answered' and r['facts'][0]['entity_ids']==[B,D]

def test_rrf_combines_ranks():
    one=[{'entity_id':'A'},{'entity_id':'B'}];two=[{'entity_id':'C'},{'entity_id':'B'}];assert fuse(one,two)[0]['entity_id']=='B'

def test_retrieval_missing_index(bank):
    with pytest.raises(ValueError):Retriever(bank).search('accounts',mode='hybrid')

def test_vector_results_are_project_scoped(bank):
    r=Retriever(bank,lambda q,k:[('project:retail:table:x',1),(A,.9)]).search('accounts',mode='vector');assert [x['entity_id'] for x in r]==[A]

def test_vector_name_safe():
    assert names('x-y')!=names('x_y') and names('x-y')[0].isalnum()==False
    with pytest.raises(ContractError): names('x`) DELETE n')

@pytest.mark.parametrize('bad',[[1.0], [0.0]*DIM, [float('nan')]*DIM])
def test_invalid_vectors(bad):
    with pytest.raises(ContractError):check_vector(bad)

def test_valid_vector():assert len(check_vector([1.0]*DIM))==DIM

def test_untrusted_selection_rejected(bank):
    class Fake:
        usage=[]
        def json(self,*args):return {'fact_ids':['invented']}
    ag=Agent(Investigation(bank,Fake()));s={'facts':[{'fact_id':'F1','text':'fact'}],'question':'q','trace':[],'notes':[]}
    r=ag.select(s);assert r['status']=='invalid_selection' and not r['chosen']

def test_provider_failure_is_safe(bank):
    class Fake:
        usage=[]
        def json(self,*args):raise RuntimeError('sensitive')
    r=Agent(Investigation(bank,Fake())).planning({'question':'q'});assert r['status']=='planner_error' and 'sensitive' not in str(r)

def test_eval_citations(bank):
    cases=[{'id':'T1','question':'path','plan':{'op':'path','entity':A,'target':B},'expected_entities':[A,B]}]
    r=answer_eval(agent(bank),cases,offline=True);assert r['passed']==1 and r['citation_reference_validity']==1

def test_retrieval_eval(bank):
    cases=[{'id':'Q','question':'balance report view','expected':[B]}];assert retrieval_eval(Retriever(bank),cases,'lexical')['hit_at_k']==1

@pytest.mark.skipif(importlib.util.find_spec('langgraph') is None,reason='Install ai extra for actual StateGraph')
def test_real_stategraph_with_fake_model(bank):
    class Fake:
        usage=[]
        def json(self,system,data):
            return {'op':'path','entity':A,'target':B} if 'planner' in system else {'fact_ids':['F1']}
    r=Agent(Investigation(bank,Fake())).ask('account to report');assert r['status']=='answered' and r['execution']=='LangGraph'

@pytest.mark.skipif(importlib.util.find_spec('fastapi') is None or importlib.util.find_spec('httpx') is None,reason='Install ai extra for API tests')
def test_http_api(bank):
    import asyncio,httpx
    from knowledge_platform.assistant.webapp import app_factory
    class Store:
        def __enter__(self):return self
        def __exit__(self,*exc):pass
        def projects(self):return [{'project_id':'banking','nodes':len(bank['nodes'])},{'project_id':'other','nodes':2}]
        def snapshot(self,p):assert p=='banking';return bank
    async def run():
        app=app_factory(['banking'],store_factory=Store)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://127.0.0.1:8090') as c:
            r=await c.get('/');assert r.status_code==200 and 'Enterprise Knowledge Assistant' in r.text
            r=await c.get('/api/projects');assert len(r.json()['projects'])==1
            r=await c.post('/api/lineage',json={'project':'banking','entity_id':A});assert r.status_code==200
            r=await c.post('/api/ask',json={'project':'banking','question':'balance report'});assert r.status_code==200 and r.json()['facts']
            r=await c.post('/api/ask',json={'project':'other','question':'x'});assert r.status_code==404
            r=await c.get('/',headers={'Origin':'https://example.invalid'});assert r.status_code==403
    asyncio.run(run())
