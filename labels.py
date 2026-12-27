#!/usr/bin/env python3
"""
Human labelling of matched items: inter-rater agreement, and applying the final labels.

match_runs.py writes, per repository, clusters.csv (the matcher's groups) and borderline.csv (pairs whose
similarity fell in the uncertain band). People fill in human_check_same_item and human_label_same_item.
This script is the only place those labels are read.

  agree   compare two labellers' copies of the same files: Cohen's kappa, raw agreement, and a CSV of
          every disagreement to discuss
  apply   turn the final (agreed) labels into labelled-clusters.csv, which match_runs.py and
          match_v3.py read with --clusters

How apply builds the labelled groups:
  1. start from the matcher's clusters
  2. an item marked "no" in clusters.csv leaves its cluster and becomes its own group
  3. every borderline pair marked "yes" is merged (connected groups are joined transitively)
  4. a borderline pair marked "no" whose two items still end up in one group is a conflict: the script
     stops and lists it, because only a person can say which item should leave (mark it "no" in clusters.csv)
  5. blank labels keep the matcher's decision, and are counted in the report
A labelled group may hold several items from one run: under the "part of = same item" rule, one run can
split a problem that another run reports as a single item. The statistics handle this (see match_runs.py).

Usage:
    python labels.py agree --a labels/{repo}/borderline-jayraj.csv --b labels/{repo}/borderline-aditya.csv \
                           --repos debezium dubbo --out labels/agreement
    python labels.py agree --a labels/{repo}/clusters-jayraj.csv --b labels/{repo}/clusters-aditya.csv \
                           --repos debezium dubbo --out labels/agreement
    python labels.py apply --clusters labels/{repo}/clusters-final.csv --borderline labels/{repo}/borderline-final.csv \
                           --out labels/{repo}/labelled-clusters.csv --repos debezium dubbo resilience4j zookeeper scikit-learn transformers
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

YES = {"yes", "y", "true", "1", "same"}
NO = {"no", "n", "false", "0", "different"}


def norm(v) -> str | None:
    v = (v or "").strip().lower()
    return "yes" if v in YES else "no" if v in NO else None


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as fh:  # utf-8-sig: Excel adds a byte-order mark
        return list(csv.DictReader(fh))


def label_col(rows: list[dict]) -> str:
    for c in ("human_label_same_item", "human_check_same_item"):
        if rows and c in rows[0]:
            return c
    raise SystemExit("No label column (human_label_same_item or human_check_same_item) in the file.")


def key(row: dict) -> tuple:
    if "id_a" in row:  # borderline.csv: the unordered pair
        return tuple(sorted([(row["run_a"], row["id_a"]), (row["run_b"], row["id_b"])]))
    return (row["cluster"], row["run"], row["item_id"])  # clusters.csv: one membership


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[c] * cb[c] for c in set(a) | set(b)) / (n * n)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else None


# ---------------------------------------------------------------- agree

def agree(args) -> None:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    all_a, all_b, report = [], [], []
    dis_rows = []
    for repo in args.repos:
        pa, pb = Path(args.a.replace("{repo}", repo)), Path(args.b.replace("{repo}", repo))
        if not pa.exists() or not pb.exists():
            print(f"[{repo}] skipped: {pa if not pa.exists() else pb} not found", file=sys.stderr)
            continue
        ra, rb = read(pa), read(pb)
        col = label_col(ra)
        if col == "human_check_same_item":  # single-item groups have nothing to judge; they would inflate agreement
            size = Counter(r["cluster"] for r in ra)
            ra = [r for r in ra if size[r["cluster"]] > 1]
        la = {key(r): (norm(r.get(col)), r) for r in ra}
        lb = {key(r): norm(r.get(col)) for r in rb}
        both, blank = [], 0
        for k, (x, row) in la.items():
            y = lb.get(k)
            if x is None or y is None:
                blank += 1
                continue
            both.append((x, y))
            if x != y:
                dis_rows.append({"repo": repo, **{c: row[c] for c in row if not c.startswith("human_")},
                                 "label_a": x, "label_b": y, "final_label": ""})
        xs, ys = [p[0] for p in both], [p[1] for p in both]
        all_a += xs
        all_b += ys
        report.append({"repo": repo, "file": pa.name, "rows_labelled_by_both": len(both),
                       "rows_skipped_blank_or_missing": blank,
                       "raw_agreement": round(sum(x == y for x, y in both) / len(both), 3) if both else None,
                       "cohen_kappa": cohen_kappa(xs, ys),
                       "yes_share_a": round(xs.count("yes") / len(xs), 3) if xs else None,
                       "yes_share_b": round(ys.count("yes") / len(ys), 3) if ys else None})
    overall = {"rows": len(all_a), "raw_agreement": round(sum(x == y for x, y in zip(all_a, all_b)) / len(all_a), 3)
               if all_a else None, "cohen_kappa": cohen_kappa(all_a, all_b)}
    stem = Path(args.a).stem.split("-")[0]  # "borderline" or "clusters"
    (out / f"agreement-{stem}.json").write_text(json.dumps({"per_repo": report, "overall": overall}, indent=2))
    if dis_rows:
        with (out / f"disagreements-{stem}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(dis_rows[0]))
            w.writeheader()
            w.writerows(dis_rows)
    for r in report:
        print(f"[{r['repo']}] {r['file']}: {r['rows_labelled_by_both']} rows, agreement {r['raw_agreement']}, "
              f"kappa {r['cohen_kappa']} (blank or missing: {r['rows_skipped_blank_or_missing']})")
    print(f"Overall: {overall['rows']} rows, agreement {overall['raw_agreement']}, Cohen's kappa {overall['cohen_kappa']}. "
          f"{len(dis_rows)} disagreements in {out}/disagreements-{stem}.csv")


# ---------------------------------------------------------------- apply

class DSU:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def apply_repo(clusters_path: Path, border_path: Path | None) -> tuple[list[dict], dict, list[str]]:
    crow = read(clusters_path)
    items = {}           # (run, id) -> row
    removed = []
    dsu = DSU()
    blank_c = 0
    by_cluster = defaultdict(list)
    for r in crow:
        it = (r["run"], r["item_id"])
        items[it] = r
        dsu.find(it)
        lab = norm(r.get("human_check_same_item"))
        if lab is None and int(r.get("found_in_runs") or 1) > 1:
            blank_c += 1
        if lab == "no":
            removed.append(it)
        else:
            by_cluster[r["cluster"]].append(it)
    for members in by_cluster.values():
        for m in members[1:]:
            dsu.union(m, members[0])
    merged, kept_no, blank_b, conflicts, cross_kind = [], [], 0, [], []
    brow = read(border_path) if border_path and border_path.exists() else []
    for r in brow:
        a, b = (r["run_a"], r["id_a"]), (r["run_b"], r["id_b"])
        lab = norm(r.get("human_label_same_item"))
        if a not in items or b not in items:
            conflicts.append(f"borderline pair {a} {b}: an item is not in clusters.csv (wrong file?)")
            continue
        if lab is None:
            blank_b += 1
            continue
        if lab == "yes":
            if items[a].get("kind") != items[b].get("kind"):
                cross_kind.append(f"{a} and {b} are marked the same item but one is debt and one is credit "
                                  f"(rule 3 says different); not merged")
                continue
            if dsu.find(a) != dsu.find(b):
                merged.append((a, b))
            dsu.union(a, b)
        else:
            kept_no.append((a, b))
    for a, b in kept_no:
        if dsu.find(a) == dsu.find(b):
            group = sorted(x for x in items if dsu.find(x) == dsu.find(a))
            listing = "; ".join(f"{r} {i} \"{(items[(r, i)].get('title') or '')[:60]}\"" for r, i in group)
            conflicts.append(f"{a[0]} {a[1]} and {b[0]} {b[1]} are marked different in borderline.csv, but they are still "
                             f"in one group: {listing}. In clusters.csv, mark 'no' on the item that does not belong "
                             f"(or change the borderline label).")
    groups = defaultdict(list)
    for it in items:
        groups[dsu.find(it)].append(it)
    out_rows = []
    lumped = 0
    for n, (root, members) in enumerate(sorted(groups.items(), key=lambda kv: (-len(kv[1]), sorted(kv[1]))), 1):
        runs = Counter(r for r, _ in members)
        lumped += any(v > 1 for v in runs.values())
        for run, iid in sorted(members):
            row = items[(run, iid)]
            out_rows.append({"cluster": n, "found_in_runs": len(runs), "run": run, "item_id": iid,
                             "kind": row.get("kind"), "title": row.get("title"),
                             "matcher_cluster": row.get("cluster"),
                             "removed_by_label": (run, iid) in removed})
    stats = {"items": len(items), "matcher_clusters": len({r["cluster"] for r in crow}), "labelled_clusters": len(groups),
             "items_removed_by_clusters_labels": len(removed), "merges_from_borderline_yes": len(merged),
             "borderline_yes": sum(norm(r.get("human_label_same_item")) == "yes" for r in brow),
             "borderline_no": len(kept_no), "borderline_blank": blank_b, "clusters_csv_blank_in_multi_run_clusters": blank_c,
             "groups_with_several_items_from_one_run": lumped, "conflicts": len(conflicts) + len(cross_kind)}
    return out_rows, stats, conflicts + cross_kind


def apply(args) -> None:
    failed = False
    summary = {}
    for repo in args.repos:
        cp = Path(args.clusters.replace("{repo}", repo))
        bp = Path(args.borderline.replace("{repo}", repo)) if args.borderline else None
        op = Path(args.out.replace("{repo}", repo))
        if not cp.exists():
            print(f"[{repo}] skipped: {cp} not found", file=sys.stderr)
            continue
        rows, stats, problems = apply_repo(cp, bp)
        summary[repo] = stats
        if problems:
            failed = True
            print(f"[{repo}] {len(problems)} conflict(s); nothing written. Fix the labels and run again:", file=sys.stderr)
            for p in problems:
                print(f"  - {p}", file=sys.stderr)
            continue
        op.parent.mkdir(parents=True, exist_ok=True)
        with op.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        (op.parent / (op.stem + "-report.json")).write_text(json.dumps(stats, indent=2))
        print(f"[{repo}] {stats['matcher_clusters']} matcher clusters -> {stats['labelled_clusters']} labelled; "
              f"{stats['merges_from_borderline_yes']} merges, {stats['items_removed_by_clusters_labels']} items moved out; "
              f"blank labels: {stats['borderline_blank']} borderline, {stats['clusters_csv_blank_in_multi_run_clusters']} "
              f"cluster rows -> {op}")
    if failed:
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(description="Read the human labels of matched items.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("agree", help="inter-rater agreement between two labellers")
    a.add_argument("--a", required=True, help="first labeller's file, with {repo} in the path")
    a.add_argument("--b", required=True, help="second labeller's file, with {repo} in the path")
    a.add_argument("--repos", nargs="+", required=True)
    a.add_argument("--out", default="labels/agreement")
    b = sub.add_parser("apply", help="build labelled-clusters.csv from the final labels")
    b.add_argument("--clusters", required=True, help="final labelled clusters.csv, with {repo} in the path")
    b.add_argument("--borderline", help="final labelled borderline.csv, with {repo} in the path")
    b.add_argument("--out", required=True, help="output labelled-clusters.csv, with {repo} in the path")
    b.add_argument("--repos", nargs="+", required=True)
    args = p.parse_args()
    agree(args) if args.cmd == "agree" else apply(args)


if __name__ == "__main__":
    main()
