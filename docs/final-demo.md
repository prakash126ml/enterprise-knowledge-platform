# Final local demonstration (Phases 1–11)

## What to show, not memorize

1. Open the local AI assistant and select the insurance project. The first four repos are sample enterprise systems; they are the things the fifth repository analyzes.
2. Ask `Where does dbo.customers originate? Show upstream tables.` The answer is expected to include a source-backed path. Inspect source citations, confidence and tool trace.
3. Ask `Is there a downstream data dependency path from customer_source to GET /api/v1/customers/{id}?` The regression snapshot has an eight-hop path. If an entity is ambiguous choose its exact ID, then resubmit the question. The assistant does not promise to infer arbitrary references.
4. Ask `Which stored procedure writes to dbo.customers?` Inspect the WRITES_TO relationship and its SQL evidence.
5. Ask `What downstream components consume customers?` Show that duplicate names require clarification, rather than guessed identities.
6. Ask `Trace upstream lineage of nonexistent_table_xyz.` Show insufficiency instead of fabrication.
7. Switch to banking; ask `Is there a downstream data dependency path from public.accounts to public.balance_report?` The expected path is accounts -> refresh -> daily_balances -> balance_report. Switch to retail; ask `Which pipeline writes to retail_catalog.stock?` No extractor or agent changes are needed.
8. Show the independent graph explorer and Neo4j Browser. In Neo4j Browser: `MATCH (a:KGEntity {project_id:'banking'})-[r]->(b:KGEntity {project_id:'banking'}) RETURN a,r,b LIMIT 30;`.
9. Show `runtime/ai-acceptance.json` after offline and live evaluation. Report measured results, not aspirational metrics.

## Pitch (about 45 seconds)

Enterprise engineers often spend significant time determining which applications use a table or how a report was generated. This prototype indexes technical metadata from independently maintained repositories and represents dependencies as a graph. It accepts different repository counts and business domains through configuration. A bounded LangGraph workflow uses OpenAI to select an investigation operation and relevant evidence. BM25 and Neo4j vector search can identify candidate evidence, and deterministic graph traversal finds supported dependency paths. The answer renderer cites actual source locations and labels static inferences. This can support change planning, troubleshooting and onboarding. The prototype has been validated with synthetic insurance, banking and retail examples; a production pilot would be needed to measure business savings and accuracy at scale.

## Evidence checklist

- Existing phase 2/3 live integration: user must capture local test output.
- Java: run Maven and HTTP smoke test in repository 3; do not assume archived source proves live execution.
- Phase 5: regenerate all three snapshots, review extraction issues, run regression tests.
- Phase 6: validate live Neo4j storage and graph round-trip.
- Phase 7: execute actual LangGraph tests and live OpenAI planner; report errors and ambiguity rates.
- Phase 8: build actual semantic indexes; compare lexical/vector/hybrid metrics. No fabricated embedding scores.
- Phase 9: browse http://127.0.0.1:8090; verify local API behavior.
- Phase 10: run offline and live acceptance. The latter incurs API charges. Preserve reports privately.
- Phase 11: use this guide and recorded local results for the presentation. Do not assert production readiness or measured ROI.

## Scope and limitations

Only static source metadata covered by Phase 5 adapters is represented. No arbitrary Cypher generation, autonomous writes, conversational memory, unrestricted agent loop, live incident root-cause proof, full column-level lineage, production authentication, multi-tenant security, semantic entailment judge, or generic operational-log connector. The OpenAI model plans a single bounded investigation and selects relevant existing facts; final prose is deterministic and citation-bearing rather than unrestricted LLM generation. No secrets or raw source text are intentionally sent, but identifiers, questions and technical fact text are transmitted. Use approved synthetic material only unless authorization explicitly permits external inference. Browser app replaces optional .NET UI. OpenAI and Neo4j live tests must be run locally; authoring environment could not download LangGraph/OpenAI/Neo4j packages.
