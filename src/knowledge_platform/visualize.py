"""Self-contained, offline SVG path viewer. Source identifiers are untrusted text."""
import html
from pathlib import Path
from .contract import require


def export_path(tools, result, destination):
    require(result['reachable'],'Cannot visualize an unreachable path')
    ids=[result['start']]+[step['to'] for step in result['path']]
    width=960; height=100+110*len(ids)
    esc=lambda x:html.escape(str(x),quote=True)
    chunks=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Dependency path">', '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8Z" fill="#536d85"/></marker></defs>']
    colors={'Table':'#e1eef6','View':'#dceee7','StoredProcedure':'#fff0d7','Pipeline':'#e4e7fb','JavaMethod':'#eee4fa','API':'#dbefe0','PythonFunction':'#eee4fa'}
    for i,nid in enumerate(ids):
        n=tools.entity(nid); y=24+i*110
        chunks.append(f'<rect x="80" y="{y}" width="800" height="66" rx="9" fill="{colors.get(n["kind"],"#eef1f5")}" stroke="#71849a"/>')
        props=n['properties']; name=n['name']; context=n['kind']
        if props.get('schema'): name=props['schema']+'.'+name; context+=' · '+props.get('database','')+' · '+props.get('engine','')
        elif props.get('owner'): name=props['owner'].rsplit('.',1)[-1]+'.'+name
        elif n['kind']=='Activity': context+=' · '+nid.rsplit(':',2)[-2]
        name=name if len(name)<=90 else name[:87]+'...'
        chunks.append(f'<text x="105" y="{y+26}" font-size="17" font-weight="bold">{esc(name)}</text><text x="105" y="{y+47}" font-size="13">{esc(context)}</text>')
        if i<len(result['path']):
            s=result['path'][i]
            chunks.append(f'<path d="M480 {y+66} V{y+105}" stroke="#536d85" stroke-width="2" marker-end="url(#arrow)"/><text x="500" y="{y+90}" font-size="12">{esc(s["relation"])} · {esc(s["confidence"])}</text>')
    chunks.append('</svg>')
    refs=[]
    for i,s in enumerate(result['path'],1):
        e=tools.relationship(s['relationship_id'])
        refs.append(f'<section><h3>{i}. {esc(e["relation"])} — {esc(e["confidence"])}</h3><p>Stored direction: <code>{esc(e["source"])}</code> → <code>{esc(e["target"])}</code></p><ul>')
        for ev in e['evidence']:
            refs.append(f'<li>{esc(ev["repository"])}/{esc(ev["path"])}:{ev["line_start"]}–{ev["line_end"]} · {esc(ev["method"])} · SHA-256 <code>{esc(ev["file_sha256"])}</code></li>')
        refs.append('</ul></section>')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>Enterprise dependency path</title><style>body{font:15px system-ui;color:#192f45;background:#f8fafc;margin:0}main{max-width:1000px;margin:auto;padding:28px}svg{width:100%;max-width:960px;background:white;border:1px solid #dbe3eb;border-radius:12px}section{background:white;padding:12px 20px;margin:12px 0;border:1px solid #dbe3eb;border-radius:8px}code{overflow-wrap:anywhere}li{margin:8px 0}h1{margin-bottom:6px}p{line-height:1.55}</style><main>'''
    page+=f'<h1>Enterprise dependency path</h1><p>Project: <strong>{esc(tools.project)}</strong> · {esc(result.get("direction","downstream"))} · {len(result["path"])} hops</p><p>Potential static data flow, not proof of runtime execution or breakage. Arrows follow traversal direction; evidence below shows original stored direction.</p>'+''.join(chunks)+'<h2>Source evidence</h2>'+''.join(refs)+'</main></html>'
    out=Path(destination); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(page,encoding='utf-8')
    return out
