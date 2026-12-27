"""
v3J report sections: architecture diagram, component table, trade-off matrix and quality profile.

Called by report.py when a run folder has the v3J files; every number is read from the program's
files (05c, 05d, 06c), never recomputed from Claude's text. Inline SVG only, so the report stays offline.
"""

from __future__ import annotations

import math
from html import escape

import quality

KIND_ORDER = ["api", "core", "extension", "integration", "infrastructure", "tooling", "other"]
SHORT = {"functional_suitability": "Func", "performance_efficiency": "Perf", "compatibility": "Compat",
         "interaction_capability": "Interact", "reliability": "Rel", "security": "Sec", "maintainability": "Maint",
         "flexibility": "Flex", "safety": "Safety"}
MAX_EDGES_DRAWN = 40


def e(x) -> str:
    return escape("" if x is None else str(x))


def lab(s) -> str:
    return (s or "—").replace("_", " ")


def ev_list(ev) -> str:
    if not ev:
        return ""
    parts = []
    for x in ev if isinstance(ev, list) else []:
        if isinstance(x, dict):
            ref = " ".join(f"<code>{e(v)}</code>" for v in (x.get("file"), x.get("commit")) if v)
            parts.append(f"{ref} {e(x.get('note') or '')}".strip())
    return "<br>".join(parts)


def _clip(x0, y0, x1, y1, w, h):
    """Point where the line from the box centre (x0, y0) towards (x1, y1) leaves a w x h box."""
    dx, dy = x1 - x0, y1 - y0
    if dx == 0 and dy == 0:
        return x0, y0
    t = min((w / 2) / abs(dx) if dx else math.inf, (h / 2) / abs(dy) if dy else math.inf)
    return x0 + dx * t, y0 + dy * t


def diagram(graph: dict, hotspots: list[dict], w: int = 860) -> str:
    comps = graph.get("components") or []
    if not comps:
        return "<p class='muted'>No components.</p>"
    hot = {h["component"]: h for h in hotspots}
    rows, per_row = [], 5
    for kind in KIND_ORDER:
        members = [c for c in comps if (c.get("kind") if c.get("kind") in KIND_ORDER else "other") == kind]
        for i in range(0, len(members), per_row):
            rows.append(members[i:i + per_row])
    bw, gap_y = 150, 64
    max_lines = max((c.get("lines") or 1) for c in comps)
    pos = {}
    y = 20
    for row in rows:
        heights = [40 + 36 * math.sqrt((c.get("lines") or 1) / max_lines) for c in row]
        rh = max(heights)
        slot = w / len(row)
        for c, hgt in zip(row, heights):
            cx = slot * (row.index(c) + 0.5)
            pos[c["id"]] = (cx, y + rh / 2, bw, hgt)
        y += rh + gap_y
    height = y - gap_y + 50
    cyc_nodes = [set(c["components"]) for c in graph.get("cycles") or []]
    out = [f'<svg viewBox="0 0 {w} {height:.0f}" class="chart arch" role="img">',
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
           '<path d="M0 0 L10 5 L0 10 z" class="arrowhead"/></marker>'
           '<marker id="arrc" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
           '<path d="M0 0 L10 5 L0 10 z" class="arrowhead-cyc"/></marker></defs>']
    deps = [d for d in graph.get("dependencies") or [] if d["from"] in pos and d["to"] in pos][:MAX_EDGES_DRAWN]
    vmax = max((d["import_count"] for d in deps), default=1)
    pairs = {(d["from"], d["to"]) for d in deps}
    for d in deps:
        (x0, y0, w0, h0), (x1, y1, w1, h1) = pos[d["from"]], pos[d["to"]]
        sx, sy = _clip(x0, y0, x1, y1, w0, h0)
        tx, ty = _clip(x1, y1, x0, y0, w1, h1)
        if (d["to"], d["from"]) in pairs:  # mutual imports: draw the two arrows side by side, not on top of each other
            ln = math.hypot(tx - sx, ty - sy) or 1
            ox, oy = -(ty - sy) / ln * 4, (tx - sx) / ln * 4
            sx, sy, tx, ty = sx + ox, sy + oy, tx + ox, ty + oy
        in_cycle = any(d["from"] in c and d["to"] in c for c in cyc_nodes)
        sw = 0.8 + 3.2 * math.sqrt(d["import_count"] / vmax)
        cls, mk = ("edge-cyc", "arrc") if in_cycle else ("edge", "arr")
        out.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" class="{cls}" stroke-width="{sw:.1f}" '
                   f'marker-end="url(#{mk})"><title>{e(d["from"])} imports {e(d["to"])}: {d["import_count"]} import lines'
                   f'{"" if d.get("declared") is None else (", declared in the build" if d["declared"] else ", not declared in the build")}'
                   f'</title></line>')
    for c in graph.get("hidden_coupling") or []:
        a, b = c["components"]
        if a in pos and b in pos:
            (x0, y0, w0, h0), (x1, y1, w1, h1) = pos[a], pos[b]
            sx, sy = _clip(x0, y0, x1, y1, w0, h0)
            tx, ty = _clip(x1, y1, x0, y0, w1, h1)
            out.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" class="edge-hidden">'
                       f'<title>{e(a)} and {e(b)} changed together in {c["shared_commits"]} window commits '
                       f'(confidence {c["confidence"]}) with no import dependency</title></line>')
    for c in comps:
        if c["id"] not in pos:
            continue
        cx, cy, bw_, bh_ = pos[c["id"]]
        h = hot.get(c["id"], {}).get("window", {})
        bal = h.get("balance", 0.0) if (h.get("debt", 0) + h.get("credit", 0)) else None
        cls = "box-none" if bal is None else ("box-debt" if bal <= -0.2 else "box-credit" if bal >= 0.2 else "box-mixed")
        name = c.get("name") or c["id"]
        short = name if len(name) <= 20 else name[:19] + "…"
        tip = (f"{c['id']} {name} ({lab(c.get('kind'))}): {c.get('files')} files, {c.get('lines')} lines, "
               f"{c.get('window_commits')} window commits" + ("" if bal is None else
               f"; item weight debt {h.get('debt')}, credit {h.get('credit')}, balance {bal}"))
        out.append(f'<g><title>{e(tip)}</title><rect x="{cx - bw_ / 2:.1f}" y="{cy - bh_ / 2:.1f}" width="{bw_}" '
                   f'height="{bh_:.1f}" rx="6" class="{cls}"/>'
                   f'<text x="{cx:.1f}" y="{cy - 3:.1f}" text-anchor="middle" class="box-t">{e(c["id"])} {e(short)}</text>'
                   f'<text x="{cx:.1f}" y="{cy + 13:.1f}" text-anchor="middle" class="box-s">{c.get("files")} files · '
                   f'{e(lab(c.get("kind")))}</text></g>')
    ly = height - 18
    legend = [("box-debt", "mostly debt"), ("box-credit", "mostly credit"), ("box-mixed", "mixed"), ("box-none", "no items")]
    x = 10
    for cls, t in legend:
        out.append(f'<rect x="{x}" y="{ly - 10}" width="14" height="12" rx="2" class="{cls}"/>'
                   f'<text x="{x + 19}" y="{ly}" class="lab">{t}</text>')
        x += 30 + len(t) * 7
    out.append(f'<line x1="{x}" y1="{ly - 4}" x2="{x + 26}" y2="{ly - 4}" class="edge-cyc" stroke-width="2"/>'
               f'<text x="{x + 31}" y="{ly}" class="lab">import in a cycle</text>')
    x += 160
    out.append(f'<line x1="{x}" y1="{ly - 4}" x2="{x + 26}" y2="{ly - 4}" class="edge-hidden"/>'
               f'<text x="{x + 31}" y="{ly}" class="lab">hidden change coupling</text>')
    out.append("</svg>")
    return "\n".join(out)


def diverging(profile: list[dict], key: str = "window", w: int = 680) -> str:
    rows = [p for p in profile if p["supports"][key] or p["harms"][key]]
    if not rows:
        return "<p class='muted'>No effects.</p>"
    vmax = max(max(p["supports"][key], p["harms"][key]) for p in rows) or 1
    label_w, bh, gap = 170, 18, 10
    mid = label_w + (w - label_w) / 2
    half = (w - label_w) / 2 - 50
    h = len(rows) * (bh + gap) + 46
    out = [f'<svg viewBox="0 0 {w} {h}" class="chart" role="img">',
           f'<text x="{mid - 8}" y="14" text-anchor="end" class="sub">harms</text>',
           f'<text x="{mid + 8}" y="14" class="sub">supports</text>']
    for i, p in enumerate(rows):
        y = i * (bh + gap) + 24
        s, hm = p["supports"][key], p["harms"][key]
        tag = "" if p.get("assessable_from_repo") is not False else " *"
        out.append(f'<text x="{label_w - 10}" y="{y + 13}" text-anchor="end" class="lab">{e(lab(p["characteristic"]))}{tag}</text>')
        if hm:
            bwid = max(2, half * hm / vmax)
            out.append(f'<rect x="{mid - bwid:.1f}" y="{y}" width="{bwid:.1f}" height="{bh}" rx="2" class="debt-real">'
                       f'<title>harms {hm}: {e(", ".join(p["most_harming"]))}</title></rect>'
                       f'<text x="{mid - bwid - 5:.1f}" y="{y + 13}" text-anchor="end" class="val small">{hm}</text>')
        if s:
            bwid = max(2, half * s / vmax)
            out.append(f'<rect x="{mid}" y="{y}" width="{bwid:.1f}" height="{bh}" rx="2" class="cred-real">'
                       f'<title>supports {s}: {e(", ".join(p["most_supporting"]))}</title></rect>'
                       f'<text x="{mid + bwid + 5:.1f}" y="{y + 13}" class="val small">{s}</text>')
    out.append(f'<line x1="{mid}" y1="20" x2="{mid}" y2="{h - 22}" class="axis"/>')
    out.append("</svg>")
    return "\n".join(out)


def tradeoff_matrix(q: dict) -> str:
    decs = [d for d in q.get("decisions") or [] if d.get("supports") or d.get("harms")]
    if not decs:
        return "<p class='muted'>No decisions with quality effects.</p>"
    head = "".join(f"<th title='{e(lab(c))}'>{SHORT[c]}</th>" for c in quality.CHARACTERISTICS)
    rows = []
    for d in decs:
        cells = []
        for c in quality.CHARACTERISTICS:
            s, h = c in d["supports"], c in d["harms"]
            sym, cls = ("±", "mix") if s and h else ("+", "plus") if s else ("−", "minus") if h else ("", "")
            cells.append(f"<td class='mx {cls}'>{sym}</td>")
        ids = ", ".join(d["debt_ids"] + d["credit_ids"])
        rows.append(f"<tr><td><strong>{e(d['decision_id'])}</strong><br><span class='muted'>{e(ids)}</span></td>"
                    f"{''.join(cells)}<td><span class='tag tt-{e(d['tradeoff_type'])}'>{e(lab(d['tradeoff_type']))}</span></td></tr>")
    return (f"<div class='scroll'><table class='matrix'><thead><tr><th>Decision (items)</th>{head}<th>Type</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>")


def section(arch_data: dict, graph: dict, item_comp: dict, effects: dict, tradeoffs: dict, q: dict) -> str:
    """The HTML for the two v3J sections. Any argument may be empty when a phase has not run."""
    if not graph:
        return ""
    hot = (q or {}).get("hotspots") or []
    hot_by = {h["component"]: h for h in hot}
    comps = arch_data.get("components") or []
    comp_rows = "".join(
        f"<tr><td><strong>{e(c.get('id'))}</strong></td><td>{e(c.get('name'))}<br><span class='muted'>{e(c.get('responsibility'))}</span></td>"
        f"<td>{e(lab(c.get('kind')))}</td><td class='num'>{g.get('files')}</td><td class='num'>{g.get('window_commits')}</td>"
        f"<td class='num'>{hot_by.get(c.get('id'), {}).get('window', {}).get('debt', '')}</td>"
        f"<td class='num'>{hot_by.get(c.get('id'), {}).get('window', {}).get('credit', '')}</td>"
        f"<td>{e(', '.join(hot_by.get(c.get('id'), {}).get('items', [])))}</td></tr>"
        for c in comps if isinstance(c, dict) for g in [next((x for x in graph["components"] if x["id"] == c.get("id")), {})])
    coupling = graph.get("change_coupling") or []
    coup_rows = "".join(
        f"<tr><td>{e(' + '.join(c['components']))}</td><td class='num'>{c['shared_commits']}</td><td class='num'>{c['confidence']}</td>"
        f"<td>{'<strong>hidden</strong> (no import dependency)' if c['hidden'] else 'import dependency'}</td></tr>" for c in coupling)
    cyc = graph.get("cycles") or []
    style = arch_data.get("style") or {}
    rv = arch_data.get("rule_violations") or []
    dvc = arch_data.get("docs_vs_code") or []
    lst = lambda xs, f: "<ul>" + "".join(f"<li>{f(x)}</li>" for x in xs) + "</ul>" if xs else "<p class='muted'>None.</p>"
    arch_html = f"""
<h2>Architecture (Phase 5)</h2>
<p>The program measured the build units, the imports between them and their change coupling (Phase 1b, no AI). Claude grouped the units into components and named them; every number below is computed from that grouping by the program.</p>
<p><strong>Style</strong> ({e(style.get('basis'))}). {e(style.get('summary'))}</p>
<figure>{diagram(graph, hot)}
<figcaption>Boxes are components, sized by lines of code and coloured by the balance of debt and credit items placed in them (last 24 months). Arrows point from the importing component, thicker for more import lines (the {MAX_EDGES_DRAWN} strongest shown). Red arrows are imports inside a dependency cycle; dashed lines are hidden change coupling. Hover for details.</figcaption></figure>
<div class="scroll"><table><thead><tr><th>ID</th><th>Component</th><th>Kind</th><th class="num">Files</th><th class="num">Window commits</th><th class="num">Debt weight</th><th class="num">Credit weight</th><th>Items</th></tr></thead><tbody>{comp_rows}</tbody></table></div>
<h3>Dependency cycles</h3>{lst(cyc, lambda c: e(' → '.join(c['components'])) + ' <span class="muted">(' + e(', '.join(f"{x['from']}→{x['to']} {x['import_count']}" for x in c['edges'])) + ')</span>')}
<h3>Change coupling (window)</h3>
{('<div class="scroll"><table><thead><tr><th>Components</th><th class="num">Shared commits</th><th class="num">Confidence</th><th>Dependency</th></tr></thead><tbody>' + coup_rows + '</tbody></table></div>') if coupling else "<p class='muted'>No component pair changed together often enough.</p>"}
<p class="muted">{e(graph.get('method', {}).get('change_coupling'))}</p>
<h3>Rules the repository states</h3>{lst(rv, lambda r: f"{e(r.get('from'))} → {e(r.get('to'))} breaks “{e(r.get('rule'))}” (<code>{e(r.get('source'))}</code>)")}
<h3>Documentation versus code</h3>{lst(dvc, lambda d: e(d.get('description') if isinstance(d, dict) else d))}"""
    if not q:
        return arch_html
    tr = tradeoffs or {}
    effects_by = {x.get("id"): x for x in (effects or {}).get("items") or [] if isinstance(x, dict)}
    def eff_txt(x):
        return (f"<span class='{'minus' if x.get('direction') == 'harms' else 'plus'}'>{e(x.get('direction'))}</span> "
                f"{e(lab(x.get('characteristic')))} / {e(lab(x.get('sub_characteristic')))}: {e(x.get('mechanism'))} "
                f"<span class='muted'>({e(x.get('basis'))}, {e(x.get('confidence'))})</span>")
    eff_rows = "".join(
        f"<tr><td><strong>{e(i)}</strong></td><td>{eff_txt(x['primary_effect']) if isinstance(x.get('primary_effect'), dict) else ''}</td>"
        f"<td>{('<strong>counter-effect:</strong> ' + eff_txt(x['counter_effect']) + '<br>') if isinstance(x.get('counter_effect'), dict) else ('<span class=muted>counter-effect: none found. ' + e(x.get('counter_effect_note')) + '</span><br>') if 'counter_effect' in x else ''}"
        f"{'<br>'.join(eff_txt(s) for s in x.get('secondary_effects') or [] if isinstance(s, dict))}</td>"
        f"<td>{e(', '.join(x.get('component_ids') or []))}</td></tr>" for i, x in effects_by.items())
    sp = tr.get("sensitivity_points") or []
    ua = tr.get("uncovered_architecture_debt") or []
    counts = q.get("decision_counts") or {}
    rep_rows = "".join(
        f"<tr><td>{e(d['decision_id'])}</td><td>{e(lab(d.get('intent')))}</td><td>{ev_list(d.get('intent_evidence'))}</td>"
        f"<td>{e((d.get('repayment') or {}).get('cost_to_other_qualities'))}</td>"
        f"<td>{e((d.get('repayment') or {}).get('gained_quality_still_needed'))}</td></tr>"
        for d in q.get("decisions") or [] if d.get("intent") == "deliberate" or d.get("repayment"))
    return arch_html + f"""
<h2>Quality trade-offs (Phase 6)</h2>
<p>Each item has one primary ISO/IEC 25010 effect (what a debt item harms most, what a credit item supports most) and up to three secondary effects, often what a debt bought or what a credit costs. The program derives the decision-level trade-offs and the weighted profile from these effects; they do not change the verdict.</p>
<p>Decisions: <strong>{counts.get('deliberate', 0)}</strong> deliberate trade-offs (written evidence of intent), <strong>{counts.get('emergent', 0)}</strong> emergent trade-offs, <strong>{counts.get('no_tradeoff', 0)}</strong> without a trade-off. Debt items that bought a quality: {e(', '.join(q.get('debt_buys_quality') or []) or 'none')}. Credit items that cost a quality: {e(', '.join(q.get('credit_costs_quality') or []) or 'none')}.</p>
<h3>Quality profile</h3>
<figure>{diverging(q.get('profile') or [])}
<figcaption>Rubric 1.1 item weights (last 24 months) spread over each item's effects: the primary effect carries half the weight when there are secondary effects. * = Claude judged the characteristic not assessable from code and history.</figcaption></figure>
<h3>Trade-off matrix</h3>
{tradeoff_matrix(q)}
<p class="muted">+ supports, − harms, ± both (from different items of the decision). A decision is a trade-off point when it supports one characteristic and harms another.</p>
{('<h3>Intent and repayment</h3><div class="scroll"><table><thead><tr><th>Decision</th><th>Intent</th><th>Evidence</th><th>Cost of paying the debt down</th><th>Bought quality still needed</th></tr></thead><tbody>' + rep_rows + '</tbody></table></div>') if rep_rows else ''}
<h3>Effects per item</h3>
<div class="scroll"><table><thead><tr><th>Item</th><th>Primary effect</th><th>Counter-effect and other effects</th><th>Components</th></tr></thead><tbody>{eff_rows}</tbody></table></div>
<h3>Sensitivity points</h3>{lst(sp, lambda x: f"<strong>{e(x.get('component'))}</strong>, {e(lab(x.get('characteristic')))}: {e(x.get('description'))}")}
<h3>Architecture findings</h3>{lst(tr.get('architecture_findings') or [], e)}
<h3>Architecture debt no debt item covers</h3>
<p class="muted">Listed, not scored, so the verdict stays comparable with v2.1.</p>{lst(ua, lambda x: f"<strong>{e(x.get('title'))}</strong> ({e(', '.join(x.get('components') or []))}) {ev_list(x.get('evidence'))}")}
<h3>What the repository can show</h3>{lst([p for p in q.get('profile') or [] if p.get('assessment')], lambda p: f"<strong>{e(lab(p['characteristic']))}</strong> ({'assessable' if p.get('assessable_from_repo') else 'not assessable'} from the repository): {e(p.get('assessment'))}")}"""


CSS = """
.arch .edge{stroke:var(--neutral);opacity:.75}.arch .edge-cyc{stroke:#C0392B;opacity:.9}
.arch .edge-hidden{stroke:var(--accent);stroke-width:2;stroke-dasharray:6 4;opacity:.85}
.arch .arrowhead{fill:var(--neutral)}.arch .arrowhead-cyc{fill:#C0392B}
.box-debt{fill:var(--debt-soft);stroke:var(--debt);stroke-width:1.5}.box-credit{fill:var(--credit-soft);stroke:var(--credit);stroke-width:1.5}
.box-mixed{fill:var(--panel);stroke:var(--accent);stroke-width:1.5}.box-none{fill:var(--paper);stroke:var(--neutral);stroke-dasharray:3 3}
.chart .box-t{fill:var(--ink);font-size:12px;font-weight:600}.chart .box-s{fill:var(--muted);font-size:10.5px}
.chart .axis{stroke:var(--rule)}
table.matrix td.mx{text-align:center;font-weight:700;width:3.2rem}table.matrix th{text-align:center}
td.plus,span.plus{color:var(--credit)}td.minus,span.minus{color:var(--debt)}td.mix{color:var(--accent)}
.tag.tt-deliberate{background:var(--accent);color:#fff}.tag.tt-emergent{background:var(--panel);color:var(--ink);border:1px solid var(--accent)}
.tag.tt-no_tradeoff{background:var(--panel);color:var(--muted);border:1px solid var(--rule)}
"""
