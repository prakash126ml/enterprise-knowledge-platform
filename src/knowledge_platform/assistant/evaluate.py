"""Report retrieval and agent metrics separately; no LLM-as-judge claims."""
from statistics import mean
from ..contract import require

def retrieval_eval(retriever,cases,mode,k=5):
    rows=[]
    for c in cases:
        expected=set(c['expected']); require(bool(expected),'Empty expected IDs')
        ids=[r['entity_id'] for r in retriever.search(c['question'],k,mode)]
        matches=expected.intersection(ids); rank=next((i for i,v in enumerate(ids,1) if v in expected),None)
        rows.append({'id':c['id'],'expected':sorted(expected),'retrieved':ids,'hit':bool(matches),'recall':len(matches)/len(expected),'rr':1/rank if rank else 0})
    require(bool(rows),'No evaluation cases')
    return {'mode':mode,'k':k,'cases':len(rows),'hit_at_k':mean(r['hit'] for r in rows),'recall_at_k':mean(r['recall'] for r in rows),'mrr_at_k':mean(r['rr'] for r in rows),'results':rows}

def answer_eval(agent,cases,offline=False):
    rows=[]; g=agent.inv.tools
    for c in cases:
        r=agent.ask(c['question'],c['plan'] if offline else None,offline=offline)
        ids={i for f in r['facts'] for i in f['entity_ids']}; edges={i for f in r['facts'] for i in f['relationship_ids']}
        expected=set(c.get('expected_entities',[])); expected_edges=set(c.get('expected_edges',[]))
        supported=all(i in g.nodes for i in ids) and all(i in g.edges for i in edges)
        # Source references must exactly match the graph's source evidence, not merely a plausible file name.
        source_evidence=[ev for n in g.nodes.values() for ev in n['evidence']]+[ev for e in g.edges.values() for ev in e['evidence']]+[x['evidence'] for x in g.graph['unresolved'] if x.get('evidence')]
        citations=all(ev in source_evidence for ev in r['citations']) and (not r['facts'] or bool(r['citations']))
        tool_ok=r.get('plan',{}).get('op')==c['plan']['op']; status_ok=r['status'] in c.get('expected_status',['answered'])
        answer_ok=expected.issubset(ids) and expected_edges.issubset(edges) and status_ok
        rows.append({'id':c['id'],'status':r['status'],'tool_correct':tool_ok,'expected_evidence_covered':answer_ok,'graph_references_valid':supported,'citation_references_valid':citations,'passed':tool_ok and answer_ok and supported and citations,'elapsed_ms':r['elapsed_ms'],'usage':r['usage'],'case_group':c.get('case_group','core'),'question':c['question'],'expected_op':c['plan']['op'],'plan':r['plan'],'trace':r['trace'],'selected_entities':sorted(ids),'selected_relationships':sorted(edges),'diagnostics':r['diagnostics']})
    require(bool(rows),'No evaluation cases')
    return {'mode':'supplied-plan offline logic (not LLM accuracy)' if offline else 'live model routing and evidence selection','cases':len(rows),'passed':sum(x['passed'] for x in rows),'tool_accuracy':mean(x['tool_correct'] for x in rows),'expected_evidence_success':mean(x['expected_evidence_covered'] for x in rows),'graph_reference_validity':mean(x['graph_references_valid'] for x in rows),'citation_reference_validity':mean(x['citation_references_valid'] for x in rows),'mean_elapsed_ms':mean(x['elapsed_ms'] for x in rows),'results':rows,'scope':'Curated regression set; reference validity is not independent semantic entailment or production accuracy.'}
