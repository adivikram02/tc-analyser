"""
v3J program step between Phase 5 and Phase 6 (no AI).

Phase 5 (Claude) groups the measured units of arch-metrics.json into components. This module turns
that grouping into numbers with the same method every time:

  component_graph()   dependencies, cycles and change coupling between components   -> 05c-component-graph.json
  item_components()   which components each debt and credit item sits in             -> 05d-item-components.json

Claude never counts imports or co-changes itself, so two runs that group the units the same way get
exactly the same diagram.
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import archmetrics
import score

MAX_ITEM_COMPONENTS = 3
ITEM_COMPONENT_MIN_SHARE = 0.25


def unit_component(architecture: dict) -> dict[str, str]:
    out = {}
    for c in architecture.get("components") or []:
        if isinstance(c, dict):
            for u in c.get("units") or []:
                out[u] = c.get("id")
    return out


def tarjan(nodes: list[str], adj: dict[str, set[str]]) -> list[list[str]]:
    index, low, stack, on, out, counter = {}, {}, [], set(), [], [0]

    def strong(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in sorted(adj.get(v, ())):
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                out.append(sorted(comp, key=_kkey))
    for v in nodes:
        if v not in index:
            strong(v)
    return sorted(out, key=lambda c: (-len(c), c))


def _kkey(k: str):
    m = re.match(r"([A-Za-z]+)(\d+)$", str(k))
    return (m.group(1), int(m.group(2))) if m else (str(k), 0)


def component_graph(am: dict, architecture: dict) -> dict:
    uc = unit_component(architecture)
    comps = [c for c in architecture.get("components") or [] if isinstance(c, dict)]
    ids = [c["id"] for c in comps]
    units = {u["id"]: u for u in am["units"]}
    missing = [u for u in units if u not in uc]
    other = "other" if missing else None
    for u in missing:
        uc[u] = other

    size = defaultdict(lambda: {"files": 0, "lines": 0, "units": []})
    for u, c in uc.items():
        if u in units:
            size[c]["files"] += units[u]["files"]
            size[c]["lines"] += units[u]["lines"]
            size[c]["units"].append(u)

    agg = defaultdict(lambda: {"import_count": 0, "importing_files": 0, "declared": None})
    for d in am["dependencies"]:
        a, b = uc.get(d["from"]), uc.get(d["to"])
        if a is None or b is None or a == b:
            continue
        e = agg[(a, b)]
        e["import_count"] += d["import_count"]
        e["importing_files"] += d["importing_files"]
        if d["declared"] is not None:
            e["declared"] = bool(e["declared"]) or d["declared"]
    deps = [{"from": a, "to": b, **v} for (a, b), v in sorted(agg.items(), key=lambda kv: (-kv[1]["import_count"], kv[0]))]
    adj = defaultdict(set)
    for (a, b) in agg:
        adj[a].add(b)
    nodes = ids + ([other] if other else [])
    cycles = tarjan(nodes, adj)
    cycle_detail = []
    for cyc in cycles:
        pairs = [{"from": a, "to": b, "import_count": agg[(a, b)]["import_count"]}
                 for a in cyc for b in cyc if (a, b) in agg]
        cycle_detail.append({"components": cyc, "edges": pairs})

    commit_groups = [[uc[u] for u in c["units"] if u in uc] for c in am["change"]["commits"]]
    rows = archmetrics.coupling(commit_groups)
    linked = {(a, b) for (a, b) in agg} | {(b, a) for (a, b) in agg}
    coupling = []
    for r in rows:
        a, b = r["pair"]
        coupling.append({"components": [a, b], "shared_commits": r["shared_commits"],
                         "commits": {a: r["commits_a"], b: r["commits_b"]}, "confidence": r["confidence"],
                         "has_import_dependency": (a, b) in linked, "hidden": (a, b) not in linked})
    changed = Counter(c for g in commit_groups for c in set(g))
    return {
        "components": [{"id": c["id"], "name": c.get("name"), "kind": c.get("kind"),
                        "files": size[c["id"]]["files"], "lines": size[c["id"]]["lines"],
                        "units": sorted(size[c["id"]]["units"], key=_kkey),
                        "window_commits": changed.get(c["id"], 0)} for c in comps]
                      + ([{"id": "other", "name": "unassigned units", "kind": "other", "files": size["other"]["files"],
                           "lines": size["other"]["lines"], "units": missing, "window_commits": changed.get("other", 0)}]
                         if other else []),
        "dependencies": deps,
        "cycles": cycle_detail,
        "change_coupling": coupling[:10],
        "change_coupling_all": coupling,
        "hidden_coupling": [c for c in coupling if c["hidden"]][:10],
        "method": {"dependencies": "unit import counts from arch-metrics.json summed per component pair",
                   "cycles": "strongly connected components of the component import graph",
                   "change_coupling": f"window commits from arch-metrics.json (sweeps and bots already skipped), "
                                      f"pairs with at least {archmetrics.MIN_COCHANGE} shared commits, ranked by "
                                      f"confidence = shared commits / commits of the less-changed component; hidden = no "
                                      f"import dependency in either direction"},
    }


# ---------------------------------------------------------------- items -> components

def _norm(p: str) -> str:
    return re.sub(r"^\./", "", (p or "").strip().strip("`")).rstrip("/")


def commit_files(repo: Path | None, commit: str) -> list[str]:
    if repo is None or not commit:
        return []
    r = subprocess.run(["git", "-C", str(repo), "show", "--name-only", "--format=", commit],
                       capture_output=True, text=True, errors="replace")
    return [l.strip() for l in r.stdout.splitlines() if l.strip()] if r.returncode == 0 else []


def item_components(items: list[dict], am: dict, architecture: dict, repo: Path | None = None) -> dict:
    uc = unit_component(architecture)
    file_unit = am["file_unit"]
    units = {u["id"]: u for u in am["units"]}
    prefixes = sorted(((u["path"].replace("/(root)", ""), u["id"]) for u in am["units"]
                       if u["path"] != "(repository root)"), key=lambda t: -len(t[0]))
    module_units = defaultdict(Counter)  # module dir -> unit -> files (for test and build files of split modules)
    for f, u in file_unit.items():
        mod = units[u].get("module") or units[u]["path"]
        module_units[mod.replace("/(root)", "")][u] += 1

    def unit_of(path: str):
        if path in file_unit:
            return file_unit[path], "main source file"
        for pre, u in prefixes:
            if path == pre or path.startswith(pre + "/"):
                if not units[u]["path"].endswith("/(root)") or "/" not in path[len(pre) + 1:]:
                    return u, "path prefix of a unit"
        if "/src/test/" in f"/{path}":  # a test file: try the main-source package it tests
            mirror = path.replace("src/test/", "src/main/", 1)
            for pre, u in prefixes:
                if mirror.startswith(pre + "/") and (not units[u]["path"].endswith("/(root)")
                                                     or "/" not in mirror[len(pre) + 1:]):
                    return u, "main package mirrored from a test path"
        for mod in sorted(module_units, key=len, reverse=True):
            if mod and (path == mod or path.startswith(mod + "/")):
                return module_units[mod].most_common(1)[0][0], "same build module"
        return None, None

    out = []
    for it in items:
        files = [_norm(e.get("file")) for e in score.evidence(it) if e.get("file")]
        files = [f for f in files if f]
        hits, how = Counter(), Counter()
        for f in files:
            u, m = unit_of(f)
            if u and uc.get(u):
                hits[uc[u]] += 1
                how[m] += 1
        basis = "evidence files"
        if not hits:
            for e in score.evidence(it):
                for f in commit_files(repo, e.get("commit") or ""):
                    u, m = unit_of(f)
                    if u and uc.get(u):
                        hits[uc[u]] += 1
            basis = "files changed by evidence commits" if hits else "unmapped"
        total = sum(hits.values())
        chosen = [c for c, n in hits.most_common() if n / total >= ITEM_COMPONENT_MIN_SHARE][:MAX_ITEM_COMPONENTS] if total else []
        out.append({"id": it.get("id"), "kind": it.get("kind"), "component_ids": chosen,
                    "file_counts": dict(hits.most_common()), "basis": basis, "how": dict(how),
                    "evidence_files": len(files)})
    return {"items": out,
            "method": f"each evidence file is mapped to a unit (main-source file, else longest unit path prefix, else "
                      f"the unit with most files in the same build module), then to its component; an item gets the "
                      f"components holding at least {int(ITEM_COMPONENT_MIN_SHARE * 100)}% of its mapped files (at most "
                      f"{MAX_ITEM_COMPONENTS}); items whose evidence names no mappable file use the files changed by "
                      f"their evidence commits"}
