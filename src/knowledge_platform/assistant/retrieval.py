"""Phase 5 lexical baseline, retained for apples-to-apples evaluation."""
from collections import Counter, defaultdict, deque
import math
import re

STOP=set('a an the of to for by and is are which what how show me in from does do on can all this with'.split())
def tokens(text):
    text=re.sub(r'([a-z0-9])([A-Z])',r'\1 \2',text)
    words=re.findall(r'[a-z0-9]+',text.lower()); result=[]
    for w in words:
        if w in STOP: continue
        if w.endswith('ies') and len(w)>4: w=w[:-3]+'y'
        elif w.endswith('s') and len(w)>4 and not w.endswith('ss'): w=w[:-1]
        result.append(w)
    return result

def documents(graph):
    """One evidence card per domain entity, with bounded adjacent facts; no source rows or raw code."""
    nodes={n['id']:n for n in graph['nodes']}; adjacency=defaultdict(list)
    for e in graph['relationships']:
        if e['relation']=='CONTAINS': continue
        adjacency[e['source']].append(e); adjacency[e['target']].append(e)
    docs=[]
    for id,n in nodes.items():
        if n['kind'] in ('SourceFile','Column','PythonFunction','PythonClass','Schema','Repository'): continue
        adjacent=sorted(adjacency[id],key=lambda e:(e['relation'],e['id']))[:24]
        lines=[n['name'],n['kind'],id]
        # Do not include free-text descriptions from source config; identifiers only.
        if n['kind']=='JavaMethod': lines.append(n['properties'].get('owner',''))
        for e in adjacent:
            lines.append(f"{nodes[e['source']]['name']} {e['relation']} {nodes[e['target']]['name']}")
        docs.append({'id':'doc:'+id,'entity_id':id,'kind':n['kind'],'title':n['name'],'text':'\n'.join(lines),'evidence':n['evidence'],'relationship_ids':[e['id'] for e in adjacent]})
    return docs

class BM25:
    def __init__(self,docs):
        self.docs=docs; self.counts=[Counter(tokens(d['text'])) for d in docs]; self.lengths=[sum(c.values()) for c in self.counts]; self.avg=sum(self.lengths)/max(1,len(docs)); self.df=Counter(w for c in self.counts for w in c)
    def search(self,query,k=5):
        q=set(tokens(query)); scores=[]; N=len(self.docs)
        for d,c,length in zip(self.docs,self.counts,self.lengths):
            score=0.0
            for w in q:
                if not c[w]: continue
                idf=math.log(1+(N-self.df[w]+0.5)/(self.df[w]+0.5)); tf=c[w]
                score+=idf*tf*2.2/(tf+1.2*(0.25+0.75*length/max(1,self.avg)))
            # Small deterministic title bonus; no learned reranker.
            score+=0.35*len(q.intersection(tokens(d['title'])))
            if score>0: scores.append((score,d))
        return [{'score':round(s,5),**d} for s,d in sorted(scores,key=lambda x:(-x[0],x[1]['id']))[:k]]


def fuse(lexical, semantic, k=5):
    """Reciprocal rank fusion, not raw score addition."""
    ranks={}; by_id={}
    for ranking in (lexical,semantic):
        seen=set()
        for rank,d in enumerate(ranking,1):
            i=d['entity_id']
            if i in seen: continue
            seen.add(i); by_id[i]=d; ranks[i]=ranks.get(i,0)+1/(60+rank)
    return [{**by_id[i],'rrf_score':ranks[i]} for i in sorted(ranks,key=lambda i:(-ranks[i],i))[:k]]

class Retriever:
    def __init__(self, snapshot, vector=None):
        self.docs=documents(snapshot); self.by_id={d['entity_id']:d for d in self.docs}
        self.lexical=BM25(self.docs); self.vector=vector
    def search(self, query, k=5, mode='hybrid'):
        if mode not in ('lexical','vector','hybrid') or not 1<=k<=50: raise ValueError('Invalid retrieval options')
        lexical=self.lexical.search(query,max(k,20)) if mode!='vector' else []
        semantic=[]
        if mode!='lexical':
            if self.vector is None: raise ValueError('Vector index unavailable; use lexical or build the current index')
            semantic=[{**self.by_id[i], 'vector_score':score} for i,score in self.vector(query,max(k,20)) if i in self.by_id]
        if mode=='lexical': return lexical[:k]
        if mode=='vector': return semantic[:k]
        return fuse(lexical,semantic,k)

    def investigate(self, query, k=10, mode='hybrid', kind=None, context=None):
        """Type filter before lexical ranking; overfetch vector candidates before filtering.
        Preserve original benchmark/index document format; contextual ranking is query-time only.
        """
        docs=[d for d in self.docs if not kind or d['kind']==kind]
        ids={d['entity_id'] for d in docs}
        enriched=[]
        for d in docs:
            ctx=(context or {}).get(d['entity_id'],{})
            text=d['text']+'\n'+ctx.get('description','')+'\n'+' '.join(ctx.get('symbols',[]))
            enriched.append({**d,'text':text})
        lexical=BM25(enriched).search(query,max(k,20)) if mode!='vector' else []
        semantic=[]
        if mode!='lexical':
            if self.vector is None: raise ValueError('Vector index unavailable')
            semantic=[{**self.by_id[i],'vector_score':score} for i,score in self.vector(query,min(100,max(k*5,20))) if i in ids]
        if mode=='lexical': return lexical[:k]
        if mode=='vector': return semantic[:k]
        return fuse(lexical,semantic,k)
