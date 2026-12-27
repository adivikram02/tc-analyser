"""Offline tests for labels.py and the labelled statistics in match_runs.py. Run: python3 tests/test_labels.py"""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import labels
import match_runs


def write(path, header, rows):
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


CH = ["cluster", "found_in_runs", "run", "item_id", "kind", "status", "category", "title", "evidence_files",
      "window_count", "human_check_same_item"]
BH = ["similarity", "matched_by_tool", "run_a", "id_a", "title_a", "run_b", "id_b", "title_b", "file_overlap",
      "text_similarity", "human_label_same_item"]


def clusters(tmp, check_d3=""):
    p = tmp / "clusters.csv"
    write(p, CH, [
        [1, 3, "run-1", "D1", "debt", "", "", "leaks", "", "", "yes"],
        [1, 3, "run-2", "D1", "debt", "", "", "leaks", "", "", "yes"],
        [1, 3, "run-3", "D1", "debt", "", "", "leaks", "", "", "yes"],
        [2, 2, "run-1", "C1", "credit", "", "", "SPI", "", "", "yes"],
        [2, 2, "run-2", "C1", "credit", "", "", "SPI", "", "", check_d3],
        [3, 1, "run-3", "C2", "credit", "", "", "registry SPI", "", "", ""],
        [4, 1, "run-3", "C3", "credit", "", "", "serialization SPI", "", "", ""],
        [5, 1, "run-2", "D2", "debt", "", "", "ByteBuf leaks", "", "", ""],
        [6, 1, "run-3", "D2", "debt", "", "", "ByteBuf refcount leaks", "", "", ""],
    ])
    return p


def test_apply():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        cp = clusters(tmp)
        bp = tmp / "borderline.csv"
        write(bp, BH, [
            [0.17, False, "run-2", "D2", "", "run-3", "D2", "", 0, 0.2, "yes"],     # missed match -> merged
            [0.22, False, "run-1", "C1", "", "run-3", "C2", "", 0, 0.2, "yes"],     # part of -> merged
            [0.21, False, "run-1", "C1", "", "run-3", "C3", "", 0, 0.2, "Yes "],    # part of -> merged (one run lumps)
            [0.18, False, "run-1", "D1", "", "run-3", "C3", "", 0, 0.2, ""],        # blank: keep matcher decision
        ])
        rows, stats, problems = labels.apply_repo(cp, bp)
        assert not problems, problems
        g = {}
        for r in rows:
            g.setdefault(r["cluster"], set()).add((r["run"], r["item_id"]))
        groups = list(g.values())
        assert {("run-2", "D2"), ("run-3", "D2")} in groups
        assert {("run-1", "C1"), ("run-2", "C1"), ("run-3", "C2"), ("run-3", "C3")} in groups
        assert stats["merges_from_borderline_yes"] == 3 and stats["borderline_blank"] == 1
        assert stats["groups_with_several_items_from_one_run"] == 1

        # an item marked "no" in clusters.csv leaves its group
        cp = clusters(tmp, check_d3="no")
        rows, stats, problems = labels.apply_repo(cp, None)
        assert stats["items_removed_by_clusters_labels"] == 1
        own = [r for r in rows if (r["run"], r["item_id"]) == ("run-2", "C1")][0]
        assert sum(1 for r in rows if r["cluster"] == own["cluster"]) == 1

        # a "no" pair that is still joined is a conflict, and debt is never merged with credit
        cp = clusters(tmp)
        write(bp, BH, [[0.35, True, "run-1", "D1", "", "run-2", "D1", "", 0, 0.3, "no"],
                       [0.2, False, "run-2", "D2", "", "run-3", "C3", "", 0, 0.2, "yes"]])
        _, _, problems = labels.apply_repo(cp, bp)
        assert len(problems) == 2 and "still in one group" in problems[0] and "debt" in problems[1], problems


def test_agree():
    assert labels.cohen_kappa(["yes", "no", "yes", "no"], ["yes", "no", "yes", "no"]) == 1.0
    assert labels.cohen_kappa(["yes", "yes", "no", "no"], ["yes", "no", "yes", "no"]) == 0.0
    assert labels.norm(" Yes") == "yes" and labels.norm("N") == "no" and labels.norm("") is None


def test_f1_with_lumped_groups():
    # run-1 reports one SPI item, run-2 splits it into two: with the labelled group, all three items are matched
    a = [{"_run": "run-1", "id": "C1", "kind": "credit"}]
    b = [{"_run": "run-2", "id": "C1", "kind": "credit"}, {"_run": "run-2", "id": "C2", "kind": "credit"}]
    runs = [{"label": "run-1", "items": a, "verdict": {}, "rubric": {}, "cost": 0, "minutes": 0, "denials": 0, "files_read": 0},
            {"label": "run-2", "items": b, "verdict": {}, "rubric": {}, "cost": 0, "minutes": 0, "denials": 0, "files_read": 0}]
    for it in a + b:
        it["_cluster"] = 1
    s = match_runs.summarise("x", runs, [a + b], {})
    assert s["pairwise"][0]["f1"] == 1.0, s["pairwise"]
    assert s["items"]["all"]["clusters_with_several_items_from_one_run"] == 1
    assert s["items"]["all"]["status_compared_on_clusters"] == 0   # per-item fields are not compared on lumped groups


if __name__ == "__main__":
    test_apply()
    test_agree()
    test_f1_with_lumped_groups()
    print("all labelling tests passed")
