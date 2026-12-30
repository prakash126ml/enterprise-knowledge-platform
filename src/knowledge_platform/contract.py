"""Validate Phase 5 v2 snapshots before opening any database transaction."""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

RELATIONS = frozenset({'CONTAINS','READS_FROM','WRITES_TO','CALLS','EXECUTES','DEPENDS_ON','USES','CONNECTS_TO','EXPOSES','REFERENCES'})
CONFIDENCE = frozenset({'DECLARED','INFERRED','OBSERVED'})
MAX_BYTES = 64 * 1024 * 1024
MAX_NODES = 20_000
MAX_EDGES = 100_000

class ContractError(ValueError): pass


def require(condition, message):
    if not condition:
        raise ContractError(message)


def project_id(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', value), 'Invalid project ID')
    return value


def string(value):
    return isinstance(value, str) and bool(value.strip())


def sha(value):
    return isinstance(value, str) and bool(re.fullmatch('[0-9a-f]{64}', value))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def edge_id(source, relation, target, confidence):
    # Match Phase 5 v2 exactly, including its json.dumps default separators.
    return 'edge:' + hashlib.sha256(json.dumps((source, relation, target, confidence)).encode()).hexdigest()


def validate(g, expected_project=None):
    require(isinstance(g, dict) and g.get('schema_version') == '2.0', 'Expected Phase 5 schema version 2.0')
    p = project_id(g.get('project_id'))
    require(expected_project is None or p == expected_project, 'Snapshot project does not match requested project')
    require(set(g) == {'schema_version','project_id','nodes','relationships','unresolved','source_manifest','repository_heads','coverage'}, 'Unexpected or missing snapshot fields')
    nodes, edges = g['nodes'], g['relationships']
    require(isinstance(nodes,list) and 0 < len(nodes) <= MAX_NODES, 'Node count outside supported bounds')
    require(isinstance(edges,list) and len(edges) <= MAX_EDGES, 'Relationship count outside supported bounds')
    manifest, heads = g['source_manifest'], g['repository_heads']
    require(isinstance(manifest,dict) and all(string(k) and sha(v) for k,v in manifest.items()), 'Invalid source manifest')
    require(isinstance(heads,dict) and all(string(k) and (v is None or (isinstance(v,str) and re.fullmatch(r'[0-9a-f]{40,64}',v))) for k,v in heads.items()), 'Invalid repository heads')
    require(isinstance(g['coverage'],dict) and isinstance(g['unresolved'],list), 'Invalid coverage or review list')
    def evidence(ev):
        require(isinstance(ev,dict), 'Invalid evidence')
        repo, path = ev.get('repository'), ev.get('path')
        require(string(repo) and repo in heads and string(path), 'Invalid evidence location')
        pp = PurePosixPath(path)
        require(not pp.is_absolute() and '..' not in pp.parts and '\\' not in path, 'Unsafe evidence path')
        require(manifest.get(repo+'/'+path) == ev.get('file_sha256') and sha(ev.get('file_sha256')), 'Evidence checksum does not match manifest')
        start,end = ev.get('line_start'),ev.get('line_end')
        require(type(start) is int and type(end) is int and 1 <= start <= end, 'Invalid evidence line range')
        cell=ev.get('cell')
        require(cell is None or (type(cell) is int and cell >= 0), 'Invalid notebook cell')
        require(ev.get('git_head') == heads[repo] and string(ev.get('method')), 'Invalid evidence provenance')
    ids=set()
    for n in nodes:
        require(isinstance(n,dict) and set(n)=={'id','kind','name','properties','evidence'}, 'Invalid node shape')
        nid=n['id']
        require(string(nid) and nid.startswith(f'project:{p}:') and len(nid)<=4096 and nid not in ids, 'Duplicate, foreign or invalid node ID')
        require(string(n['kind']) and string(n['name']) and isinstance(n['properties'],dict) and isinstance(n['evidence'],list), 'Invalid node fields')
        ids.add(nid)
        for ev in n['evidence']: evidence(ev)
    eids=set()
    for e in edges:
        require(isinstance(e,dict) and set(e)=={'id','source','target','relation','confidence','evidence'}, 'Invalid relationship shape')
        require(string(e['source']) and string(e['target']) and e['source'] in ids and e['target'] in ids, 'Dangling or foreign endpoint')
        require(string(e['relation']) and e['relation'] in RELATIONS and string(e['confidence']) and e['confidence'] in CONFIDENCE, 'Unsupported relationship type or confidence')
        require(e['id']==edge_id(e['source'],e['relation'],e['target'],e['confidence']) and e['id'] not in eids, 'Duplicate or invalid relationship ID')
        eids.add(e['id'])
        require(isinstance(e['evidence'],list) and bool(e['evidence']), 'Relationship evidence required')
        for ev in e['evidence']: evidence(ev)
    for item in g['unresolved']:
        require(isinstance(item,dict) and string(item.get('code')) and isinstance(item.get('detail'),str), 'Invalid review item')
        if item.get('evidence') is not None: evidence(item['evidence'])
    require(len(canonical(g).encode()) <= MAX_BYTES, 'Snapshot exceeds size limit')
    return g


def digest(g):
    normalized = {**g, 'nodes':sorted(g['nodes'],key=lambda n:n['id']), 'relationships':sorted(g['relationships'],key=lambda e:e['id'])}
    return hashlib.sha256(canonical(normalized).encode()).hexdigest()


def read_snapshot(path, expected_project=None):
    with Path(path).open('rb') as f:
        data=f.read(MAX_BYTES+1)
    require(len(data)<=MAX_BYTES, 'Snapshot exceeds size limit')
    return validate(json.loads(data), expected_project)
