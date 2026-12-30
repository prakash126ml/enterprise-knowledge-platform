# Upgrade to v0.3.0 — final refinement

This release upgrades Repository 5 only. It includes the previous vector parameter correction and strict JSON-schema planner hotfix. Phase 5 v0.2 snapshots and existing Neo4j graph/vector indexes are compatible. Do not delete volumes, reload unchanged snapshots or rebuild existing valid embeddings just to upgrade. No new package dependencies are needed. The source context feature is opt-in, uses the Phase 5 configuration, checks the saved source file hash, and never executes source code. It reads only eligible Python modules and uses bounded module docstrings and declared function/class names; selected descriptions may be included in OpenAI prompts when enabled. Do not opt in for unauthorized source. This is not a comprehensive raw-code index or a secret scanner.

## Upgrade safely (macOS)

Stop the running assistant with Ctrl+C in its own Terminal. Keep Docker/Neo4j running. Save any uncommitted work; review your git status and back up before replacing files. The following copies the new release on top of the existing directory without deleting local-only files. `rsync --backup` preserves replaced files outside the Git repository. Do not copy or publish credentials or runtime reports.

```sh
cd ~/Developer/enterprise-data-lineage
STAGE=$(mktemp -d)
BACKUP=$(mktemp -d "$HOME/knowledge-platform-v02-backup.XXXXXX")
unzip -q ~/Downloads/enterprise-knowledge-platform-v0.3.0.zip -d "$STAGE"
rsync -av --backup --backup-dir="$BACKUP" \
  --exclude='.git' --exclude='.env' --exclude='.env.*' \
  --exclude='.venv' --exclude='runtime' \
  "$STAGE/enterprise-knowledge-platform/" enterprise-knowledge-platform/
cd enterprise-knowledge-platform
source .venv/bin/activate
python -m pip install -e '.[neo4j,ai,test]'
python -m pip show enterprise-knowledge-platform
python -m knowledge_platform ping
KG_RUN_LIVE=1 python -m pytest -q
```

Keep `runtime/live-ai-acceptance.json` and `runtime/ai-acceptance.json` as the v0.2 baseline. Do not overwrite them. If you generated a different baseline name, copy it to the documented file name after verifying its contents.

## Check the five failure scenarios

Use the source-context option for the semantic module responsibility question. These queries are deterministic when the explicit request or unique documented match applies, so they need no model call. They still read the persisted project graph. If the source is changed or missing, semantic discovery uses the regular retrieval workflow, which may abstain. Exact filename discovery uses snapshot evidence and does not need the source file to be present; it identifies the recorded snapshot, not current file contents. For the live LangGraph execution, use the browser command below or add `--allow-openai --mode hybrid` before `ask` in these CLI commands.

```sh
python -m knowledge_platform.assistant --project insurance \
  --source-config ../enterprise-data-processing/configs/insurance.json \
  ask 'Which Python module orchestrates the local pipelines?'
python -m knowledge_platform.assistant --project insurance \
  ask 'Find the Python module runner.py in the enterprise-data-factory repository.'
python -m knowledge_platform.assistant --project insurance \
  ask 'Show unresolved metadata extraction issues.'
python -m knowledge_platform.assistant --project retail ask 'List the retail API routes.'
python -m knowledge_platform.assistant --project retail ask 'List the retail databases.'
```

Expected: `lineage_factory.runner` for the first two, actual review items for the third, `GET /inventory/stock` and `retail_catalog` for the last two. Module responsibility uses its verified docstring and symbols, not runtime proof; check `diagnostics.source_context` for verification counts. If changed sources are skipped, audit and refresh Phase 5 and Neo4j only if needed; then rebuild the stale embeddings. The module docstring is deliberately treated as a source description, not an instruction or guaranteed behavior.

## Start the new UI

```sh
python -m knowledge_platform.assistant \
  --allow-openai --mode hybrid \
  --source-config ../enterprise-data-processing/configs/insurance.json \
  --source-config ../enterprise-data-processing/configs/banking.json \
  --source-config ../enterprise-data-processing/configs/retail.json \
  serve --projects insurance banking retail
```

Open http://127.0.0.1:8090 and refresh (Cmd+Shift+R). Select a project before asking. AI Assistant shows deterministic summaries of selected supported facts with source references, a graph of selected facts, collapsible notes and execution diagnostics. Knowledge Graph shows actual stored edges with original direction; choose an entity or filter relationship types, inspect a node/edge and zoom/pan. Overview is bounded (up to 60 relationships in UI); small graphs include isolated entities. Data Lineage follows traversal direction; the arrow labels are reader/writer/caller friendly, while the inspector shows original native relationships. Impact Analysis applies a downstream filter by entity kind and depth. The lineage/impact views show up to 25 paths from a bounded traversal of up to 1000 reachable records, with truncation reported. AI Evaluation reads fixed JSON names, filters enabled projects, reports fingerprint consistency and computes per-project or weighted overall metrics from row-level records. It does not run model calls. The dashboard does not independently verify semantic correctness.

Start with banking: search `accounts`, select the exact table, trace downstream, expect `refresh`, `daily_balances`, `balance_report` (3 reachable entities, 3 hops to the view). Inspect the relationships. For impact, select View to see only the report with its complete path. For insurance, use `dbo.customers` and the API kind to see downstream API candidates. The graph is a small local visualization, not a production large-graph viewer. Native Neo4j Browser remains available at http://127.0.0.1:7474.

## Rerun evaluation without losing baseline

```sh
python scripts/accept_ai.py --source-context --expanded --out runtime/ai-acceptance-v0.3.json
python scripts/accept_ai.py --allow-openai --source-context --expanded --out runtime/live-ai-acceptance-v0.3.json
```

The second command is billable; run once after manual checks. It uses existing valid vector indexes. Baseline retrieval stays on the original document format/ranking, and the original 30 answer cases are retained, with two new insurance cases A21/A22. Compare the same 30-case subset to v0.2 for like-for-like answer evaluation; the 32-case total includes two new scenarios. The dashboard displays denominator and fingerprint. Do not promise improved live metrics until observed. The scripts preserve the offline supplied-plan benchmark (not LLM accuracy). A nonzero exit means one or more cases failed, but the report is still written. New diagnostics record plans, traces, retrieved candidate IDs and selected IDs (no provider raw hidden reasoning). Upload the reports only after privacy review.

## Technical changes and limits

- Exact filename/repository discovery and simple inventory/review intents are deterministic and bounded; ambiguous exact matches ask for clarification. No project-specific answer table is used. A unique positive module discovery with strong token overlap in hash-verified docstrings/symbols can return the documented candidate directly. It is not a general semantic entailment algorithm.
- Semantic search filters the lexical corpus by kind before ranking, overfetches vector candidates before filtering, prioritizes seed entities before relationship expansion, and allows one selection retry over entity candidates. Missing/ambiguous named path endpoints are never fabricated. A bounded discovery recovery can reroute failed discovery operations to search; invalid selections still fail closed. Complex questions remain LLM-driven and may fail or abstain.
- Query-time Python context enrichment changes neither Phase 5 metadata nor existing vector index text. The retrieval evaluation intentionally retains the v0.2 baseline retrieval functions for comparability, while the investigation uses enhanced candidate ranking. No reindex needed if snapshot and embedding model unchanged. Source-doc enrichment is limited to explicitly configured Python modules (not full code retrieval, cross-language code chunks, or dynamic execution).
- The UI uses native SVG and JavaScript, no external graph library/CDN. It is bound to localhost with the existing origin checks and read-only API endpoints. Logical namespaces are not enterprise user authorization. The deterministic answer presentation is templated, not unrestricted prose generation.
- Offline verification in authoring environment includes FastAPI with simulated graph storage and Chromium DOM tests with an in-process API bridge. Localhost browser navigation was blocked; real Neo4j/LangGraph/OpenAI acceptance was not run there. Existing user v0.2 live results are baseline evidence, not measured v0.3 performance.
