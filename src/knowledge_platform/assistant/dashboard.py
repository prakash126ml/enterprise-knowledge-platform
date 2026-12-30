"""Read only the fixed local evaluation report names. Never expose arbitrary files."""
from pathlib import Path
import json
from statistics import mean

REPORTS={'baseline':'live-ai-acceptance.json','current':'live-ai-acceptance-v0.3.json','offline':'ai-acceptance-v0.3.json'}

def dashboard(runtime, allowed, current):
    result=[]
    for name,filename in REPORTS.items():
        path=Path(runtime)/filename
        if not path.is_file() or path.is_symlink(): continue
        try:
            with path.open('rb') as f: raw=f.read(8_000_001)
            if len(raw)>8_000_000: raise ValueError('Too large')
            data=json.loads(raw); projects=[]
            for p in data['projects']:
                if p['project'] not in allowed: continue
                a=p['answers']; rows=a['results']; core=[x for x in rows if x.get('case_group','core')=='core']; ret=[]
                for r in p['retrieval']:
                    rs=r['results']; ret.append({'mode':r['mode'],'k':r['k'],'cases':len(rs),'hit_at_k':mean(x['hit'] for x in rs),'recall_at_k':mean(x['recall'] for x in rs),'mrr_at_k':mean(x['rr'] for x in rs)})
                projects.append({'project':p['project'],'snapshot_sha256':p['snapshot_sha256'],'current_snapshot':current.get(p['project'])==p['snapshot_sha256'],'retrieval':ret,'cases':len(rows),'passed':sum(bool(x['passed']) for x in rows),'core_cases':len(core),'core_passed':sum(bool(x['passed']) for x in core),'tool_accuracy':mean(x['tool_correct'] for x in rows),'expected_evidence_success':mean(x['expected_evidence_covered'] for x in rows),'citation_reference_validity':mean(x['citation_references_valid'] for x in rows),'graph_reference_validity':mean(x['graph_references_valid'] for x in rows),'mean_elapsed_ms':mean(x['elapsed_ms'] for x in rows),'failures':[{'id':x['id'],'status':x['status'],'tool_correct':x['tool_correct'],'expected_evidence_covered':x['expected_evidence_covered']} for x in rows if not x['passed']]})
            result.append({'name':name,'filename':filename,'release':data.get('release','v0.2 (unversioned report)'),'live_openai':bool(data['live_openai']),'expanded':bool(data.get('expanded')),'projects':projects})
        except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError): result.append({'name':name,'filename':filename,'error':'Invalid or incomplete report'})
    return {'reports':result,'scope':'Curated regression metrics; citation reference validity does not establish semantic correctness. Compare matching snapshots and benchmark sizes.'}
