"""Opt-in actual Neo4j acceptance. Uses unique temporary project IDs only."""
import os
import uuid
from copy import deepcopy
import pytest
from conftest import rebase, sample
from knowledge_platform.store import Neo4jStore
from knowledge_platform.contract import digest,ContractError
from knowledge_platform.graph import GraphTools

pytestmark=[pytest.mark.live,pytest.mark.skipif(os.environ.get('KG_RUN_LIVE')!='1',reason='Set KG_RUN_LIVE=1 with local Neo4j running')]


def test_live_roundtrip_isolation_refresh_and_rollback():
    a='accept-a-'+uuid.uuid4().hex[:10]; b='accept-b-'+uuid.uuid4().hex[:10]
    ga,gb=rebase(sample('banking'),a),rebase(sample('retail'),b)
    with Neo4jStore.from_env() as s:
        assert s.ping()
        try:
            s.load(ga,a); s.load(gb,b); assert digest(s.snapshot(a))==digest(ga); assert digest(s.snapshot(b))==digest(gb)
            s.load(ga,a); assert GraphTools(s.snapshot(a)).stats()['relationships']==len(ga['relationships'])
            # Remove a node and incident links, validate deletion on re-import.
            changed=deepcopy(ga); removed=changed['nodes'].pop()['id']; changed['relationships']=[e for e in changed['relationships'] if removed not in (e['source'],e['target'])]
            s.load(changed,a); assert digest(s.snapshot(a))==digest(changed); assert removed not in GraphTools(s.snapshot(a)).nodes; assert digest(s.snapshot(b))==digest(gb)
            with s.driver.session(database=s.database) as session:
                assert session.run('MATCH (n:KGEntity {project_id:$p}) RETURN count(n) AS n',p=a).single()['n']==len(changed['nodes'])
                assert session.run('MATCH (n:KGEntity {id:$id}) RETURN count(n) AS n',id=removed).single()['n']==0
            # Invalid contract rejected before write.
            bad=deepcopy(changed); bad['schema_version']='1.0'
            with pytest.raises(ContractError): s.load(bad,a)
            assert digest(s.snapshot(a))==digest(changed)
            # An unmanaged relationship makes stale-node DELETE fail; ensure transaction rollback.
            victim=changed['nodes'][-1]['id']; keep=changed['nodes'][0]['id']; assert victim!=keep
            with s.driver.session(database=s.database) as session:
                session.run('MATCH (a:KGEntity {id:$victim,project_id:$p}),(b:KGEntity {id:$keep,project_id:$p}) CREATE (a)-[:KG_ACCEPT_TEST]->(b)',victim=victim,keep=keep,p=a).consume()
            doomed=deepcopy(changed); doomed['nodes']=[n for n in doomed['nodes'] if n['id']!=victim]; doomed['relationships']=[e for e in doomed['relationships'] if victim not in (e['source'],e['target'])]
            from neo4j.exceptions import Neo4jError
            with pytest.raises(Neo4jError): s.load(doomed,a)
            assert digest(s.snapshot(a))==digest(changed) and digest(s.snapshot(b))==digest(gb)
        finally:
            # Clean only uniquely generated test projects. Never DETACH DELETE all graph nodes.
            with s.driver.session(database=s.database) as session:
                for p in (a,b):
                    session.run('MATCH (a:KGEntity {project_id:$p})-[r]->(b:KGEntity {project_id:$p}) WHERE r.kg_managed=true OR type(r)="KG_ACCEPT_TEST" DELETE r',p=p).consume()
                    session.run('MATCH (n:KGEntity {project_id:$p}) DELETE n',p=p).consume()
                    session.run('MATCH (p:KGProject {id:$p}) DELETE p',p=p).consume()


def test_live_vector_index_and_stale_rejection():
    from knowledge_platform.assistant.vector import Neo4jVectors,names,DIM
    p='accept-vector-'+uuid.uuid4().hex[:10];g=rebase(sample('banking'),p)
    class FakeEmbedding:
        embedding_model='text-embedding-3-small'
        def embed(self,texts):
            return [[1.0]+[0.0]*(DIM-1) for _ in texts]
    with Neo4jStore.from_env() as s:
        label,index=names(p)
        try:
            s.load(g,p);v=Neo4jVectors(s,s.snapshot(p),FakeEmbedding());r=v.build();assert r['documents']>0
            rows=v.search('balance',3);assert rows and all(i.startswith('project:'+p+':') for i,_ in rows)
            changed=deepcopy(g);changed['coverage']['acceptance_change']=True;s.load(changed,p)
            with pytest.raises(ContractError):Neo4jVectors(s,s.snapshot(p),FakeEmbedding()).search('balance',3)
        finally:
            with s.driver.session(database=s.database) as session:
                session.run(f'DROP INDEX {index} IF EXISTS').consume()
                session.run(f'MATCH (n:{label} {{project_id:$p}}) DELETE n',p=p).consume()
                session.run('MATCH (a:KGEntity {project_id:$p})-[r]->(b:KGEntity {project_id:$p}) WHERE r.kg_managed=true DELETE r',p=p).consume()
                session.run('MATCH (n:KGEntity {project_id:$p}) DELETE n',p=p).consume()
                session.run('MATCH (n:KGProject {id:$p}) DELETE n',p=p).consume()
