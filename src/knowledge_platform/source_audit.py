"""Check current local source hashes against the imported snapshot (no source disclosure)."""
import hashlib
import json
from pathlib import Path, PurePosixPath
from .contract import require


def audit_sources(g,config_path):
    path=Path(config_path).resolve(); cfg=json.loads(path.read_text())
    require(cfg.get('project_id')==g['project_id'],'Source config project mismatch')
    roots={}
    for item in cfg['repositories']:
        require(item['id'] not in roots,'Duplicate repository mapping')
        roots[item['id']]=(path.parent/item['path']).resolve()
    require(set(roots)==set(g['repository_heads']),'Source config repository IDs differ from snapshot')
    issues=[]; checked=0
    for key,expected in g['source_manifest'].items():
        repo,sep,rel=key.partition('/'); pp=PurePosixPath(rel)
        require(sep and repo in roots and rel and not pp.is_absolute() and '..' not in pp.parts and '\\' not in rel,'Unsafe manifest path')
        root=roots[repo]; candidate=root.joinpath(*pp.parts)
        if not candidate.resolve().is_relative_to(root) or any(root.joinpath(*pp.parts[:i]).is_symlink() for i in range(1,len(pp.parts)+1)):
            issues.append({'path':key,'status':'unsafe_or_symlink'}); continue
        try:
            with candidate.open('rb') as f: raw=f.read(5_000_001)
            if len(raw)>5_000_000:
                issues.append({'path':key,'status':'too_large'}); continue
        except OSError:
            issues.append({'path':key,'status':'missing_or_unreadable'}); continue
        checked+=1
        if hashlib.sha256(raw).hexdigest()!=expected: issues.append({'path':key,'status':'changed'})
    return {'project_id':g['project_id'],'manifest_entries':len(g['source_manifest']),'checked':checked,'matched':checked-sum(i['status']=='changed' for i in issues),'issues':issues,'passed':not issues,'scope':'Checks previously scanned files only; rerun Phase 5 discovery for new files and complete refresh. Hashes do not prove extraction correctness.'}
