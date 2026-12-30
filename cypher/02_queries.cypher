// Run each statement separately in Neo4j Browser. The :param command is Browser-only.
:param project => 'insurance';
// All projects (local admin only).
MATCH (p:KGProject) RETURN p.id, p.node_count, p.relationship_count, p.snapshot_sha256 ORDER BY p.id;
// Graph sample; no unrestricted full-graph render.
MATCH (a:KGEntity {project_id:$project})-[r]->(b:KGEntity {project_id:$project})
WHERE r.kg_managed=true AND r.project_id=$project
RETURN a,r,b LIMIT 80;
// Ontology counts.
MATCH (n:KGEntity {project_id:$project}) RETURN n.kind AS kind,count(*) AS count ORDER BY count DESC;
MATCH (a:KGEntity {project_id:$project})-[r]->(b:KGEntity {project_id:$project})
WHERE r.kg_managed=true AND r.project_id=$project RETURN type(r) AS relation,r.confidence AS confidence,count(*) AS count;
// Exact entity lookup; inspect the node property evidence_json in Browser.
MATCH (n:KGEntity {project_id:$project,kind:'Table'}) WHERE n.name='customers' RETURN n;
// A reusable 2-hop read/write lineage pattern: source -> processor -> target.
MATCH (source:KGEntity {project_id:$project})<-[read:READS_FROM]-(processor:KGEntity {project_id:$project})-[write:WRITES_TO]->(target:KGEntity {project_id:$project})
WHERE read.project_id=$project AND write.project_id=$project AND read.kg_managed=true AND write.kg_managed=true
AND source.kind IN ['Table','View'] AND target.kind IN ['Table','View']
RETURN source,read,processor,write,target LIMIT 50;
// Downstream one-hop. Direction is derived from relationship semantics, not blindly followed.
:param entity => 'project:insurance:table:core:dbo:customers';
MATCH (n:KGEntity {project_id:$project,id:$entity})<-[r:READS_FROM|CALLS]-(consumer:KGEntity {project_id:$project})
WHERE r.project_id=$project AND r.kg_managed=true AND n.kind<>'Dataset' AND consumer.kind<>'Dataset'
RETURN n,r,consumer
UNION ALL
MATCH (n:KGEntity {project_id:$project,id:$entity})-[r:WRITES_TO]->(consumer:KGEntity {project_id:$project})
WHERE r.project_id=$project AND r.kg_managed=true AND n.kind<>'Dataset' AND consumer.kind<>'Dataset'
RETURN n,r,consumer;
// Database -> API overview: direct consumer methods, not a claim of runtime execution.
MATCH (t:KGEntity {project_id:$project,kind:'Table'})<-[r:READS_FROM]-(m:KGEntity {project_id:$project,kind:'JavaMethod'})
WHERE r.project_id=$project AND r.kg_managed=true RETURN t,r,m LIMIT 50;
// Banking end-to-end explicit 3-hop native Cypher query.
:param project => 'banking';
MATCH (a:KGEntity {project_id:$project,kind:'Table',name:'accounts'})<-[r1:READS_FROM]-(f:KGEntity {project_id:$project})-[r2:WRITES_TO]->(b:KGEntity {project_id:$project})<-[r3:READS_FROM]-(v:KGEntity {project_id:$project,kind:'View'})
WHERE all(r IN [r1,r2,r3] WHERE r.kg_managed=true AND r.project_id=$project)
RETURN a,r1,f,r2,b,r3,v LIMIT 20;
