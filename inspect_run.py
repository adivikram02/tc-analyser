#!/usr/bin/env python3
"""
Quick health check of one finished run, for deciding whether a prompt version is ready to freeze.

Usage:
    python inspect_run.py runs/resilience4j/v2-smoke/run-1
    python inspect_run.py runs/resilience4j/v2-smoke/run-1 --v1 ../prof-runs/runs/resilience4j
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import score


def load(path: Path, name: str):
    p = path / name
    return json.loads(p.read_text()) if p.exists() else {}


def describe(path: Path, title: str) -> dict:
    debt, credit, verdict, log = (load(path, n) for n in ("02-debt.json", "03-credit.json", "04-verdict.json", "run_log.json"))
    items = debt.get("items", []) + credit.get("items", [])
    phases = {p["phase"]: p for r in log.get("runs", []) for p in r.get("phases", [])}
    # not_yet_assessable items have no window count by definition (their benefit is outside git)
    nulls = sum(1 for i in items if score.freq(i)[1] is None and i.get("status") != "not_yet_assessable")
    nya = sum(1 for i in items if score.freq(i)[1] is None and i.get("status") == "not_yet_assessable")
    filled = len(score.rubric(debt.get("items", []), credit.get("items", []))["all_history"]
                 .get("all_history_filled_from_window", []))
    c_status = Counter(i.get("status") for i in credit.get("items", []))
    d_status = Counter(i.get("status") for i in debt.get("items", []))
    realised_share = c_status.get("realised", 0) / max(1, sum(c_status.values()))
    rub = score.rubric(debt.get("items", []), credit.get("items", []))  # always the current rubric, not the saved one
    print(f"\n== {title}: {path}")
    print(f"  items: {len(debt.get('items', []))} debt {dict(d_status)}, {len(credit.get('items', []))} credit {dict(c_status)}")
    print(f"  credit marked realised: {realised_share:.0%}")
    print(f"  items without a window count: {nulls} (plus {nya} not_yet_assessable, which need none)")
    print(f"  all-history counts filled from the window count: {filled}")
    print(f"  verdict (Claude): window {verdict.get('verdict_window')}, all history {verdict.get('verdict_all_history')}")
    print(f"  verdict (rubric): window {rub.get('window', {}).get('verdict')} ({rub.get('window', {}).get('balance')}), "
          f"all history {rub.get('all_history', {}).get('verdict')} ({rub.get('all_history', {}).get('balance')})")
    if verdict.get("override_reason"):
        print(f"  Claude's reason for differing from the rubric: {verdict['override_reason'][:300]}")
    a5, g, ic, q = (load(path, n) for n in ("05b-architecture.json", "05c-component-graph.json",
                                            "05d-item-components.json", "06c-quality.json"))
    if a5:
        unmapped = [x["id"] for x in ic.get("items", []) if not x.get("component_ids")]
        print(f"  architecture: {len(a5.get('components') or [])} components, {len(g.get('dependencies') or [])} "
              f"dependencies, {len(g.get('cycles') or [])} cycle(s), {len(g.get('hidden_coupling') or [])} hidden coupling "
              f"pair(s); items the program could not place: {len(unmapped)} {unmapped[:8]}")
    if q:
        corrected = [x.get("id") for x in load(path, "06a-effects.json").get("items", [])
                     if isinstance(x, dict) and x.get("component_note")]
        prim = Counter((x.get("primary_effect") or {}).get("characteristic")
                       for x in load(path, "06a-effects.json").get("items", []) if isinstance(x, dict))
        print(f"  trade-offs: decisions {q.get('decision_counts')}, debt that bought a quality {len(q.get('debt_buys_quality') or [])}, "
              f"credit that cost a quality {len(q.get('credit_costs_quality') or [])}, component corrections by Claude {len(corrected)}")
        print(f"  primary characteristics: {dict(prim.most_common())}")
    for name in ("debt", "credit", "verdict", "architecture", "effects", "tradeoffs"):
        p = phases.get(name)
        if not p:
            continue
        cov = p.get("coverage") or {}
        print(f"  {name:12} {(p.get('elapsed_seconds') or 0) / 60:5.1f} min, {p.get('num_turns')} turns, "
              f"${(p.get('total_cost_usd') or 0) + (p.get('repair_cost_usd') or 0):.2f}, blocked commands {p.get('permission_denials', '?')}, "
              f"repo files read {cov.get('repo_files_read', '?')}, repaired {p.get('repaired')}, "
              f"problems {len(p.get('validation_problems') or [])}, warnings {len(p.get('validation_warnings') or [])}, "
              f"models {p.get('models_used', '?')}, unchanged {p.get('repo_unchanged')}")
    maint = None
    if q:
        effs = [x for x in load(path, "06a-effects.json").get("items", []) if isinstance(x, dict)]
        maint = sum((x.get("primary_effect") or {}).get("characteristic") == "maintainability" for x in effs) / max(1, len(effs))
    unplaced = sum(1 for x in ic.get("items", []) if not x.get("component_ids")) if a5 else None
    return {"items": len(items), "realised_share": realised_share, "nulls": nulls, "maint": maint,
            "unplaced": unplaced, "n_items": len(items),
            "denials": sum(p.get("permission_denials") or 0 for p in phases.values())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--v1", type=Path, help="a v1 run folder of the same repository, for comparison")
    a = ap.parse_args()
    now = describe(a.run_dir, "this run")
    if a.v1:
        describe(a.v1, "v1 run")
    if now["items"] == 0:
        print("\nNo findings: this run did not complete. Check console.log and raw/last_error.txt in the run folder.")
        return
    print("\nReady-to-freeze checklist:")
    print(f"  [{'x' if now['denials'] <= 5 else ' '}] few blocked commands (found {now['denials']}; aim for 5 or fewer)")
    print(f"  [{'x' if now['nulls'] == 0 else ' '}] every item has a window count, or a reason (found {now['nulls']} without)")
    print(f"  [{'x' if now['realised_share'] < 0.8 else ' '}] credit 'realised' share below 80% (found {now['realised_share']:.0%})")
    if now["unplaced"] is not None:
        print(f"  [{'x' if now['unplaced'] <= 0.2 * now['n_items'] else ' '}] the program placed most items in a component "
              f"({now['unplaced']} of {now['n_items']} not placed; aim for at most 20%)")
    if now["maint"] is not None:
        print(f"  [{'x' if now['maint'] <= 0.7 else ' '}] primary effects are not mostly maintainability "
              f"({now['maint']:.0%}; above 70% suggests Claude defaulted to it, which the prompt forbids)")


if __name__ == "__main__":
    main()
