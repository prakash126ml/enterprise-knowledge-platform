import json
import pytest
from knowledge_platform.graph import GraphTools
from knowledge_platform.contract import ContractError
from knowledge_platform.visualize import export_path
from conftest import sample,rebase

START='project:banking:table:ledger-db:public:accounts'
TARGET='project:banking:view:ledger-db:public:balance_report'

@pytest.mark.parametrize('project',['banking','retail'])
def test_path_cases(project):
    t=GraphTools(sample(project)); result=t.evaluate(sample(project+'_paths')); assert result['passed']==result['total']==2

def test_banking_path(bank):
    t=GraphTools(bank); r=t.path(START,TARGET); assert r['reachable'] and r['hops']==3; assert [x['relation'] for x in r['path']]==['READS_FROM','WRITES_TO','READS_FROM']
    assert all(s['evidence'] for s in r['path'])

def test_upstream(bank): assert GraphTools(bank).path(TARGET,START,'upstream')['reachable']

def test_reverse_not_downstream(bank): assert not GraphTools(bank).path(TARGET,START)['reachable']

def test_depth(bank): assert not GraphTools(bank).path(START,TARGET,depth=2)['reachable']

def test_unknown(bank):
    with pytest.raises(ContractError): GraphTools(bank).entity('project:retail:table:catalog:retail_catalog:products')

def test_search(bank): assert GraphTools(bank).search('accounts',kind='Table')['matches'][0]['id']==START

def test_neighborhood(bank): assert GraphTools(bank).neighbors(START,'REFERENCES')['relationships']

def test_lineage_excludes_fk(bank): assert all(s['relation']!='REFERENCES' for r in GraphTools(bank).lineage(START)['results'] for s in r['path'])

def test_truncation(bank):
    r=GraphTools(bank).lineage(START,limit=1); assert r['truncated'] and len(r['results'])==1

def test_bounds(bank):
    with pytest.raises(ContractError): GraphTools(bank).lineage(START,depth=21)

def test_isolation(bank):
    t=GraphTools(rebase(bank,'other'))
    with pytest.raises(ContractError): t.entity(START)

def test_review(bank): assert GraphTools(bank).review()['total']==0

def test_evidence(bank):
    t=GraphTools(bank); e=t.relationship(bank['relationships'][0]['id']); assert e['evidence'][0]['file_sha256']

def test_export_html(bank,tmp_path):
    next(n for n in bank['nodes'] if n['id']==START)['name']='<script>alert(1)</script>'
    t=GraphTools(bank); out=export_path(t,t.path(START,TARGET),tmp_path/'path.html'); text=out.read_text(); assert '&lt;script&gt;' in text and '<script>' not in text and 'SHA-256' in text

def test_export_unreachable(bank,tmp_path):
    t=GraphTools(bank)
    with pytest.raises(ContractError): export_path(t,t.path(TARGET,START),tmp_path/'path.html')
