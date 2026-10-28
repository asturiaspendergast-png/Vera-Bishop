"""Generate a self-contained, offline HTML explorer for Codex/evidence relationships."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import ValidationError
from .text import content_digest

MAX_EXPLORER_NODES = 300
MAX_EXPLORER_BYTES = 12_000_000


def _json_for_html(value: Any) -> str:
    """Serialize JSON safely inside a script-data element, including hostile '<' text."""
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def build_graph_payload(
    service: Any,
    *,
    include_private: bool = False,
    include_restricted: bool = False,
    include_content: bool = False,
    max_nodes: int = MAX_EXPLORER_NODES,
) -> dict[str, Any]:
    """Build an export-safe graph; by default only public/local sensitivity is included."""
    allowed = {"public", "local"}
    if include_private:
        allowed.add("private")
    if include_restricted:
        allowed.add("restricted")

    records = service._load_records(order="ASC", max_records=service.max_scan_records)
    records_by_id = {record.memory_id: record for record in records}
    visible = {
        record.memory_id: record for record in records
        if record.sensitivity in allowed
    }
    root_ids: set[str] = set()
    node_kind: dict[str, str] = {}
    artifact_config: dict[str, dict[str, Any]] = {}

    for record in visible.values():
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        codex = metadata.get("codex_artifact")
        evidence_graph = metadata.get("evidence_graph")
        if isinstance(codex, dict) and codex.get("schema_version") == 1:
            root_ids.add(record.memory_id)
            node_kind[record.memory_id] = "artifact"
            artifact_config[record.memory_id] = codex
        elif isinstance(evidence_graph, dict) and evidence_graph.get("schema_version") == 1 and evidence_graph.get("node_type") == "claim":
            root_ids.add(record.memory_id)
            node_kind[record.memory_id] = "claim"

    with service.db.connect() as connection:
        links = [dict(row) for row in connection.execute(
            "SELECT memory_id, related_id, relation, reason, created_at FROM memory_links ORDER BY created_at, memory_id, related_id, relation"
        ).fetchall()]

    # Bring in evidence endpoints connected to a claim/artifact, but never pull
    # private/restricted endpoints through an otherwise-public edge.
    node_ids = set(root_ids)
    edge_candidates: list[dict[str, Any]] = []
    for link in links:
        left, right = link["memory_id"], link["related_id"]
        if left not in visible or right not in visible:
            continue
        if left in root_ids or right in root_ids:
            node_ids.add(left)
            node_ids.add(right)
            edge_candidates.append(link)

    # Enforce a bounded, deterministic export size. Root documents get priority;
    # evidence endpoints are added in stable order after them.
    roots_ordered = sorted(root_ids, key=lambda key: (visible[key].created_at, key))
    others_ordered = sorted(node_ids - root_ids, key=lambda key: (visible[key].created_at, key))
    chosen = set(roots_ordered[:max_nodes])
    remaining = max(0, max_nodes - len(chosen))
    chosen.update(others_ordered[:remaining])
    omitted_nodes = max(0, len(node_ids) - len(chosen))

    nodes: list[dict[str, Any]] = []
    for memory_id in sorted(chosen, key=lambda key: (visible[key].created_at, key)):
        record = visible[memory_id]
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        codex = metadata.get("codex_artifact") if isinstance(metadata.get("codex_artifact"), dict) else None
        claim = metadata.get("evidence_graph") if isinstance(metadata.get("evidence_graph"), dict) else None
        category = node_kind.get(memory_id, "evidence")
        if codex:
            label = str(codex.get("title") or "Untitled artifact")[:96]
            subtype = str(codex.get("artifact_type") or "artifact")
            status = str(codex.get("status") or "unknown")
        elif claim and claim.get("node_type") == "claim":
            label = (record.content[:72].replace("\n", " ") + ("…" if len(record.content) > 72 else "")) if include_content else f"Claim {memory_id[:8]}"
            subtype = "claim"
            status = str(claim.get("status") or "unresolved")
        else:
            label = f"Evidence {memory_id[:8]}"
            subtype = record.kind
            status = "record"
        node = {
            "id": memory_id,
            "label": label,
            "category": category,
            "subtype": subtype,
            "status": status,
            "scope": record.scope,
            "sensitivity": record.sensitivity,
            "source": record.source,
            "verification": record.verification,
            "confidence": record.confidence,
            "revision": record.revision,
            "created_at": record.created_at,
            "content_hash": record.content_hash,
            "tags": record.tags,
        }
        if include_content:
            node["content"] = record.content
        nodes.append(node)

    edges = []
    seen_edges: set[tuple[str, str, str]] = set()
    chosen_ids = {node["id"] for node in nodes}
    for link in edge_candidates:
        left, right, relation = link["memory_id"], link["related_id"], link["relation"]
        if left not in chosen_ids or right not in chosen_ids:
            continue
        key = (left, right, relation)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        edge = {"source": left, "target": right, "relation": relation, "created_at": link["created_at"]}
        if include_content:
            edge["reason"] = link["reason"]
        edges.append(edge)

    return {
        "schema_version": 1,
        "generated_by": "Vera Bishop Codex Möbius 0.3.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "offline": True,
        "content_included": bool(include_content),
        "sensitivity_included": sorted(allowed),
        "node_count": len(nodes),
        "edge_count": len(edges),
        "omitted_node_count": omitted_nodes,
        "nodes": nodes,
        "edges": edges,
        "integrity": {"payload_sha256": content_digest(_json_for_html({"nodes": nodes, "edges": edges}))},
    }


_HTML_TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; font-src 'none'; form-action 'none'; base-uri 'none'">
<title>Vera Bishop Codex — Offline Explorer</title>
<style>
:root{color-scheme:dark;--bg:#0d111b;--panel:#171d2b;--panel2:#20283a;--ink:#f1e9d5;--muted:#a7b0c2;--gold:#d9b66f;--cyan:#69c7d6;--rose:#da8199;--line:#354157;--green:#8fc9a2}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at top,#1b2435,var(--bg) 60%);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}header{padding:22px clamp(16px,3vw,38px);border-bottom:1px solid var(--line);background:#101725dd}h1{font-size:clamp(22px,3vw,34px);margin:0 0 6px;letter-spacing:.02em}header p{color:var(--muted);margin:0;max-width:900px}.brand{color:var(--gold);font-weight:750;letter-spacing:.18em;text-transform:uppercase;font-size:11px}.controls{display:flex;gap:10px;flex-wrap:wrap;padding:14px clamp(16px,3vw,38px);align-items:center;border-bottom:1px solid var(--line)}input,select,button{background:var(--panel);color:var(--ink);border:1px solid #46536d;border-radius:8px;padding:9px 11px;font:inherit}input{min-width:240px;flex:1}button{cursor:pointer}button:hover{border-color:var(--gold)}.stats{color:var(--muted);font-size:12px}.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(240px,330px);gap:14px;padding:14px clamp(12px,2vw,24px)}.graph-panel,.detail-panel{min-width:0;border:1px solid var(--line);border-radius:13px;background:#121927e8;overflow:hidden}.panel-heading{padding:12px 14px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:8px;align-items:center}.panel-heading strong{font-size:13px}.legend{display:flex;gap:12px;flex-wrap:wrap;color:var(--muted);font-size:11px}.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:4px}.svg-wrap{width:100%;overflow:auto}svg{display:block;min-width:720px;width:100%;height:auto;min-height:640px}.edge{stroke:var(--line);stroke-width:1.8;opacity:.8}.edge.supports{stroke:var(--green)}.edge.contradicts{stroke:var(--rose);stroke-dasharray:5 4}.edge.derived_from{stroke:var(--gold)}.edge.related_to{stroke:var(--cyan);opacity:.55}.edge-label{fill:var(--muted);font-size:10px}.node{cursor:pointer;outline:none}.node rect{stroke-width:1.5;rx:9}.node.artifact rect{fill:#222a3a;stroke:var(--gold)}.node.claim rect{fill:#302431;stroke:var(--rose)}.node.evidence rect{fill:#1e3037;stroke:var(--cyan)}.node.selected rect{stroke:#fff;stroke-width:3}.node text{fill:var(--ink);font-size:11px;pointer-events:none}.node .sub{fill:var(--muted);font-size:9px}.detail-content{padding:15px}.detail-content h2{font-size:18px;line-height:1.3;margin:0 0 8px;overflow-wrap:anywhere}.detail-content p{color:var(--muted);margin:7px 0;overflow-wrap:anywhere}.kv{display:grid;grid-template-columns:92px minmax(0,1fr);gap:6px 9px;margin-top:14px;font-size:12px}.kv div:nth-child(odd){color:var(--muted)}.kv div:nth-child(even){overflow-wrap:anywhere}.content-box{white-space:pre-wrap;overflow-wrap:anywhere;background:#0d1320;border:1px solid var(--line);padding:10px;border-radius:8px;max-height:280px;overflow:auto;font-size:12px}.footer{padding:8px 18px 24px;color:var(--muted);font-size:11px}.empty{color:var(--muted);padding:25px}.warning{color:var(--gold)}@media(max-width:900px){.layout{grid-template-columns:1fr}.detail-panel{min-height:230px}.layout{padding:10px}.controls{padding:10px}}
</style></head><body>
<header><div class="brand">Vera Bishop · Codex Möbius</div><h1>Knowledge & Evidence Explorer</h1><p>Offline relationship map. Lines show recorded relationships, not automatic proof. Contradictions are preserved. Nothing in this page connects to a server or executes artifact content.</p></header>
<div class="controls"><input id="search" type="search" placeholder="Filter by label, type, ID, tag…" aria-label="Filter graph nodes"><select id="category" aria-label="Filter node category"><option value="all">All node categories</option><option value="artifact">Codex artifacts</option><option value="claim">Evidence claims</option><option value="evidence">Evidence records</option></select><button id="reset" type="button">Reset view</button><span class="stats" id="stats"></span></div>
<div class="layout"><section class="graph-panel"><div class="panel-heading"><strong>Relationship topology</strong><div class="legend"><span><i class="dot" style="background:var(--gold)"></i>Artifact</span><span><i class="dot" style="background:var(--rose)"></i>Claim</span><span><i class="dot" style="background:var(--cyan)"></i>Evidence</span></div></div><div class="svg-wrap"><svg id="graph" viewBox="0 0 1100 700" role="img" aria-label="Interactive graph of Codex artifacts, claims, and evidence"></svg></div></section><aside class="detail-panel"><div class="panel-heading"><strong>Selected record</strong><span class="stats" id="selected-id">None</span></div><div class="detail-content" id="details"><div class="empty">Select a node in the graph to inspect its metadata and relationships.</div></div></aside></div>
<div class="footer"><div id="integrity"></div><p>Made for local exploration. Content text is omitted unless the exporter was explicitly invoked with its content-inclusion option. Restricted/private records are filtered at export time according to the selected options.</p></div>
<script id="graph-data" type="application/json">__GRAPH_JSON__</script>
<script>
(()=>{'use strict';
const data=JSON.parse(document.getElementById('graph-data').textContent);
const svg=document.getElementById('graph'), search=document.getElementById('search'), category=document.getElementById('category'), details=document.getElementById('details');
const stats=document.getElementById('stats'), selectedId=document.getElementById('selected-id');
const NS='http://www.w3.org/2000/svg'; let selected=null; let positions={};
const nodeMap=new Map(data.nodes.map(n=>[n.id,n]));
const escText=v=>String(v??'');
function el(tag,attrs={},parent=svg){const n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));parent.appendChild(n);return n;}
function htmlNode(tag,text,cls){const n=document.createElement(tag);if(cls)n.className=cls;n.textContent=escText(text);return n;}
function isVisible(n){const q=search.value.trim().toLocaleLowerCase();const c=category.value;if(c!=='all'&&n.category!==c)return false;if(!q)return true;return [n.label,n.id,n.subtype,n.status,n.scope,...(n.tags||[])].join(' ').toLocaleLowerCase().includes(q);}
function showDetails(n){selected=n.id;selectedId.textContent=n.id.slice(0,12);details.replaceChildren();details.appendChild(htmlNode('h2',n.label));details.appendChild(htmlNode('p',n.category.toUpperCase()+' · '+n.subtype));const kv=document.createElement('div');kv.className='kv';const fields=[['ID',n.id],['Status',n.status],['Scope',n.scope],['Source',n.source],['Sensitivity',n.sensitivity],['Verification',n.verification],['Confidence',Number(n.confidence).toFixed(3)],['Revision',n.revision],['Created',n.created_at],['SHA-256',n.content_hash]];for(const [k,v]of fields){kv.appendChild(htmlNode('div',k));kv.appendChild(htmlNode('div',v));}details.appendChild(kv);if(n.tags?.length){details.appendChild(htmlNode('p','Tags: '+n.tags.join(', ')));}const connected=data.edges.filter(e=>e.source===n.id||e.target===n.id);details.appendChild(htmlNode('p',connected.length+' relationship(s) in exported graph.'));for(const e of connected.slice(0,30)){const other=nodeMap.get(e.source===n.id?e.target:e.source);details.appendChild(htmlNode('p',e.relation+' → '+(other?other.label:e.target)));if(data.content_included&&e.reason)details.appendChild(htmlNode('p','Reason: '+e.reason));}if(data.content_included&&n.content!==undefined){details.appendChild(htmlNode('h3','Stored text'));const pre=document.createElement('pre');pre.className='content-box';pre.textContent=n.content;details.appendChild(pre);} }
function render(){svg.replaceChildren();const visible=data.nodes.filter(isVisible);const visibleIds=new Set(visible.map(n=>n.id));const filteredEdges=data.edges.filter(e=>visibleIds.has(e.source)&&visibleIds.has(e.target));const counts={artifact:0,claim:0,evidence:0};for(const n of visible)counts[n.category]=(counts[n.category]||0)+1;const height=Math.max(700,Math.max(counts.artifact,counts.claim,counts.evidence)*92+80);svg.setAttribute('viewBox',`0 0 1100 ${height}`);svg.style.minHeight=Math.min(height,1800)+'px';positions={};const cols={artifact:190,claim:550,evidence:910};const grouped={artifact:[],claim:[],evidence:[]};for(const n of visible)(grouped[n.category]||(grouped.evidence=[])).push(n);for(const [kind,items]of Object.entries(grouped)){items.forEach((n,i)=>{positions[n.id]={x:cols[kind]||900,y:48+i*88};});}
for(const e of filteredEdges){const a=positions[e.source],b=positions[e.target];if(!a||!b)continue;el('line',{x1:a.x+74,y1:a.y+25,x2:b.x-74,y2:b.y+25,class:'edge '+e.relation});const tx=(a.x+b.x)/2,ty=(a.y+b.y)/2-5;const label=el('text',{x:tx,y:ty,'text-anchor':'middle',class:'edge-label'});label.textContent=e.relation.replaceAll('_',' ');}
for(const n of visible){const p=positions[n.id];const g=el('g',{transform:`translate(${p.x-74},${p.y})`,class:'node '+n.category+(selected===n.id?' selected':''),tabindex:0,role:'button','aria-label':n.label});el('rect',{width:148,height:50,rx:9},g);const t=el('text',{x:10,y:19},g);t.textContent=n.label.length>23?n.label.slice(0,22)+'…':n.label;const sub=el('text',{x:10,y:36,class:'sub'},g);sub.textContent=n.subtype+' · '+n.status;g.addEventListener('click',()=>{showDetails(n);render();});g.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();showDetails(n);render();}});}
stats.textContent=`${visible.length}/${data.nodes.length} nodes · ${filteredEdges.length}/${data.edges.length} edges`+(data.omitted_node_count?` · ${data.omitted_node_count} omitted by export cap`:'');if(!visible.length){const text=el('text',{x:550,y:100,'text-anchor':'middle',fill:'#a7b0c2'});text.textContent='No nodes match these filters.';}if(selected&&!visibleIds.has(selected)){selected=null;selectedId.textContent='None';details.replaceChildren(htmlNode('p','Selected node is filtered out.','empty'));}}
search.addEventListener('input',render);category.addEventListener('change',render);document.getElementById('reset').addEventListener('click',()=>{search.value='';category.value='all';render();});document.getElementById('integrity').textContent='Payload SHA-256: '+data.integrity.payload_sha256+' · '+data.node_count+' nodes / '+data.edge_count+' edges exported · Offline: '+data.offline;
render();
})();
</script></body></html>'''


def export_explorer(
    service: Any,
    destination: str | Path,
    *,
    include_private: bool = False,
    include_restricted: bool = False,
    include_content: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    path = Path(destination).expanduser().resolve()
    if path.suffix.casefold() not in {".html", ".htm"}:
        raise ValidationError("Explorer destination must end in .html or .htm.")
    if path == service.db.db_path.resolve():
        raise ValidationError("Explorer output cannot overwrite the Codex SQLite database.")
    if path.exists() and not overwrite:
        raise ValidationError("Explorer destination already exists; pass --overwrite to replace it.")
    graph = build_graph_payload(
        service,
        include_private=include_private,
        include_restricted=include_restricted,
        include_content=include_content,
    )
    document = _HTML_TEMPLATE.replace("__GRAPH_JSON__", _json_for_html(graph))
    raw = document.encode("utf-8")
    if len(raw) > MAX_EXPLORER_BYTES:
        raise ValidationError(f"Explorer output exceeds {MAX_EXPLORER_BYTES} bytes; reduce included content or graph size.")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    try:
        temp.write_bytes(raw)
        os.replace(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return {
        "exported": True,
        "destination": str(path),
        "bytes_written": len(raw),
        "node_count": graph["node_count"],
        "edge_count": graph["edge_count"],
        "omitted_node_count": graph["omitted_node_count"],
        "content_included": include_content,
        "sensitivity_included": graph["sensitivity_included"],
        "offline": True,
        "payload_sha256": graph["integrity"]["payload_sha256"],
        "privacy_note": "Private/restricted nodes are excluded unless explicitly included. Content and link rationales are omitted unless explicitly requested.",
    }
