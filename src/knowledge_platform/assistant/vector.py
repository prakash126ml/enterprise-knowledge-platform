"""Per-project Neo4j 5.26 vector index; vectors are separate from managed graph nodes."""
import hashlib, math
from ..contract import project_id, digest, require
from .retrieval import documents

DIM=1536

def names(project):
    # Only a digest-derived, fixed alphabet identifier is interpolated in Cypher.
    suffix=hashlib.sha256(project_id(project).encode()).hexdigest()
    return 'KGV_'+suffix, 'kg_vector_'+suffix

def check_vector(v):
    require(isinstance(v,list) and len(v)==DIM and all(type(x) in (int,float) and math.isfinite(x) for x in v) and any(v),'Invalid embedding')
    return v

class Neo4jVectors:
    def __init__(self, store, snapshot, provider):
        self.store=store; self.project=snapshot['project_id']; self.snapshot=snapshot
        self.sha=digest(snapshot); self.provider=provider; self.model=provider.embedding_model
        self.label,self.index=names(self.project)
    def build(self):
        docs=documents(self.snapshot); require(0<len(docs)<=5000,'Index supports 1..5000 documents')
        rows=[]
        for i in range(0,len(docs),32):
            chunk=docs[i:i+32]; vectors=self.provider.embed([d['text'][:12000] for d in chunk]); require(len(vectors)==len(chunk),'Embedding response count mismatch')
            rows.extend({'id':d['entity_id'],'vector':check_vector(v)} for d,v in zip(chunk,vectors))
        with self.store.driver.session(database=self.store.database) as s:
            s.run(f"CREATE VECTOR INDEX {self.index} IF NOT EXISTS FOR (v:{self.label}) ON (v.embedding) OPTIONS {{indexConfig: {{`vector.dimensions`: 1536, `vector.similarity_function`: 'cosine'}}}}").consume()
            def write(tx):
                h=tx.run('MATCH (p:KGProject {id:$p}) SET p.vector_lock=coalesce(p.vector_lock,0)+1 RETURN p.snapshot_sha256 AS sha',p=self.project).single()
                require(h is not None and h['sha']==self.sha,'Graph changed; retry indexing')
                tx.run(f'MATCH (v:{self.label} {{project_id:$p}}) DELETE v',p=self.project).consume()
                for i in range(0,len(rows),32):
                    tx.run(f'UNWIND $rows AS row CREATE (v:{self.label} {{project_id:$p,entity_id:row.id,snapshot_sha256:$sha,model:$model,embedding:row.vector}})',rows=rows[i:i+32],p=self.project,sha=self.sha,model=self.model).consume()
                tx.run('MATCH (p:KGProject {id:$p}) SET p.vector_sha256=$sha,p.vector_model=$model,p.vector_count=$count',p=self.project,sha=self.sha,model=self.model,count=len(rows)).consume()
            s.execute_write(write)
            s.run('CALL db.awaitIndex($index, 120)',index=self.index).consume()
        return {'project_id':self.project,'documents':len(rows),'snapshot_sha256':self.sha,'model':self.model,'index':self.index}
    def search(self,query,k):
        with self.store.driver.session(database=self.store.database) as s:
            h=s.run('MATCH (p:KGProject {id:$p}) RETURN p.snapshot_sha256 AS sha,p.vector_sha256 AS indexed,p.vector_model AS model,p.vector_count AS count',p=self.project).single()
            require(h is not None and h['sha']==self.sha==h['indexed'] and h['model']==self.model and h['count']>0,'Vector index stale or missing; rebuild')
            q=check_vector(self.provider.embed([query])[0])
            rows=s.run('CALL db.index.vector.queryNodes($index,$k,$embedding) YIELD node,score MATCH (p:KGProject {id:$p}) WHERE p.snapshot_sha256=$sha AND p.vector_sha256=$sha AND p.vector_model=$model AND node.project_id=$p AND node.snapshot_sha256=$sha AND node.model=$model RETURN node.entity_id AS id,score ORDER BY score DESC,id',index=self.index,k=min(k,h['count']),embedding=q,p=self.project,sha=self.sha,model=self.model)
            result=[(r['id'],r['score']) for r in rows]
            require(bool(result),'Index returned no current project vectors; rebuild or retry')
            return result
