from copy import deepcopy
import pytest
from knowledge_platform.contract import validate,digest,ContractError,read_snapshot
from conftest import sample,rebase

@pytest.mark.parametrize('p',['banking','retail'])
def test_valid(p): assert validate(sample(p),p)['project_id']==p

def test_wrong_version(bank):
    bank['schema_version']='1.0'
    with pytest.raises(ContractError): validate(bank)

def test_wrong_project(bank):
    with pytest.raises(ContractError): validate(bank,'retail')

def test_duplicate_node(bank):
    bank['nodes'].append(deepcopy(bank['nodes'][0]))
    with pytest.raises(ContractError): validate(bank)

def test_foreign_node(bank):
    bank['nodes'][0]['id']='project:retail:table:abc'
    with pytest.raises(ContractError): validate(bank)

def test_missing_endpoint(bank):
    bank['relationships'][0]['target']='project:banking:missing'
    with pytest.raises(ContractError): validate(bank)

def test_duplicate_edge(bank):
    bank['relationships'].append(deepcopy(bank['relationships'][0]))
    with pytest.raises(ContractError): validate(bank)

def test_invalid_relationship(bank):
    bank['relationships'][0]['relation']='BAD` MATCH'
    with pytest.raises(ContractError): validate(bank)

def test_bad_edge_hash(bank):
    bank['relationships'][0]['id']='edge:bad'
    with pytest.raises(ContractError): validate(bank)

def test_bad_confidence(bank):
    bank['relationships'][0]['confidence']='CONFIRMED'
    with pytest.raises(ContractError): validate(bank)

def test_missing_edge_evidence(bank):
    bank['relationships'][0]['evidence']=[]
    with pytest.raises(ContractError): validate(bank)

def test_bad_hash(bank):
    bank['relationships'][0]['evidence'][0]['file_sha256']='0'*64
    with pytest.raises(ContractError): validate(bank)

def test_path_escape(bank):
    bank['relationships'][0]['evidence'][0]['path']='../private'
    with pytest.raises(ContractError): validate(bank)

def test_bad_range(bank):
    bank['relationships'][0]['evidence'][0]['line_start']=0
    with pytest.raises(ContractError): validate(bank)

def test_digest_order_independent(bank):
    d=digest(bank); bank['nodes'].reverse(); bank['relationships'].reverse(); assert digest(bank)==d

def test_digest_change(bank):
    d=digest(bank); bank['nodes'][0]['name']='new'; assert digest(bank)!=d

def test_rebase(bank): assert validate(rebase(bank,'other'))['project_id']=='other'

def test_no_empty_snapshot(bank):
    bank['nodes']=[]
    with pytest.raises(ContractError): validate(bank)

def test_read_invalid(tmp_path):
    f=tmp_path/'bad.json'; f.write_text('{oops')
    with pytest.raises(ValueError): read_snapshot(f)
