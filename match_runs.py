#!/usr/bin/env python3
"""
Match debt and credit items across repeated runs of the same repository, and measure how reliable the
analysis is: do the same items recur, do they get the same status, and do the verdicts agree?

Two runs never word an item the same way, so items are matched by what they point at and what they say:
  similarity = 0.40 x evidence-file overlap + 0.15 x directory overlap + 0.35 x text similarity
               (TF-IDF cosine of title and description) + 0.10 x same category
Items of different kinds (debt vs credit) never match. Pairs at or above --threshold count as the same
item; pairs in the borderline band are written to borderline.csv for people to check during labelling.

Usage:
    python match_runs.py runs --tag v2                         # every runs/<repo>/v2/run-*/
    python match_runs.py runs --tag v2 --compare reworded=runs/{repo}/v2-reworded
    python match_runs.py runs --tag v2 --compare v1=../prof-runs/runs/{repo}
    python match_runs.py --dirs runs/x/v2/run-1 runs/x/v2/run-2  # any set of run folders

Writes, per repository, <tag folder>/comparison/{clusters.csv, borderline.csv, summary.json},
and for all repositories <base>/reliability-<tag>.{md,json,csv}.
"""

from __future__ import annotations

import argparse
import sys
import csv
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import score

STOP = set("""a an and are as at be by for from has have in into is it its of on or that the this to was were with
which while not no than then also only each per new more most less via using use used uses one two three
code file files change changes commit commits""".split())
PATH_RE = re.compile(r"[\w.\-*]+(?:/[\w.\-*]+)+|[\w\-]+\.(?:py|java|kt|scala|toml|yml|yaml|gradle|xml|cfg|md|txt|json)\b")
WEIGHTS = {"files": 0.40, "dirs": 0.15, "text": 0.35, "category": 0.10}


# ---------------------------------------------------------------- loading

def load_run(path: Path, label: str) -> dict | None:
    if not (path / "02-debt.json").exists():
        return None
    def j(name):
        p = path / name
        return json.loads(p.read_text()) if p.exists() else {}
    debt, credit, verdict, log = j("02-debt.json"), j("03-credit.json"), j("04-verdict.json"), j("run_log.json")
    items = []
    for it in debt.get("items", []) + credit.get("items", []):
        it = dict(it)
        it["_run"] = label
        items.append(it)
    # Always rescore with the current rubric, so runs made at different times are compared on the same scale.
    rub = score.rubric(debt.get("items", []), credit.get("items", [])) if debt and credit else {}
    phases = {}
    for run in log.get("runs", []):
        for ph in run.get("phases", []):
            phases[ph["phase"]] = ph
    return {"label": label, "path": str(path), "items": items, "verdict": verdict, "rubric": rub,
            "cost": round(sum((p.get("total_cost_usd") or 0) + (p.get("repair_cost_usd") or 0) for p in phases.values()), 2),
            "minutes": round(sum(p.get("elapsed_seconds") or 0 for p in phases.values()) / 60, 1),
            "denials": sum(p.get("permission_denials") or 0 for p in phases.values()),
            "files_read": sum(((p.get("coverage") or {}).get("repo_files_read") or 0) for p in phases.values())}


def runs_in(folder: Path) -> list[Path]:
    if (folder / "02-debt.json").exists():
        return [folder]
    return sorted([p for p in folder.glob("run-*") if (p / "02-debt.json").exists()],
                  key=lambda p: int(re.sub(r"\D", "", p.name) or 0))


# ---------------------------------------------------------------- features and similarity

def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z][a-z0-9_]+", (text or "").lower())
    out = []
    for w in words:
        out += [p for p in w.split("_") if len(p) > 2]
    return [w for w in out if w not in STOP]


def norm_path(p: str) -> str:
    return re.sub(r"^\./", "", (p or "").strip()).lower()


def features(items: list[dict]) -> None:
    docs = []
    for it in items:
        files = set()
        for e in score.evidence(it):
            if e.get("file"):
                files.add(norm_path(e["file"]))
            elif e.get("note") and not e.get("commit"):  # evidence given as text: take anything that looks like a path
                files |= {norm_path(m) for m in PATH_RE.findall(e["note"])}
        files.discard("")
        it["_files"] = files
        it["_dirs"] = {f.rsplit("/", 1)[0] for f in files if "/" in f}
        toks = tokens(it.get("title", "")) * 2 + tokens(it.get("description", ""))
        it["_tf"] = Counter(toks)
        docs.append(set(toks))
    df = Counter(t for d in docs for t in d)
    n = max(1, len(docs))
    for it in items:
        vec = {t: c * math.log((1 + n) / (1 + df[t])) + c * 1e-6 for t, c in it["_tf"].items()}
        normv = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        it["_vec"] = {t: v / normv for t, v in vec.items()}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def similarity(a: dict, b: dict) -> tuple[float, dict]:
    if a.get("kind") != b.get("kind"):
        return 0.0, {}
    parts = {
        "files": jaccard(a["_files"], b["_files"]),
        "dirs": jaccard(a["_dirs"], b["_dirs"]),
        "text": sum(v * b["_vec"].get(t, 0.0) for t, v in a["_vec"].items()),
        "category": 1.0 if a.get("category") == b.get("category") else 0.0,
    }
    return sum(WEIGHTS[k] * v for k, v in parts.items()), parts


# ---------------------------------------------------------------- clustering

def cluster(runs: list[dict], threshold: float, band: tuple[float, float]):
    items = [it for r in runs for it in r["items"]]
    features(items)
    edges, border = [], []
    for ra, rb in combinations(runs, 2):
        for a in ra["items"]:
            for b in rb["items"]:
                s, parts = similarity(a, b)
                if s >= threshold:
                    edges.append((s, a, b))
                if band[0] <= s < band[1]:
                    border.append((s, a, b, parts))
    # Greedy agglomeration: strongest matches first, never two items from the same run in one cluster.
    parent = {id(it): id(it) for it in items}
    members = {id(it): {it["_run"]} for it in items}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for s, a, b in sorted(edges, key=lambda e: -e[0]):
        ra_, rb_ = find(id(a)), find(id(b))
        if ra_ == rb_ or members[ra_] & members[rb_]:
            continue
        parent[rb_] = ra_
        members[ra_] |= members[rb_]
    groups = defaultdict(list)
    for it in items:
        groups[find(id(it))].append(it)
    clusters = sorted(groups.values(), key=lambda g: (-len(g), g[0].get("kind", ""), g[0].get("title", "")))
    for n, g in enumerate(clusters, 1):
        for it in g:
            it["_cluster"] = n
    return clusters, border


# ---------------------------------------------------------------- statistics

def labelled_groups(runs: list[dict], path: Path) -> list[list[dict]]:
    """Groups from labels.py's labelled-clusters.csv; items missing from the file become their own group."""
    by_key = {(it["_run"], it.get("id")): it for r in runs for it in r["items"]}
    groups = defaultdict(list)
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            it = by_key.pop((row["run"], row.get("item_id") or row.get("id")), None)
            if it is not None:
                groups[row["cluster"]].append(it)
    out = list(groups.values()) + [[it] for it in by_key.values()]
    if by_key:
        print(f"  note: {len(by_key)} item(s) not in {path} were kept as their own groups", file=sys.stderr)
    for n, g in enumerate(out, 1):
        for it in g:
            it["_cluster"] = n
    return out


def one_per_run(groups: list[list[dict]], k: int) -> list[list[dict]]:
    """Groups found in every run with exactly one item per run: the only ones where per-item fields can be compared."""
    return [g for g in groups if len(g) == k and len({i["_run"] for i in g}) == k]


def fleiss_kappa(table: list[list[str]]) -> float | None:
    """table: one row per subject, each row the labels given by every rater."""
    rows = [r for r in table if len(r) >= 2]
    if not rows:
        return None
    n = len(rows[0])
    rows = [r for r in rows if len(r) == n]
    cats = sorted({x for r in rows for x in r})
    counts = [[r.count(c) for c in cats] for r in rows]
    N = len(counts)
    p_i = [(sum(x * x for x in row) - n) / (n * (n - 1)) for row in counts]
    p_bar = sum(p_i) / N
    p_j = [sum(row[j] for row in counts) / (N * n) for j in range(len(cats))]
    p_e = sum(p * p for p in p_j)
    if p_e >= 1.0:
        return None  # every rating identical: agreement is perfect but kappa is undefined
    return round((p_bar - p_e) / (1 - p_e), 3)


def agreement(values: list) -> float | None:
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return None
    pairs = list(combinations(vals, 2))
    return round(sum(a == b for a, b in pairs) / len(pairs), 3)


def summarise(repo: str, runs: list[dict], clusters: list[list[dict]], compare: dict[str, list[dict]]) -> dict:
    labels = [r["label"] for r in runs]
    k = len(runs)
    out = {"repository": repo, "runs": labels, "per_run": {}, "items": {}, "verdicts": {}, "pairwise": []}
    for r in runs:
        d = [i for i in r["items"] if i.get("kind") == "debt"]
        c = [i for i in r["items"] if i.get("kind") == "credit"]
        out["per_run"][r["label"]] = {
            "debt_items": len(d), "credit_items": len(c),
            "debt_status": dict(Counter(i.get("status") for i in d)),
            "credit_status": dict(Counter(i.get("status") for i in c)),
            "cost_usd": r["cost"], "minutes": r["minutes"], "blocked_commands": r["denials"],
            "repo_files_read": r["files_read"]}
    for kind in ("debt", "credit", "all"):
        cl = [g for g in clusters if kind == "all" or g[0].get("kind") == kind]
        support = Counter(len({i["_run"] for i in g}) for g in cl)
        n_items = sum(len(g) for g in cl)
        in_all = [g for g in cl if len({i["_run"] for i in g}) == k]
        single = one_per_run(in_all, k)  # identical to in_all for the matcher's clusters
        out["items"][kind] = {
            "clusters": len(cl),
            "clusters_by_number_of_runs": {str(s): support.get(s, 0) for s in range(1, k + 1)},
            "share_of_clusters_found_in_every_run": round(len(in_all) / len(cl), 3) if cl else None,
            "share_of_items_found_in_two_or_more_runs": round(
                sum(len(g) for g in cl if len({i["_run"] for i in g}) >= 2) / n_items, 3) if n_items else None,
            "clusters_with_several_items_from_one_run": sum(1 for g in cl if len(g) > len({i["_run"] for i in g})),
            "status_compared_on_clusters": len(single),
            "status_agreement_in_every_run_clusters": agreement_rate(single, "status"),
            "status_fleiss_kappa": fleiss_kappa([[i.get("status") for i in g] for g in single]) if k >= 2 else None,
            "coarse_status_agreement": agreement_rate(single, "status", coarse=True),
            "category_agreement": agreement_rate(single, "category"),
            "median_cv_window_count": median_cv(single),
        }
    for ra, rb in combinations(runs, 2):
        na, nb = len(ra["items"]), len(rb["items"])
        shared = [g for g in clusters if {ra["label"], rb["label"]} <= {i["_run"] for i in g}]
        m = len(shared)
        # items of each run that have a counterpart in the other run; equals 2m when every group has one item per run
        ma = sum(1 for g in shared for i in g if i["_run"] == ra["label"])
        mb = sum(1 for g in shared for i in g if i["_run"] == rb["label"])
        out["pairwise"].append({"runs": [ra["label"], rb["label"]], "matched": m,
                                "f1": round((ma + mb) / (na + nb), 3) if na + nb else None,
                                "jaccard": round(m / (na + nb - m), 3) if na + nb - m else None})
    out["mean_pairwise_f1"] = round(statistics.mean(p["f1"] for p in out["pairwise"]), 3) if out["pairwise"] else None
    for w, key in (("window", "verdict_window"), ("all_history", "verdict_all_history")):
        claude = [r["verdict"].get(key) for r in runs]
        rubric = [(r["rubric"].get(w) or {}).get("verdict") for r in runs]
        out["verdicts"][w] = {
            "claude": dict(zip(labels, claude)), "rubric": dict(zip(labels, rubric)),
            "claude_all_identical": len(set(claude)) == 1,
            "claude_max_steps_apart": max_steps(claude),
            "rubric_all_identical": len(set(rubric)) == 1,
            "rubric_max_steps_apart": max_steps(rubric),
            "rubric_balance": {r["label"]: (r["rubric"].get(w) or {}).get("balance") for r in runs}}
    key_sets = []
    for r in runs:
        ids = {k_["id"] for k_ in (r["verdict"].get("key_items") or [])}
        key_sets.append({i["_cluster"] for i in r["items"] if i.get("id") in ids})
    out["key_item_overlap"] = round(statistics.mean(jaccard(a, b) for a, b in combinations(key_sets, 2)), 3) \
        if len(key_sets) >= 2 else None
    if compare:
        out["compared_with"] = {}
        for label, extra in compare.items():
            out["compared_with"][label] = compare_against(runs, extra)
    return out


def agreement_rate(groups, field, coarse=False):
    vals = []
    for g in groups:
        labs = [i.get(field) for i in g]
        if coarse:
            labs = [score.COARSE_STATUS.get(x, x) for x in labs]
        vals.append(len(set(labs)) == 1)
    return round(sum(vals) / len(vals), 3) if vals else None


def median_cv(groups):
    cvs = []
    for g in groups:
        xs = [score.freq(i)[1] for i in g]
        xs = [x for x in xs if isinstance(x, (int, float))]
        if len(xs) >= 2 and statistics.mean(xs) > 0:
            cvs.append(statistics.pstdev(xs) / statistics.mean(xs))
    return round(statistics.median(cvs), 3) if cvs else None


def max_steps(vs):
    vals = [v for v in vs if v in score.VERDICTS]
    if len(vals) < 2:
        return None
    return max(score.steps_apart(a, b) for a, b in combinations(vals, 2))


def compare_against(base_runs: list[dict], extra_runs: list[dict], threshold=0.30) -> dict:
    """How many of the items found by a variant (reworded prompt, older version) also appear in the base runs."""
    results = []
    for ex in extra_runs:
        pool = [it for r in base_runs for it in r["items"]] + ex["items"]
        features(pool)
        matched = 0
        status_same = []
        for it in ex["items"]:
            best = max(((similarity(it, b)[0], b) for r in base_runs for b in r["items"]), default=(0, None),
                       key=lambda x: x[0])
            if best[0] >= threshold:
                matched += 1
                status_same.append(score.COARSE_STATUS.get(it.get("status")) ==
                                   score.COARSE_STATUS.get(best[1].get("status")))
        base_v = {w: [r["verdict"].get(f"verdict_{w}") for r in base_runs] for w in ("window", "all_history")}
        results.append({
            "run": ex["label"], "items": len(ex["items"]),
            "items_also_in_base_runs": matched,
            "share_also_in_base_runs": round(matched / len(ex["items"]), 3) if ex["items"] else None,
            "coarse_status_same_as_match": round(sum(status_same) / len(status_same), 3) if status_same else None,
            "verdict_window": ex["verdict"].get("verdict_window"),
            "verdict_all_history": ex["verdict"].get("verdict_all_history"),
            "max_steps_from_base_window": max((score.steps_apart(ex["verdict"].get("verdict_window"), v) or 0)
                                              for v in base_v["window"]) if base_v["window"] else None})
    return {"runs": results}


# ---------------------------------------------------------------- output

def write_repo(out_dir: Path, summary: dict, clusters, border) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    with open(out_dir / "clusters.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["cluster", "found_in_runs", "run", "item_id", "kind", "status", "category", "title",
                    "evidence_files", "window_count", "human_check_same_item"])
        for g in clusters:
            support = len({i["_run"] for i in g})
            for it in sorted(g, key=lambda i: i["_run"]):
                w.writerow([it["_cluster"], support, it["_run"], it.get("id"), it.get("kind"), it.get("status"),
                            it.get("category"), it.get("title"), "; ".join(sorted(it["_files"]))[:300],
                            score.freq(it)[1], ""])
    with open(out_dir / "borderline.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["similarity", "matched_by_tool", "run_a", "id_a", "title_a", "run_b", "id_b", "title_b",
                    "file_overlap", "text_similarity", "human_label_same_item"])
        for s, a, b, parts in sorted(border, key=lambda x: -x[0]):
            w.writerow([round(s, 3), a["_cluster"] == b["_cluster"], a["_run"], a.get("id"), a.get("title"),
                        b["_run"], b.get("id"), b.get("title"), round(parts.get("files", 0), 2),
                        round(parts.get("text", 0), 2), ""])


def write_overall(base: Path, tag: str, summaries: list[dict]) -> None:
    rows = []
    for s in summaries:
        rows.append({
            "repository": s["repository"], "runs": len(s["runs"]),
            "items_per_run": round(statistics.mean(v["debt_items"] + v["credit_items"] for v in s["per_run"].values()), 1),
            "found_in_every_run_debt": s["items"]["debt"]["share_of_clusters_found_in_every_run"],
            "found_in_every_run_credit": s["items"]["credit"]["share_of_clusters_found_in_every_run"],
            "items_in_2plus_runs": s["items"]["all"]["share_of_items_found_in_two_or_more_runs"],
            "mean_pairwise_f1": s["mean_pairwise_f1"],
            "credit_status_agreement": s["items"]["credit"]["status_agreement_in_every_run_clusters"],
            "debt_status_agreement": s["items"]["debt"]["status_agreement_in_every_run_clusters"],
            "verdict_window_identical": s["verdicts"]["window"]["claude_all_identical"],
            "verdict_window_max_steps": s["verdicts"]["window"]["claude_max_steps_apart"],
            "verdict_history_identical": s["verdicts"]["all_history"]["claude_all_identical"],
            "rubric_window_identical": s["verdicts"]["window"]["rubric_all_identical"],
            "key_item_overlap": s["key_item_overlap"],
            "mean_cost_usd": round(statistics.mean(v["cost_usd"] for v in s["per_run"].values()), 2),
        })
    (base / f"reliability-{tag}.json").write_text(json.dumps({"tag": tag, "repositories": summaries}, indent=2))
    if rows:
        with open(base / f"reliability-{tag}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    lines = [f"# Reliability summary: {tag}", "",
             "Shares are fractions (1.0 = 100%). 'Found in every run' counts matched item clusters; "
             "status agreement is measured on clusters found in every run.", ""]
    if rows:
        cols = list(rows[0].keys())
        lines += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for r in rows:
            lines.append("| " + " | ".join("" if r[c] is None else str(r[c]) for c in cols) + " |")
    for s in summaries:
        if s.get("compared_with"):
            lines += ["", f"## {s['repository']}: variants compared with the base runs"]
            for label, comp in s["compared_with"].items():
                for r in comp["runs"]:
                    lines.append(f"- {label} / {r['run']}: {r['items_also_in_base_runs']} of {r['items']} items also "
                                 f"in base runs; window verdict {r['verdict_window']} "
                                 f"({r['max_steps_from_base_window']} step(s) from the furthest base run)")
    (base / f"reliability-{tag}.md").write_text("\n".join(lines) + "\n")


def main():
    p = argparse.ArgumentParser(description="Match items across repeated runs and measure reliability.")
    p.add_argument("base", nargs="?", type=Path, default=Path("runs"), help="folder holding runs/<repo>/<tag>/run-*")
    p.add_argument("--tag", default="v2.1")
    p.add_argument("--dirs", nargs="+", type=Path, help="compare these run folders directly instead")
    p.add_argument("--compare", action="append", default=[],
                   help="LABEL=PATTERN, where PATTERN contains {repo}, e.g. reworded=runs/{repo}/v2-reworded")
    p.add_argument("--threshold", type=float, default=0.30)
    p.add_argument("--band", type=float, nargs=2, default=(0.15, 0.40), help="borderline band for human checks")
    p.add_argument("--clusters", help="labelled-clusters.csv from labels.py apply, with {repo} in the path; "
                                      "results go to comparison-labelled/ and reliability-<tag>-labelled.*")
    args = p.parse_args()

    jobs = []
    if args.dirs:
        jobs.append(("selected", args.dirs, args.dirs[0].parent / "comparison"))
    else:
        for tag_dir in sorted(args.base.glob(f"*/{args.tag}")):
            dirs = runs_in(tag_dir)
            if len(dirs) >= 2:
                jobs.append((tag_dir.parent.name, dirs, tag_dir / "comparison"))
    if not jobs:
        raise SystemExit("No repository with at least two finished runs was found.")
    summaries = []
    for repo, dirs, out_dir in jobs:
        runs = [r for r in (load_run(d, d.name) for d in dirs) if r]
        compare = {}
        for spec in args.compare:
            label, pattern = spec.split("=", 1)
            folder = Path(pattern.replace("{repo}", repo))
            extra = [r for r in (load_run(d, f"{label}:{d.name}") for d in runs_in(folder)) if r] if folder.exists() else []
            if extra:
                compare[label] = extra
        clusters, border = cluster(runs, args.threshold, tuple(args.band))
        if args.clusters:
            lp = Path(args.clusters.replace("{repo}", repo))
            if not lp.exists():
                print(f"[{repo}] skipped: {lp} not found", file=sys.stderr)
                continue
            clusters, border = labelled_groups(runs, lp), []
            out_dir = out_dir.parent / "comparison-labelled"
        s = summarise(repo, runs, clusters, compare)
        s["item_matching"] = f"human-labelled ({args.clusters})" if args.clusters else "matcher only"
        write_repo(out_dir, s, clusters, border)
        summaries.append(s)
        print(f"[{repo}] {len(runs)} runs, {len(clusters)} clusters, mean pairwise F1 {s['mean_pairwise_f1']}, "
              f"window verdicts {list(s['verdicts']['window']['claude'].values())}")
    if not args.dirs:
        name = args.tag + ("-labelled" if args.clusters else "")
        write_overall(args.base, name, summaries)
        print(f"Wrote {args.base}/reliability-{name}.md, .csv and .json")


if __name__ == "__main__":
    main()
