import json
from pathlib import Path
import pytest
from copy import deepcopy
from knowledge_platform.contract import edge_id

FIXTURES=Path(__file__).parent/'fixtures'

def sample(name): return json.loads((FIXTURES/f'{name}.json').read_text())

def rebase(g,p):
    g=deepcopy(g); old=g['project_id']; g['project_id']=p
    mapping={n['id']:n['id'].replace(f'project:{old}:',f'project:{p}:',1) for n in g['nodes']}
    for n in g['nodes']: n['id']=mapping[n['id']]
    for e in g['relationships']:
        e['source']=mapping[e['source']]; e['target']=mapping[e['target']]
        e['id']=edge_id(e['source'],e['relation'],e['target'],e['confidence'])
    return g

@pytest.fixture
def bank(): return sample('banking')
