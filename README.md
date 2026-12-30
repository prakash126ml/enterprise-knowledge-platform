# Enterprise Knowledge Platform — Phase 6 (v0.1.0)

A local, repository-agnostic Neo4j knowledge graph, built on the metadata v2.0 produced by Phase 5 v0.2. No Azure subscription, OpenAI calls, new SQL databases, or cloud deployment. The three demonstration projects are *inputs*, not core dependencies. The graph stores metadata, not customer business records. The original source snapshots contain static declarations and inferences, not proof of runtime execution.

## 1. Folder map

```
enterprise-knowledge-platform/
  src/knowledge_platform/
    contract.py       # strict v2 validation and canonical digest
    store.py          # Neo4j constraints, typed MERGE, atomic scoped refresh
    graph.py          # reusable evidence/search/lineage/path tools
    source_audit.py   # verify local source file hashes
    visualize.py      # standalone HTML/SVG path + source evidence
    __main__.py       # CLI
  cypher/             # schema and read-only Browser examples
  scripts/            # password setup and multi-project acceptance
  tests/              # offline tests, synthetic fixtures, opt-in real Neo4j test
  docs/               # architecture, validation record and demo guide
  compose.yaml        # local Neo4j Community 5.26
  .env.example        # no credentials
  pyproject.toml      # independent Python package
```

## 2. Before you begin

Complete Phase 5 v0.2 in the sibling `enterprise-data-processing` repository. If needed, regenerate its three snapshots from that repository (using its own virtual environment):

```sh
cd ~/Developer/enterprise-data-lineage/enterprise-data-processing
.venv/bin/python -m enterprise_knowledge --output runtime/insurance ingest --config configs/insurance.json
.venv/bin/python -m enterprise_knowledge --output runtime/banking ingest --config configs/banking.json
.venv/bin/python -m enterprise_knowledge --output runtime/retail ingest --config configs/retail.json
```

Only the generic v2 output is accepted; not the legacy `insurance_processing extract` output. A fourth project can use any valid Phase 5 config/output, with no changes to Phase 6 code. You do not have to create banking/retail fixtures yourself; Phase 5 v0.2 includes them.

## 3. Install on the Mac

From the ZIP extracted into the workspace:

```sh
cd ~/Developer/enterprise-data-lineage/enterprise-knowledge-platform
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[neo4j,test]'
python -m pytest -q -m 'not live'
python scripts/validate_workspace.py
```

Expected from original archives: 45 offline tests pass, 8/8 insurance + 2/2 banking + 2/2 retail paths. Counts can change with your edits. Offline mode does not start Neo4j. If you need only offline tests, `pip install -e '.[test]'` is sufficient. The live test is intentionally skipped unless enabled.

## 4. Start Neo4j

Open Docker Desktop. This phase requires no relational database connectivity. If RAM is constrained, stop SQL/MySQL/PostgreSQL and Java server temporarily (stop, never delete volumes). Check `docker ps -a` and ports 7474 and 7687 before creating a new Neo4j container. If another Neo4j already occupies them, stop that container or deliberately change port settings and URI; preserve its volume and credentials. Use a dedicated database for this demo.

```sh
python scripts/setup_local.py
docker compose up -d
docker compose ps
docker logs --tail 40 lineage-neo4j
python -m knowledge_platform ping
python -m knowledge_platform init
```

`setup_local.py` creates a private `.env` once, containing a strong generated password. It does not print or overwrite it. To use Browser, open `.env` privately in VS Code (`code .env`), copy only the `NEO4J_PASSWORD` value and save securely; do not share it or commit it. Browser: http://127.0.0.1:7474, connection URL `bolt://127.0.0.1:7687`, user `neo4j`, password from `.env`, database `neo4j`. A fresh volume uses `NEO4J_AUTH`; an existing volume retains its original password even if `.env` changes. `docker compose stop` preserves data. Do not use `down -v` or `MATCH (n) DETACH DELETE n`. The compose image uses a floating 5.26 Community patch tag, not an immutable digest; pin a tested patch/digest for formal reproducibility. Local-only ports, 2 GiB container limit, 512 MiB heap, 256 MiB page cache. No APOC or GDS plugin needed.

## 5. Import and verify

The easiest acceptance command loads **insurance, banking, retail** from Phase 5 snapshots, reloads each, verifies the canonical digest, checks paths, and verifies all three still match. It intentionally replaces earlier managed snapshots for those three named projects, not other projects. Review unresolved records before publishing; a valid snapshot may still contain extraction gaps.

```sh
python scripts/validate_workspace.py --live
python -m knowledge_platform projects
```

To load only one project explicitly:

```sh
python -m knowledge_platform --project insurance load ../enterprise-data-processing/runtime/insurance/metadata.json
python -m knowledge_platform --project insurance verify ../enterprise-data-processing/runtime/insurance/metadata.json
python -m knowledge_platform --project insurance stats
python -m knowledge_platform --project insurance review --limit 10
```

Input validation rejects a mismatched project, v1 data, duplicate IDs, unsupported relations, dangling endpoints or inconsistent evidence hashes before starting import. The import uses one managed data transaction; schema setup is separate. Typed relationships and project-scoped node IDs are preserved. A lock on the project record serializes same-project writers. Stale managed edges are removed before stale nodes. Deleting a stale node that has an unmanaged edge fails instead of detaching unrelated data. Round-trip digest validation happens before commit. This is scoped data isolation, not an authorization system.

## 6. Query and demonstrate

```sh
python -m knowledge_platform --project insurance search customers --kind Table
python -m knowledge_platform --project insurance neighbors 'project:insurance:table:core:dbo:customers' --limit 20
python -m knowledge_platform --project insurance lineage 'project:insurance:table:core:dbo:customers' --direction upstream --depth 12
python -m knowledge_platform --project insurance lineage 'project:insurance:table:source:insurance_source:customer_source' --depth 12 --limit 20
python -m knowledge_platform --project banking path 'project:banking:table:ledger-db:public:accounts' 'project:banking:view:ledger-db:public:balance_report'
python -m knowledge_platform --project insurance visualize-case --cases ../enterprise-data-processing/evaluation/v2_insurance_path.json --case-id P02 --out runtime/insurance/customer-to-api.html
open runtime/insurance/customer-to-api.html
```

The visualization is a real path with evidence, not an LLM-generated diagram. For other projects use `search`, then `path START TARGET` or `visualize START TARGET --out runtime/path.html`. Use canonical IDs to disambiguate same names. `entity ID` retrieves metadata; `evidence EDGE_ID` retrieves the original stored relationship and citations. `neighbors` includes structural/control dependencies; `lineage` deliberately limits to Phase 5 data-flow semantics. `search` is simple entity-name/ID matching, not BM25/semantic retrieval. Phase 5 BM25 remains the measured baseline. Phase 8 will add hybrid retrieval and embeddings.

To check whether already scanned source files match their stored SHA-256:

```sh
python -m knowledge_platform --project insurance audit-sources --config ../enterprise-data-processing/configs/insurance.json
```

The audit does not discover new files or prove parser correctness; rerun Phase 5 discovery then reload to refresh. No source content is printed. Static analysis may have false positives/negatives; the evidence indicates a location in a particular snapshot, not proof the inference is correct.

Neo4j Browser: run the examples in `cypher/02_queries.cypher` individually. The application does not expose an arbitrary Cypher execution endpoint. Browser is the local administrator interface; never let untrusted users submit admin queries. The CLI reads a bounded project graph from Neo4j using parameterized Cypher, verifies its digest and performs deterministic BFS in Python. Native Cypher examples show structural patterns and one-hop traversal. This design is deliberately for small proof-of-concept graphs, not millions of entities.

## 7. Live transaction acceptance

With Neo4j running in this repository and `.env` configured:

```sh
KG_RUN_LIVE=1 python -m pytest -q -m live
```

The test uses unique temporary project IDs, validates round-trip integrity, repeat loads, physical stale-node removal, isolation, rejection of invalid snapshots, rollback on an unmanaged relationship, and scoped cleanup. It does not overwrite your demonstration projects. `python -m pytest -q` normally reports 45 passes and one skipped live test. The authoring environment lacks Docker/Neo4j and could not install the driver, so real Neo4j execution is **not yet verified**. See `docs/test-results.txt`.

## 8. Future AI integration

```python
from knowledge_platform.store import Neo4jStore
from knowledge_platform.graph import GraphTools
with Neo4jStore.from_env() as store:
    tools = GraphTools(store.snapshot('banking'))
    print(tools.search('accounts', kind='Table'))
```

Phase 7 will wrap these typed methods as LangGraph tools, with project context fixed by the application, not chosen by the model. Phase 8 will reuse evidence IDs and add OpenAI embeddings, lexical/semantic fusion, graph expansion and generation with citations. No OpenAI API key is needed yet. See `docs/architecture.md` for detailed explanation.

## 9. Public GitHub and shutdown

```sh
git init -b main
git check-ignore .env runtime/insurance/customer-to-api.html
git add .
git diff --cached --stat
git ls-files -- .env
git commit -m 'Implement project-scoped Neo4j knowledge graph and lineage tools'
gh repo create enterprise-knowledge-platform --public --source=. --remote=origin --push
```

Review staged files before committing. The last `git ls-files` should print nothing. Use the existing remote if already created. Never publish private repository snapshots, source paths, secrets or real business records. Only synthetic fixtures are bundled. Optional GitHub Actions runs offline tests, not deployment.

```sh
docker compose stop
# resume later:
docker compose up -d
```
