#!/usr/bin/env python3
"""
Reliability of the v3J phases across repeated runs of the same repository (no AI).

Phase 5, components:
  - adjusted Rand index between the runs' file-to-component partitions (1 = identical grouping,
    0 = no better than chance); component IDs and names may differ, only the grouping counts
  - mean best-match Jaccard: for each component, its best-matching component in the other run, by files
Phase 6, on items that the matcher finds in every run (clusters from match_runs.py):
  - Fleiss' kappa of the primary characteristic, and of the primary sub-characteristic
  - Fleiss' kappa of "the debt bought a quality" / "the credit cost a quality" (any opposite-direction effect)
  - Fleiss' kappa of the derived trade-off type of the item's decision
  - mean Jaccard of the units under the item's components (component IDs differ between runs, units do not)
Whole repository:
  - mean pairwise cosine similarity of the quality profile (harm weights and support weights per characteristic)

Item matching uses the same matcher as match_runs.py, so its limits apply here too: after the human labelling,
rerun with the labelled clusters (--clusters) for the final numbers.

Usage:
    python match_v3.py runs --tag v3J
    python match_v3.py runs --tag v3J --clusters labels/{repo}/labelled-clusters.csv   (from labels.py apply)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import match_runs
import quality


def j(path: Path, name: str) -> dict:
    p = path / name
    return json.loads(p.read_text()) if p.exists() else {}


def ari(a: dict[str, str], b: dict[str, str]) -> float | None:
    keys = [k for k in a if k in b]
    n = len(keys)
    if n < 2:
        return None
    c2 = lambda x: x * (x - 1) / 2
    table = Counter((a[k], b[k]) for k in keys)
    sa, sb = Counter(a[k] for k in keys), Counter(b[k] for k in keys)
    idx = sum(c2(v) for v in table.values())
    ea, eb = sum(c2(v) for v in sa.values()), sum(c2(v) for v in sb.values())
    expected = ea * eb / c2(n)
    top = (ea + eb) / 2
    return round((idx - expected) / (top - expected), 3) if top != expected else 1.0


def best_match_jaccard(a: dict[str, str], b: dict[str, str]) -> float | None:
    ga, gb = defaultdict(set), defaultdict(set)
    for f, c in a.items():
        ga[c].add(f)
    for f, c in b.items():
        gb[c].add(f)
    if not ga or not gb:
        return None
    scores = [max(len(s & t) / len(s | t) for t in gb.values()) for s in ga.values()]
    return round(sum(scores) / len(scores), 3)


def cosine(u: list[float], v: list[float]) -> float | None:
    nu, nv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
    return round(sum(x * y for x, y in zip(u, v)) / (nu * nv), 3) if nu and nv else None


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def load_v3(path: Path) -> dict | None:
    am, a5 = j(path, "arch-metrics.json"), j(path, "05b-architecture.json")
    if not am or not a5:
        return None
    uc = {u: c.get("id") for c in a5.get("components") or [] if isinstance(c, dict) for u in c.get("units") or []}
    files = {f: uc.get(u, "other") for f, u in am["file_unit"].items()}
    comp_units = defaultdict(set)
    for u, c in uc.items():
        comp_units[c].add(u)
    eff = {x.get("id"): x for x in j(path, "06a-effects.json").get("items") or [] if isinstance(x, dict)}
    q = j(path, "06c-quality.json")
    dec_type = {}
    for d in q.get("decisions") or []:
        for i in d["debt_ids"] + d["credit_ids"]:
            dec_type[i] = d["tradeoff_type"]
    return {"files": files, "comp_units": comp_units, "n_components": len(comp_units), "effects": eff,
            "decision_type": dec_type, "quality": q, "tradeoffs": j(path, "06b-tradeoffs.json")}


def read_clusters(path: Path) -> list[list[tuple[str, str]]]:
    """labelled-clusters.csv from labels.py apply: rows with cluster, run, item_id. Pass that file, not a raw
    clusters.csv: only labels.py applies the borderline 'yes' merges and moves 'no' items into their own groups."""
    groups = defaultdict(list)
    with path.open() as fh:
        for row in csv.DictReader(fh):
            if "human_check_same_item" in row:
                raise SystemExit(f"{path} is a raw clusters.csv; run labels.py apply first and pass its labelled-clusters.csv")
            groups[row["cluster"]].append((row["run"], row.get("item_id") or row.get("id")))
    return list(groups.values())


def summarise(repo: str, dirs: list[Path], clusters_csv: Path | None, threshold: float) -> dict | None:
    v3 = {d.name: load_v3(d) for d in dirs}
    v3 = {k: v for k, v in v3.items() if v}
    if len(v3) < 2:
        return None
    labels = sorted(v3)
    pairs = list(combinations(labels, 2))
    comp = {"components_per_run": {k: v3[k]["n_components"] for k in labels},
            "pairwise_adjusted_rand": {f"{a}~{b}": ari(v3[a]["files"], v3[b]["files"]) for a, b in pairs},
            "pairwise_best_match_jaccard": {f"{a}~{b}": mean([best_match_jaccard(v3[a]["files"], v3[b]["files"]),
                                                             best_match_jaccard(v3[b]["files"], v3[a]["files"])])
                                            for a, b in pairs}}
    comp["mean_adjusted_rand"] = mean(comp["pairwise_adjusted_rand"].values())
    comp["mean_best_match_jaccard"] = mean(comp["pairwise_best_match_jaccard"].values())

    if clusters_csv:
        groups = read_clusters(clusters_csv)
        basis = f"human-labelled clusters from {clusters_csv}"
    else:
        runs = [r for r in (match_runs.load_run(d, d.name) for d in dirs if d.name in v3) if r]
        cl, _ = match_runs.cluster(runs, threshold, (0.15, 0.40))
        groups = [[(it["_run"], it.get("id")) for it in g] for g in cl]
        basis = f"matcher clusters (match_runs.py, threshold {threshold}), before human labelling"
    complete = [dict(g) for g in groups if sorted({r for r, _ in g}) == labels and len(g) == len(labels)]

    def field(fn):
        rows = []
        for g in complete:
            vals = [fn(r, g[r]) for r in labels]
            if all(v is not None for v in vals):
                rows.append(vals)
        return rows

    prim = lambda r, i: (v3[r]["effects"].get(i, {}).get("primary_effect") or {}).get("characteristic")
    prim_sub = lambda r, i: (v3[r]["effects"].get(i, {}).get("primary_effect") or {}).get("sub_characteristic")

    def opposite(r, i):
        x = v3[r]["effects"].get(i)
        if not x:
            return None
        want = "supports" if i.startswith("D") else "harms"
        if "counter_effect" in x:  # v3.1: the question is answered explicitly
            ce = x["counter_effect"]
            return "yes" if isinstance(ce, dict) and ce.get("direction") == want else "no"
        return "yes" if any(isinstance(s, dict) and s.get("direction") == want for s in x.get("secondary_effects") or []) else "no"

    dtype = lambda r, i: v3[r]["decision_type"].get(i)

    def unit_sets(r, i):
        cids = v3[r]["effects"].get(i, {}).get("component_ids") or []
        return frozenset(u for c in cids for u in v3[r]["comp_units"].get(c, ()))

    item_units = []
    for g in complete:
        sets = [unit_sets(r, g[r]) for r in labels]
        item_units.append(mean([len(a & b) / len(a | b) if a | b else None for a, b in combinations(sets, 2)]))
    items = {"basis": basis, "items_in_every_run": len(complete)}
    for name, fn in (("primary_characteristic", prim), ("primary_sub_characteristic", prim_sub),
                     ("opposite_effect_present", opposite), ("decision_tradeoff_type", dtype)):
        rows = field(fn)
        items[name] = {"fleiss_kappa": match_runs.fleiss_kappa(rows),
                       "all_runs_agree": round(sum(len(set(r)) == 1 for r in rows) / len(rows), 3) if rows else None,
                       "n": len(rows)}
    items["mean_item_unit_jaccard"] = mean(item_units)

    chars = list(quality.CHARACTERISTICS)
    vec = {}
    for k in labels:
        prof = {p["characteristic"]: p for p in v3[k]["quality"].get("profile") or []}
        vec[k] = [prof.get(c, {}).get("harms", {}).get("window", 0) for c in chars] + \
                 [prof.get(c, {}).get("supports", {}).get("window", 0) for c in chars]
    whole = {"profile_cosine_mean": mean(cosine(vec[a], vec[b]) for a, b in pairs),
             "decision_counts": {k: v3[k]["quality"].get("decision_counts") for k in labels},
             "uncovered_architecture_debt": {k: len(v3[k]["tradeoffs"].get("uncovered_architecture_debt") or [])
                                             for k in labels},
             "assessable_from_repo": {c: [next((p.get("assessable_from_repo") for p in v3[k]["quality"].get("profile") or []
                                               if p["characteristic"] == c), None) for k in labels] for c in chars}}
    return {"repo": repo, "runs": labels, "components": comp, "items": items, "whole": whole}


def write_overall(base: Path, tag: str, summaries: list[dict]) -> None:
    (base / f"reliability-{tag}-v3.json").write_text(json.dumps(summaries, indent=2))
    lines = [f"# v3J reliability ({tag})", "",
             "Phase 5: adjusted Rand index (ARI) of the file-to-component grouping, and best-match Jaccard. "
             "Phase 6: Fleiss' kappa on items found in every run. Item matching: "
             + (summaries[0]["items"]["basis"] if summaries else "") + ".", "",
             "| Repo | Components per run | ARI | Best-match Jaccard | Items in every run | Primary characteristic kappa "
             "(all agree) | Opposite effect kappa | Trade-off type kappa | Item unit Jaccard | Profile cosine |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for s in summaries:
        c, i, w = s["components"], s["items"], s["whole"]
        pc = i["primary_characteristic"]
        lines.append(f"| {s['repo']} | {', '.join(map(str, c['components_per_run'].values()))} | {c['mean_adjusted_rand']} | "
                     f"{c['mean_best_match_jaccard']} | {i['items_in_every_run']} | {pc['fleiss_kappa']} ({pc['all_runs_agree']}) | "
                     f"{i['opposite_effect_present']['fleiss_kappa']} | {i['decision_tradeoff_type']['fleiss_kappa']} | "
                     f"{i['mean_item_unit_jaccard']} | {w['profile_cosine_mean']} |")
    lines += ["", "Kappa is undefined (shown as None) when every run gives the same answer on every item, or when "
                  "fewer than two items are found in every run."]
    (base / f"reliability-{tag}-v3.md").write_text("\n".join(lines) + "\n")


def main():
    p = argparse.ArgumentParser(description="Reliability of the v3J architecture and trade-off phases.")
    p.add_argument("base", nargs="?", type=Path, default=Path("runs"))
    p.add_argument("--tag", default="v3J")
    p.add_argument("--clusters", help="labelled clusters.csv per repo, with {repo} in the path")
    p.add_argument("--threshold", type=float, default=0.30)
    a = p.parse_args()
    summaries = []
    for tag_dir in sorted(a.base.glob(f"*/{a.tag}")):
        repo = tag_dir.parent.name
        dirs = match_runs.runs_in(tag_dir)
        cl = Path(a.clusters.replace("{repo}", repo)) if a.clusters else None
        if cl and not cl.exists():
            print(f"[{repo}] skipped: {cl} not found", file=sys.stderr)
            continue
        s = summarise(repo, dirs, cl, a.threshold)
        if not s:
            continue
        sub = "comparison-labelled" if cl else "comparison"
        (tag_dir / sub).mkdir(exist_ok=True)
        (tag_dir / sub / "v3-summary.json").write_text(json.dumps(s, indent=2))
        summaries.append(s)
        print(f"[{repo}] components ARI {s['components']['mean_adjusted_rand']}, items in every run "
              f"{s['items']['items_in_every_run']}, primary characteristic kappa "
              f"{s['items']['primary_characteristic']['fleiss_kappa']}")
    if not summaries:
        raise SystemExit(f"No repository with at least two finished v3J runs under {a.base}/*/{a.tag}.")
    name = a.tag + ("-labelled" if a.clusters else "")
    write_overall(a.base, name, summaries)
    print(f"Wrote {a.base}/reliability-{name}-v3.md and .json")


if __name__ == "__main__":
    main()
