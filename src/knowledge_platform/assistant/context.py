"""Opt-in, hash-verified Python documentation; never execute repository code."""
import ast
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from ..contract import require


def source_context(snapshot, config_path):
    if config_path is None:
        return {}, {'enabled': False, 'verified': 0, 'skipped': 0}
    path = Path(config_path).resolve()
    cfg = json.loads(path.read_text())
    require(cfg['project_id'] == snapshot['project_id'], 'Source configuration project mismatch')
    roots = {r['id']: (path.parent / r['path']).resolve() for r in cfg['repositories']}
    require(len(roots)==len(cfg['repositories']) and set(roots)==set(snapshot['repository_heads']), 'Source repository mapping mismatch')
    out = {}; skipped = 0; read_bytes = 0
    modules = sorted((n for n in snapshot['nodes'] if n['kind']=='PythonModule'), key=lambda n:n['id'])
    for n in modules:
        for ev in n['evidence'][:1]:
            rel=PurePosixPath(ev['path']); root=roots[ev['repository']]
            try:
                if len(out)>=500 or read_bytes>=10_000_000 or rel.suffix!='.py' or any(part.startswith('.') or re.search(r'(?i)(secret|credential|password|token|private_key)',part) for part in rel.parts):
                    raise ValueError('Excluded source')
                target=root.joinpath(*rel.parts)
                if not target.resolve().is_relative_to(root) or any(root.joinpath(*rel.parts[:i]).is_symlink() for i in range(1,len(rel.parts)+1)) or not target.is_file():
                    raise ValueError('Unsafe source')
                with target.open('rb') as f: raw=f.read(200_001)
                read_bytes+=len(raw)
                if len(raw)>200_000 or hashlib.sha256(raw).hexdigest()!=ev['file_sha256']:
                    raise ValueError('Stale or oversized source')
                tree=ast.parse(raw)
                doc=' '.join((ast.get_docstring(tree) or '').split())[:500]
                # Best-effort suppression, not a secret scanner. Opt-in required.
                if re.search(r'(?i)(password|api[_ -]?key|secret|credential|bearer|://|sk-)',doc): doc=''
                names=sorted({x.name for x in ast.walk(tree) if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))})[:40]
                out[n['id']]={'description':doc,'symbols':names,'evidence':ev}
            except (OSError,ValueError,SyntaxError,UnicodeError,RecursionError): skipped+=1
    return out, {'enabled':True,'verified':len(out),'skipped':skipped,'scope':'Hash-verified Python module docstrings and declared symbols; no arbitrary code execution.'}


def config_map(paths):
    result={}
    for p in paths or []:
        path=Path(p).resolve(); cfg=json.loads(path.read_text()); key=cfg['project_id']
        require(key not in result,'Duplicate source configuration'); result[key]=path
    return result


def documented_match(question, context):
    """Unique strong match of positive module discovery terms to verified documentation.
    Return an evidence candidate, not a proof of runtime behavior or semantic entailment.
    """
    q=question.casefold().strip()
    if not re.match(r'^(which|what) python module\b',q) or re.search(r'\b(not|never|without|except|if|could|might|vs|versus|reads?|writes?|calls?|depends?|impact|affected|upstream|downstream)\b',q): return None
    def terms(text):
        out=set()
        for w in re.findall(r'[a-z][a-z0-9]+',text.casefold()):
            if w in {'which','what','python','module','the','a','an','of','to','for','is','does','do','in','on','and','this','that'}: continue
            for suffix in ('ations','ation','ates','ating','ed','s'):
                if w.endswith(suffix) and len(w)-len(suffix)>=4:
                    w=w[:-len(suffix)]; break
            out.add(w)
        return out
    wanted=terms(q)
    if len(wanted)<2: return None
    matches=[]
    for id,c in context.items():
        desc=terms(c['description']); symbols=terms(' '.join(c['symbols']))
        if len(wanted&desc)>=1 and wanted <= desc|symbols: matches.append(id)
    return matches[0] if len(matches)==1 else None
