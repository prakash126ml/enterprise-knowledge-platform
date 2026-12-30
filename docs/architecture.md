# Phase 6 architecture and AI engineering explanation

## Story: the map of a company

Think of Phase 5 as a surveyor that visits different departments, records their names and connections, and writes down the source of each observation. Phase 6 is the map database. Neo4j stores entities as vertices and connections as directed relationships. Phase 7 is a navigator that selects the correct route-finding tool. Phase 8 explains the route and cites the map evidence using the language model. The LLM should not invent the roads.

## Persistence model

- `(:KGProject {id, kg_revision, header_json, snapshot_sha256, node_count, relationship_count})` is the project control record. Header JSON preserves schema version, review items, manifest, Git HEADs and coverage. No physical graph edge links it to each entity; membership is enforced by the project property and canonical IDs.
- `(:KGEntity {id, project_id, kind, name, properties_json, evidence_json, kg_revision})` is a common label and heterogeneous kind property. Canonical IDs are inherited from Phase 5; there is a global unique ID constraint. This is a pragmatic property graph schema, not RDF/OWL reasoning.
- Native typed directed relationships include `READS_FROM`, `WRITES_TO`, `CALLS`, `EXECUTES`, `CONTAINS`, `DEPENDS_ON`, `USES`, `CONNECTS_TO`, `EXPOSES`, `REFERENCES`. They carry unique `id`, `project_id`, `confidence`, `evidence_json`, `kg_revision` and `kg_managed`. A uniqueness constraint for each supported type prevents duplicate IDs within its type. Relationship IDs are revalidated by the Phase 5 hashing rule. Unknown types require explicit schema evolution; we do not fabricate TRANSFORMS or DOCUMENTS edges.
- Neo4j properties do not hold arbitrary nested map objects. We preserve nested attributes/evidence as JSON strings to avoid flattening or information loss. Kind/name/identity/confidence remain queryable scalar properties. This is not a vector index; future embeddings will be separate.
- Every read/write graph query includes project scope. Parameterized values are passed through the Neo4j driver; the only generated Cypher token is the relationship type chosen from a fixed allowlist. Project selection in a future agent must come from trusted application state. Logical isolation is not access-control enforcement; Neo4j admin can see every project. Do not host this proof of concept for untrusted users.

## Atomic snapshot refresh

1. Parse and validate full Phase 5 v2 JSON and expected project ID. Reject invalid endpoints, identifiers, duplicate IDs, relationships without evidence, or evidence whose checksum differs from the manifest. Bounds: 64 MiB JSON, 20k entities, 100k edges. These are guardrails, not a measured scaling guarantee.
2. Create idempotent schema constraints/index. Open one managed data write transaction. Acquire a write lock on the project record via SET of a revision token, serializing same-project writers.
3. MERGE all nodes by canonical ID/project. MERGE native typed edges after matching both endpoints within the project. Batch 100 records per statement within the single transaction. Check returned counts.
4. Delete stale managed edges only within the project, then stale nodes with DELETE (not DETACH DELETE). If external/unmanaged edges would be affected, fail and roll back instead. Detect managed cross-project links before writing.
5. Publish header/counts/revision/hash; re-read all persisted entities and managed relationships at that revision inside the same transaction. Check counts, validate schema, compare canonical SHA-256 before commit. A failure rolls back data changes. Schema DDL is a separate operation and remains if data import fails.
6. Read tools retrieve only one selected project/revision. If a concurrent refresh makes the read inconsistent, count/hash mismatch fails rather than silently mixing generations. Avoid concurrent refresh and demonstration in this local POC. Graph read validation is not a global integrity audit of arbitrary external Neo4j records.

This achieves repeatable imports and full snapshot replacement. It does not implement incremental parsing, event-driven Git synchronization, RBAC, or distributed transactions. A valid snapshot may be incomplete due to parser review items. No raw business data is imported. Metadata itself can contain sensitive architecture identifiers; review before sharing. Source hashes show consistency with the exported manifest; they do not independently prove parser accuracy or Git commit content. `audit-sources` optionally compares current local files against that manifest.

## Data lineage direction (essential interview topic)

Stored edge: `(reader)-[:READS_FROM]->(table)`. Information flow: `table -> reader` (reverse). Stored edge `(writer)-[:WRITES_TO]->(table)`. Flow follows stored direction. Stored edge `(caller)-[:CALLS]->(callee)`. Potential change impact flows `callee -> caller` (reverse). Upstream reverses the resulting flow. Dataset aliases are excluded. FK/ownership/execution ordering are *structural* and appear via neighbors, not data-flow BFS. This follows the Phase 5 v2 contract; it is not exhaustive software change analysis.

The bounded BFS returns one shortest potential path per reached node, deterministic tie-breaking, max 20 hops, at most 1,000 visible results with total/truncation metadata. `path` searches a specific pair without truncation of its target. Path evidence keeps the original relationship ID, type, classification and source locations. Negative reachability means no supported path found within scope/depth, not proof no dependency exists. `confidence=DECLARED` filters inferred relationships out; `OBSERVED` does not appear in Phase 5 static snapshots. Path visualization explicitly displays traversal direction while evidence shows stored direction. BFS complexity O(V+E) ignoring per-adjacency sort, evidence materialization and serialization; the current implementation reads the bounded project snapshot into memory. Native Cypher examples are provided for direct graph inspection, not unrestricted agent-generated queries.

## AI-ready tools

| Tool | Responsibility |
|---|---|
| `GraphTools.search` | Resolve exact or partial entity names/IDs; return candidates, never guess ambiguous identity |
| `GraphTools.entity` | Metadata and source provenance |
| `GraphTools.neighbors` | Structural relationships, including FK and calls |
| `GraphTools.lineage` | Upstream/downstream bounded flow traversal |
| `GraphTools.path` | Exact source-to-target shortest path |
| `GraphTools.relationship` | Source evidence for exact relationship ID |
| `GraphTools.review` | Known extraction gaps |
| `GraphTools.evaluate` | Check expected positive and negative reachability |

These typed Python methods are suitable for LangGraph wrapping later. Agent tool calls should be parameter-validated, bounded, read-only, scoped by trusted project ID, and record provenance. Don't give the model unrestricted database access or treat retrieved text as instructions. Source evidence is untrusted data. Phase 7 and 8 will add tool routing, generation, grounding checks, semantic/vector retrieval and held-out evaluation. Existing lexical retrieval evaluation is not repeated or claimed improved here.

## References

Neo4j driver transactions: https://neo4j.com/docs/python-manual/current/transactions/
Neo4j 5 constraints: https://neo4j.com/docs/cypher-manual/5/constraints/create-constraints/
Docker configuration: https://neo4j.com/docs/operations-manual/current/docker/configuration/
