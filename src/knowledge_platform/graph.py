"""Bounded, deterministic graph tools over a validated project snapshot.

Neo4j is the persistent source; these functions also work offline for unit testing.
No arbitrary Cypher or LLM input is executed here.
"""
from collections import Counter, defaultdict, deque
import re
from .contract import validate, digest, require, RELATIONS, CONFIDENCE

FLOW = {'READS_FROM':False, 'WRITES_TO':True, 'CALLS':False}

class GraphTools:
    def __init__(self, snapshot):
        self.graph=validate(snapshot)
        self.project=snapshot['project_id']
        self.nodes={n['id']:n for n in snapshot['nodes']}
        self.edges={e['id']:e for e in snapshot['relationships']}
        self.adj=defaultdict(list)
        for e in self.edges.values():
            self.adj[e['source']].append(e)
            if e['source']!=e['target']: self.adj[e['target']].append(e)
    def stats(self):
        return {'project_id':self.project,'snapshot_sha256':digest(self.graph),'nodes':len(self.nodes),'relationships':len(self.edges),'review_items':len(self.graph['unresolved']),'kinds':dict(sorted(Counter(n['kind'] for n in self.nodes.values()).items())), 'relation_counts':dict(sorted(Counter(e['relation'] for e in self.edges.values()).items())), 'confidence_counts':dict(sorted(Counter(e['confidence'] for e in self.edges.values()).items())), 'coverage':self.graph['coverage']}
    def entity(self, entity_id):
        require(entity_id in self.nodes, 'Unknown entity in this project')
        return self.nodes[entity_id]
    def relationship(self, relationship_id):
        require(relationship_id in self.edges, 'Unknown relationship in this project')
        return self.edges[relationship_id]
    def search(self, query='', kind=None, limit=20):
        require(type(limit) is int and 1<=limit<=100, 'limit must be 1..100')
        require(isinstance(query,str) and len(query)<=500, 'Invalid query')
        q=query.casefold().strip(); words=set(re.findall(r'\w+',q))
        ranked=[]
        for n in self.nodes.values():
            if kind and n['kind']!=kind: continue
            title=n['name'].casefold(); ident=n['id'].casefold()
            if not q: score=0
            elif q==ident or q==title: score=100
            elif q in title: score=50
            elif q in ident: score=20
            else: score=len(words.intersection(re.findall(r'\w+',title+' '+ident)))
            if q and not score: continue
            ranked.append((score,n))
        ranked.sort(key=lambda r:(-r[0],r[1]['id']))
        return {'project_id':self.project,'total':len(ranked),'truncated':len(ranked)>limit,'matches':[{'score':s,**n} for s,n in ranked[:limit]]}
    def neighbors(self, entity_id, relation=None, limit=50):
        self.entity(entity_id)
        require(relation is None or relation in RELATIONS,'Unsupported relation')
        require(type(limit) is int and 1<=limit<=200,'limit must be 1..200')
        es=sorted((e for e in self.adj[entity_id] if relation is None or e['relation']==relation),key=lambda e:e['id'])
        return {'project_id':self.project,'entity':self.nodes[entity_id],'total':len(es),'truncated':len(es)>limit,'relationships':es[:limit],'neighbors':[self.nodes[i] for i in sorted({(e['target'] if e['source']==entity_id else e['source']) for e in es[:limit]})]}
    def lineage(self, start, direction='downstream', depth=12, limit=100, confidence=None):
        self.entity(start)
        require(direction in ('upstream','downstream'),'Invalid direction')
        require(type(depth) is int and 0<=depth<=20,'depth must be 0..20')
        require(type(limit) is int and 1<=limit<=1000,'limit must be 1..1000')
        require(confidence is None or confidence in CONFIDENCE,'Invalid confidence')
        adj=defaultdict(list)
        for e in self.edges.values():
            if e['relation'] not in FLOW or (confidence and e['confidence']!=confidence): continue
            a,b=e['source'],e['target']
            if self.nodes[a]['kind']=='Dataset' or self.nodes[b]['kind']=='Dataset': continue
            if not FLOW[e['relation']]: a,b=b,a
            if direction=='upstream': a,b=b,a
            adj[a].append((b,e))
        seen={start:[]}; todo=deque([start])
        # Compute the full bounded reachability set before truncating display results.
        while todo:
            a=todo.popleft()
            if len(seen[a])>=depth: continue
            for b,e in sorted(adj[a],key=lambda item:(item[0],item[1]['id'])):
                if b in seen: continue
                seen[b]=seen[a]+[{'from':a,'to':b,'relationship_id':e['id'],'relation':e['relation'],'confidence':e['confidence'],'evidence':e['evidence']}]
                todo.append(b)
        results=[{'entity_id':i,'kind':self.nodes[i]['kind'],'name':self.nodes[i]['name'],'hops':len(path),'path':path} for i,path in seen.items() if i!=start]
        return {'project_id':self.project,'start':start,'direction':direction,'depth':depth,'confidence_filter':confidence,'total':len(results),'truncated':len(results)>limit,'results':results[:limit], 'semantics':'Potential static data impact: reads/calls reversed, writes forward; upstream reverses flow. Excludes dataset aliases, ownership, FK and execution ordering.'}
    def path(self, start, target, direction='downstream', depth=12):
        self.entity(start); self.entity(target)
        require(direction in ('upstream','downstream'),'Invalid direction')
        require(type(depth) is int and 0<=depth<=20,'depth must be 0..20')
        # Find target even if a broad graph exceeds the user-facing display limit.
        if start==target:
            return {'project_id':self.project,'start':start,'target':target,'direction':direction,'depth':depth,'reachable':True,'path':[],'hops':0}
        # A target-aware BFS avoids losing targets due to the public output limit.
        adj=defaultdict(list)
        for e in self.edges.values():
            if e['relation'] not in FLOW: continue
            a,b=e['source'],e['target']
            if self.nodes[a]['kind']=='Dataset' or self.nodes[b]['kind']=='Dataset': continue
            if not FLOW[e['relation']]: a,b=b,a
            if direction=='upstream': a,b=b,a
            adj[a].append((b,e))
        parent={start:None}; distances={start:0}; todo=deque([start])
        while todo and target not in parent:
            a=todo.popleft()
            if distances[a]>=depth: continue
            for b,e in sorted(adj[a],key=lambda item:(item[0],item[1]['id'])):
                if b not in parent:
                    parent[b]=(a,e); distances[b]=distances[a]+1; todo.append(b)
        steps=[]; cur=target
        if target in parent:
            while cur!=start:
                a,e=parent[cur]; steps.append({'from':a,'to':cur,'relationship_id':e['id'],'relation':e['relation'],'confidence':e['confidence'],'evidence':e['evidence']}); cur=a
            steps.reverse()
        return {'project_id':self.project,'start':start,'target':target,'direction':direction,'depth':depth,'reachable':target in parent,'hops':len(steps) if target in parent else None,'path':steps}
    def review(self, limit=100):
        require(type(limit) is int and 1<=limit<=1000,'limit must be 1..1000')
        rows=self.graph['unresolved']; return {'project_id':self.project,'total':len(rows),'truncated':len(rows)>limit,'items':rows[:limit]}
    def evaluate(self, cases):
        require(isinstance(cases,list) and bool(cases),'Expected nonempty path cases')
        rows=[]
        for c in cases:
            require(type(c.get('reachable')) is bool,'Invalid expected reachability')
            if c['start'] not in self.nodes or c['target'] not in self.nodes:
                rows.append({**c,'passed':False,'reason':'missing entity'}); continue
            actual=self.path(c['start'],c['target'],c.get('direction','downstream'),c.get('depth',12))
            rows.append({**c,'actual':actual['reachable'],'passed':actual['reachable']==c['reachable'],'hops':actual['hops']})
        return {'project_id':self.project,'passed':sum(r['passed'] for r in rows),'total':len(rows),'results':rows,'scope':'Curated reachability checks, not LLM accuracy or extraction completeness'}
