"""Verify transaction orchestration using a fake result protocol, not a Neo4j server."""
import json
import pytest
from knowledge_platform.contract import ContractError,digest,RELATIONS
from knowledge_platform.store import (SCHEMA,LOCK,CHECK_CROSS,UPSERT_NODES,STALE_EDGES,STALE_NODES,PUBLISH,HEADER,READ_NODES,READ_EDGES,edge_query,node_rows,edge_rows,write_transaction,read_transaction)

class Result:
    def __init__(self,rows): self.rows=rows
    def single(self): return self.rows[0] if self.rows else None
    def consume(self): pass
    def __iter__(self): return iter(self.rows)

class Tx:
    def __init__(self,g,fail=None): self.g=g;self.calls=[];self.fail=fail
    def run(self,q,**params):
        self.calls.append((q,params));g=self.g
        if q==CHECK_CROSS: return Result([{'count':int(self.fail=='cross')}])
        if q==UPSERT_NODES or 'RETURN count(r) AS count' in q: return Result([{'count':len(params['rows'])-int(self.fail=='upsert')}])
        if q==HEADER: return Result([{'revision':'test','header':json.dumps({k:v for k,v in g.items() if k not in ('nodes','relationships')}),'digest':digest(g) if self.fail!='digest' else 'bad','nodes':len(g['nodes']),'edges':len(g['relationships'])}])
        if q==READ_NODES: return Result(node_rows(g))
        if q==READ_EDGES: return Result([{**r,'relation':rel} for rel in RELATIONS for r in edge_rows(g,rel)])
        return Result([])

def test_query_allowlist():
    assert 'READS_FROM' in edge_query('READS_FROM')
    with pytest.raises(ContractError): edge_query('READS_FROM] DELETE')

def test_schema(): assert len(SCHEMA)==13

def test_read_roundtrip(bank): assert digest(read_transaction(Tx(bank),'banking'))==digest(bank)

def test_bad_digest(bank):
    with pytest.raises(ContractError): read_transaction(Tx(bank,'digest'),'banking')

def test_write_order(bank):
    tx=Tx(bank); result=write_transaction(tx,bank,'test'); qs=[q for q,p in tx.calls]
    assert qs[0]==LOCK and qs.index(STALE_EDGES)<qs.index(STALE_NODES)<qs.index(PUBLISH)<qs.index(HEADER)
    assert result['nodes']==15
    assert all(p.get('project')=='banking' for q,p in tx.calls)

def test_cross_fail_before_write(bank):
    tx=Tx(bank,'cross')
    with pytest.raises(ContractError): write_transaction(tx,bank,'test')
    assert UPSERT_NODES not in [q for q,p in tx.calls]

def test_failed_upsert_no_publish(bank):
    tx=Tx(bank,'upsert')
    with pytest.raises(ContractError): write_transaction(tx,bank,'test')
    assert PUBLISH not in [q for q,p in tx.calls]
