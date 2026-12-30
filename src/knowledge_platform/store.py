"""Neo4j 5.26 persistence, project-scoped managed transactions and round-trip verification."""
import json
import os
import uuid
from urllib.parse import urlsplit
from .contract import (validate, digest, canonical, project_id, require, RELATIONS,
                       MAX_NODES, MAX_EDGES)

SCHEMA = [
    'CREATE CONSTRAINT kg_project_id IF NOT EXISTS FOR (p:KGProject) REQUIRE p.id IS UNIQUE',
    'CREATE CONSTRAINT kg_entity_id IF NOT EXISTS FOR (n:KGEntity) REQUIRE n.id IS UNIQUE',
    'CREATE INDEX kg_entity_project_kind IF NOT EXISTS FOR (n:KGEntity) ON (n.project_id, n.kind)',
] + [f'CREATE CONSTRAINT kg_edge_{r.lower()} IF NOT EXISTS FOR ()-[r:{r}]-() REQUIRE r.id IS UNIQUE' for r in sorted(RELATIONS)]

LOCK = '''MERGE (p:KGProject {id:$project})
SET p.lock_token=$revision
RETURN p.id AS id'''
UPSERT_NODES = '''UNWIND $rows AS row
MERGE (n:KGEntity {id:row.id, project_id:$project})
SET n.kind=row.kind, n.name=row.name, n.properties_json=row.properties_json,
    n.evidence_json=row.evidence_json, n.kg_revision=$revision
RETURN count(n) AS count'''
STALE_EDGES = '''MATCH (a:KGEntity {project_id:$project})-[r]->(b:KGEntity {project_id:$project})
WHERE r.kg_managed=true AND r.project_id=$project AND (r.kg_revision IS NULL OR r.kg_revision<>$revision)
DELETE r'''
STALE_NODES = '''MATCH (n:KGEntity {project_id:$project})
WHERE n.kg_revision IS NULL OR n.kg_revision<>$revision
DELETE n'''
# DELETE (not DETACH DELETE) refuses to remove nodes with unmanaged/external relationships.
PUBLISH = '''MATCH (p:KGProject {id:$project})
SET p.kg_revision=$revision, p.header_json=$header, p.snapshot_sha256=$digest,
    p.node_count=$nodes, p.relationship_count=$edges, p.imported_at=datetime()
RETURN p.id AS id'''
HEADER = '''MATCH (p:KGProject {id:$project}) RETURN p.kg_revision AS revision,
 p.header_json AS header, p.snapshot_sha256 AS digest, p.node_count AS nodes,
 p.relationship_count AS edges'''
READ_NODES = '''MATCH (n:KGEntity {project_id:$project})
WHERE n.kg_revision=$revision
RETURN n.id AS id,n.kind AS kind,n.name AS name,n.properties_json AS properties_json,n.evidence_json AS evidence_json
ORDER BY id LIMIT $cap'''
READ_EDGES = '''MATCH (a:KGEntity {project_id:$project})-[r]->(b:KGEntity {project_id:$project})
WHERE r.kg_managed=true AND r.project_id=$project AND r.kg_revision=$revision
AND a.kg_revision=$revision AND b.kg_revision=$revision
RETURN r.id AS id,a.id AS source,b.id AS target,type(r) AS relation,r.confidence AS confidence,r.evidence_json AS evidence_json
ORDER BY id LIMIT $cap'''
CHECK_CROSS = '''MATCH (a:KGEntity {project_id:$project})-[r]-(b)
WHERE r.kg_managed=true AND (b.project_id IS NULL OR b.project_id<>$project OR r.project_id IS NULL OR r.project_id<>$project OR NOT b:KGEntity)
RETURN count(r) AS count'''


def edge_query(relation):
    require(relation in RELATIONS, 'Unsupported relationship type')
    # The only interpolated token comes from the fixed schema allowlist, never raw input.
    return f'''UNWIND $rows AS row
MATCH (a:KGEntity {{id:row.source,project_id:$project}})
MATCH (b:KGEntity {{id:row.target,project_id:$project}})
MERGE (a)-[r:{relation} {{id:row.id,project_id:$project}}]->(b)
SET r.confidence=row.confidence,r.evidence_json=row.evidence_json,
    r.kg_revision=$revision,r.kg_managed=true
RETURN count(r) AS count'''


def batches(rows, size=100):
    for i in range(0,len(rows),size): yield rows[i:i+size]


def node_rows(g):
    return [{'id':n['id'],'kind':n['kind'],'name':n['name'], 'properties_json':canonical(n['properties']),'evidence_json':canonical(n['evidence'])} for n in g['nodes']]


def edge_rows(g, relation):
    return [{'id':e['id'],'source':e['source'],'target':e['target'],'confidence':e['confidence'],'evidence_json':canonical(e['evidence'])} for e in g['relationships'] if e['relation']==relation]


def write_transaction(tx,g,revision):
    p=g['project_id']; params={'project':p,'revision':revision}
    tx.run(LOCK,**params).consume()
    require(tx.run(CHECK_CROSS,project=p).single()['count']==0,'Managed cross-project relationship detected')
    for batch in batches(node_rows(g)):
        require(tx.run(UPSERT_NODES,rows=batch,**params).single()['count']==len(batch),'Node upsert count mismatch')
    for rel in sorted(RELATIONS):
        for batch in batches(edge_rows(g,rel)):
            require(tx.run(edge_query(rel),rows=batch,**params).single()['count']==len(batch),'Relationship upsert count mismatch')
    tx.run(STALE_EDGES,**params).consume()
    tx.run(STALE_NODES,**params).consume()
    tx.run(PUBLISH,**params,header=canonical({k:v for k,v in g.items() if k not in ('nodes','relationships')}),digest=digest(g),nodes=len(g['nodes']),edges=len(g['relationships'])).consume()
    # Validate the entire persisted graph inside the write transaction before commit.
    # Any mismatch aborts the complete refresh, including stale deletions.
    require(digest(read_transaction(tx,p))==digest(g),'Import round-trip mismatch')
    return {'project_id':p,'nodes':len(g['nodes']),'relationships':len(g['relationships']),'review_items':len(g['unresolved']),'snapshot_sha256':digest(g),'revision':revision}


def read_transaction(tx,p):
    h=tx.run(HEADER,project=p).single()
    require(h is not None and h['header'] is not None,'Project not loaded')
    require(type(h['nodes']) is int and 0<h['nodes']<=MAX_NODES and type(h['edges']) is int and 0<=h['edges']<=MAX_EDGES,'Stored counts exceed supported bounds')
    params={'project':p,'revision':h['revision']}
    nodes=[{'id':r['id'],'kind':r['kind'],'name':r['name'],'properties':json.loads(r['properties_json']),'evidence':json.loads(r['evidence_json'])} for r in tx.run(READ_NODES,cap=MAX_NODES+1,**params)]
    edges=[{'id':r['id'],'source':r['source'],'target':r['target'],'relation':r['relation'],'confidence':r['confidence'],'evidence':json.loads(r['evidence_json'])} for r in tx.run(READ_EDGES,cap=MAX_EDGES+1,**params)]
    require(len(nodes)==h['nodes'] and len(edges)==h['edges'],'Stored graph counts differ; retry after concurrent refresh or inspect corruption')
    g=validate({**json.loads(h['header']),'nodes':nodes,'relationships':edges},p)
    require(digest(g)==h['digest'],'Stored snapshot checksum mismatch')
    return g


class Neo4jStore:
    def __init__(self,driver,database='neo4j'):
        self.driver=driver; self.database=database
    @classmethod
    def from_env(cls,env_file='.env'):
        from dotenv import dotenv_values
        from neo4j import GraphDatabase
        config={**dotenv_values(env_file),**os.environ}
        uri=config.get('NEO4J_URI','bolt://127.0.0.1:7687'); u=urlsplit(uri)
        require(u.scheme=='bolt' and u.hostname in ('127.0.0.1','localhost','::1') and not u.username and not u.password and not u.path and not u.query and not u.fragment,'Only direct local Bolt connections are allowed in Phase 6')
        password=config.get('NEO4J_PASSWORD'); require(isinstance(password,str) and len(password)>=8,'Set a valid NEO4J_PASSWORD in private .env')
        driver=GraphDatabase.driver(uri,auth=(config.get('NEO4J_USER','neo4j'),password),max_connection_pool_size=5,connection_timeout=10,max_transaction_retry_time=15)
        return cls(driver,config.get('NEO4J_DATABASE','neo4j'))
    def __enter__(self): return self
    def __exit__(self,*exc): self.driver.close()
    def ping(self):
        self.driver.verify_connectivity()
        with self.driver.session(database=self.database) as s:
            return s.run('RETURN 1 AS ok').single()['ok']==1
    def init_schema(self):
        with self.driver.session(database=self.database) as s:
            for q in SCHEMA: s.run(q).consume()
    def load(self,g,expected_project):
        validate(g,project_id(expected_project))
        # Schema creation is separate from the atomic data import; it does not replace any graph data.
        self.init_schema()
        with self.driver.session(database=self.database) as s:
            return s.execute_write(write_transaction,g,uuid.uuid4().hex)
    def snapshot(self,p):
        project_id(p)
        with self.driver.session(database=self.database) as s:
            return s.execute_read(read_transaction,p)
    def projects(self):
        with self.driver.session(database=self.database) as s:
            return [dict(r) for r in s.run('MATCH (p:KGProject) WHERE p.kg_revision IS NOT NULL RETURN p.id AS project_id,p.node_count AS nodes,p.relationship_count AS relationships,p.snapshot_sha256 AS snapshot_sha256 ORDER BY project_id')]
