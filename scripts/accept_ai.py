"""Evaluate all three example projects. No API calls unless explicitly opted in."""
import argparse,json
from pathlib import Path
from knowledge_platform.contract import read_snapshot,digest
from knowledge_platform.store import Neo4jStore
from knowledge_platform.assistant.agent import Agent,Investigation
from knowledge_platform.assistant.provider import OpenAIProvider
from knowledge_platform.assistant.vector import Neo4jVectors
from knowledge_platform.assistant.evaluate import retrieval_eval,answer_eval
from contextlib import ExitStack

p=argparse.ArgumentParser();p.add_argument('--processing',type=Path,default=Path('../enterprise-data-processing'));p.add_argument('--allow-openai',action='store_true');p.add_argument('--build-index',action='store_true');p.add_argument('--out',type=Path,default=Path('runtime/ai-acceptance.json'));p.add_argument('--source-context',action='store_true',help='Opt in to local Python documentation and symbols');p.add_argument('--expanded',action='store_true',help='Also run two module-discovery cases');a=p.parse_args()
if a.build_index and not a.allow_openai:p.error('--build-index requires --allow-openai')
reports=[]
with ExitStack() as stack:
    store=stack.enter_context(Neo4jStore.from_env()) if a.allow_openai else None
    for project in ('insurance','banking','retail'):
        g=read_snapshot(a.processing/'runtime'/project/'metadata.json',project)
        provider=OpenAIProvider() if a.allow_openai else None
        vector=None
        if store:
            actual=store.snapshot(project)
            if digest(actual)!=digest(g):raise SystemExit('Graph differs from Phase 5 snapshot; reload before testing')
            g=actual; vector=Neo4jVectors(store,g,provider)
            if a.build_index:print('Indexed',project,vector.build()['documents'])
        inv=Investigation(g,provider,vector.search if vector else None,'hybrid' if vector else 'lexical',a.processing/'configs'/f'{project}.json' if a.source_context else None)
        retrieval_cases=json.loads((a.processing/'evaluation'/f'v2_{project}_retrieval.json').read_text())
        answers=json.loads((Path('evaluation')/f'{project}_answers.json').read_text())
        if a.expanded and project=='insurance': answers+=json.loads(Path('evaluation/insurance_discovery.json').read_text())
        metrics=[retrieval_eval(inv.retriever,retrieval_cases,m) for m in (['lexical','vector','hybrid'] if vector else ['lexical'])]
        result=answer_eval(Agent(inv),answers,offline=not a.allow_openai)
        reports.append({'project':project,'snapshot_sha256':digest(g),'retrieval':metrics,'answers':result,'usage':provider.usage if provider else []})
        print(project,'answers',f"{result['passed']}/{result['cases']}",'; '.join(f"{m['mode']} Hit@5 {m['hit_at_k']:.1%}" for m in metrics))
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps({'release':'0.3.0','expanded':a.expanded,'source_context':a.source_context,'live_openai':a.allow_openai,'projects':reports},indent=2))
print('Report:',a.out)
raise SystemExit(int(any(r['answers']['passed']!=r['answers']['cases'] for r in reports)))
