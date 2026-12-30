"""Conservative, domain-independent routes for unambiguous read-only requests."""
import re
from pathlib import PurePosixPath

KINDS={'api routes':'API','apis':'API','api endpoints':'API','databases':'Database','database tables':'Table','tables':'Table','stored procedures':'StoredProcedure','pipelines':'Pipeline','views':'View','python modules':'PythonModule','repositories':'Repository'}

def filename_request(question):
    return is_exact_discovery(question) and bool(re.search(r'(?<![\w.])[\w./-]+\.(?:py|java|sql|ipynb|json)(?![\w.])',question,re.I))

def exact_candidates(question, tools, kind=None):
    q=question.casefold()
    # Only explicit filename discovery; never infer a data-flow relation from a filename.
    files=re.findall(r'(?<![\w.])([\w./-]+\.(?:py|java|sql|ipynb|json))(?![\w.])',q)
    if len(set(files))!=1: return []
    file=files[0]
    repos={r for r in tools.graph['repository_heads'] if re.search(r'(?<![\w.-])'+re.escape(r.casefold())+r'(?![\w.-])',q)}
    requested=re.search(r'\bin (?:the )?([\w.-]+) repository\b',q)
    if requested and requested.group(1) not in {r.casefold() for r in repos}: return []
    if len(repos)>1: return []
    result=[]
    for n in tools.nodes.values():
        if kind and n['kind']!=kind: continue
        if not kind and n['kind'] not in ('PythonModule','SourceFile','Notebook','JavaClass'): continue
        if any((not repos or e['repository'] in repos) and (e['path'].casefold()==file or PurePosixPath(e['path']).name.casefold()==file) for e in n['evidence']): result.append(n)
    # Prefer semantic module/class/Notebook over its file wrapper if untyped.
    if not kind and any(n['kind']!='SourceFile' for n in result): result=[n for n in result if n['kind']!='SourceFile']
    return sorted(result,key=lambda n:n['id'])


def explicit_route(question, tools):
    q=' '.join(question.casefold().strip().rstrip('?.!').split())
    if re.fullmatch(r'(?:show|list|display)(?: me)?(?: all)?(?: the)? unresolved(?: metadata)?(?: extraction)? (?:issues|references|dependencies|review items)',q):
        return {'op':'review'}
    # Only complete inventory forms, not "list tables that read ...".
    for phrase,kind in KINDS.items():
        qualifier=r'(?:the |all |all the )?'
        project=re.escape(tools.project.casefold())
        if re.fullmatch(r'(?:list|show|display)(?: me)? '+qualifier+r'(?:(?:'+project+r') )?'+re.escape(phrase)+r'(?: (?:represented )?in (?:this|the) project)?',q):
            return {'op':'inventory','kind':kind}
    if re.search(r'use exact entity id:\s*project:',q) and is_exact_discovery(question):
        return {'op':'search'}
    if re.match(r'^(?:find|locate|show)(?: me)?\b',q) and not re.search(r'\b(?:reads?|writes?|calls?|depends?|impact|affected|upstream|downstream|path from)\b',q):
        kind='PythonModule' if 'python module' in q else None
        if filename_request(question): return {'op':'search','kind':kind}
    # Unknown component discovery, not named endpoints or dependency traversal.
    if re.match(r'^(?:which|what) python module\b',q) and not re.search(r'\b(?:reads?|writes?|calls?|depends?|impact|affected|upstream|downstream)\b',q):
        return {'op':'search','kind':'PythonModule'}
    return None


def is_exact_discovery(question):
    q=question.casefold().strip()
    return bool(re.match(r'^(?:find|locate|show)(?: me)?\b',q) and not re.search(r'\b(?:reads?|writes?|calls?|depends?|impact|affected|upstream|downstream|path from)\b',q))
