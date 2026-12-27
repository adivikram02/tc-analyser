#!/usr/bin/env python3
"""
A stand-in for the `claude` command, for testing the v3J pipeline offline at no cost.

It reads the prompt from stdin, works out the phase, builds a schema-valid answer from the files the
prompt points to and the repository it runs in, and prints it as Claude Code's stream-json would.
The first architecture answer deliberately leaves one unit out, so the repair step is exercised.
The answers are mechanical, not analysis: they test the plumbing, never the research question.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

if "--version" in sys.argv:
    print("0.0.0 (mock claude)")
    sys.exit(0)

if "--add-dir" not in sys.argv:  # the login check in reliability.py
    print(json.dumps({"type": "result", "is_error": False, "result": "ok"}))
    sys.exit(0)
prompt = sys.stdin.read()
cwd = Path.cwd()


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout


def path_of(name):
    m = re.search(r"(/[^\s`]*" + re.escape(name) + r")", prompt)
    return Path(m.group(1)) if m else None


def run_dir():
    return Path(sys.argv[sys.argv.index("--add-dir") + 1])  # run_claude.py passes the run folder here


def ev(f=None, c=None, note="mock evidence"):
    return {"file": f, "lines": None, "commit": c, "note": note}


def emit(obj):
    print(json.dumps({"type": "system", "subtype": "init", "cwd": str(cwd)}))
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": json.dumps(obj),
                      "total_cost_usd": 0.0, "num_turns": 1, "session_id": "mock", "modelUsage": {"mock": {}}}))
    sys.exit(0)


repair = "could not be accepted" in prompt
rd = run_dir()
commits = git("log", "--no-merges", "--format=%h", "-n", "40").split()
am = json.loads((rd / "arch-metrics.json").read_text()) if (rd / "arch-metrics.json").exists() else None
main_files = sorted(am["file_unit"]) if am else [f for f in git("ls-files").split() if f.endswith((".java", ".py"))]

if "# Phase 2" in prompt or ('"phase": "debt"' in prompt and "Phase 3" not in prompt and not repair):
    items = []
    for n in range(1, 5):
        f = main_files[(n * 7) % len(main_files)]
        items.append({"id": f"D{n}", "kind": "debt", "decision_id": f"DEC-0{n}", "category": "design",
                      "title": f"Mock debt {n} in {Path(f).stem}", "description": "mock", "evidence": [ev(f)],
                      "basis": "observed", "confidence_exists": "high", "confidence_impact": "medium",
                      "status": "realised", "footprint": "medium",
                      "frequency": {"kind": "interest", "raw_matches": {"all": 4, "window": 2, "command": "git log"},
                                    "classified": {"all": 3, "window": 2, "method": "mock"},
                                    "bots_excluded": {"all": 0, "window": 0},
                                    "commits": commits[(n - 1) * 3:(n - 1) * 3 + 2]},
                      "impact": "mock"})
    emit({"phase": "debt", "prompt_version": "v3J", "decisions": [], "items": items, "suspected_unconfirmed": [],
          "self_check": []})

if "# Phase 3" in prompt:
    items = []
    for n in range(1, 4):
        f = main_files[(n * 11 + 3) % len(main_files)]
        items.append({"id": f"C{n}", "kind": "credit", "decision_id": "DEC-01" if n == 1 else f"DEC-1{n}",
                      "category": "design", "title": f"Mock credit {n}", "description": "mock",
                      "evidence": [ev(f)], "basis": "observed", "confidence_exists": "high",
                      "confidence_impact": "high", "status": "partial", "footprint": "small",
                      "frequency": {"kind": "cash_in", "raw_matches": {"all": 2, "window": 1, "command": "git log"},
                                    "classified": {"all": 1, "window": 1, "method": "mock"},
                                    "bots_excluded": {"all": 0, "window": 0}, "commits": [commits[20 + n]]},
                      "impact": "mock", "credit_test": {"upfront_cost": True, "makes_change_cheaper": True,
                                                        "before_after": None},
                      "tc_adr_category": "modularity", "pays_down": []})
    emit({"phase": "credit", "prompt_version": "v3J", "decisions": [], "items": items, "pairs": [],
          "suspected_unconfirmed": [], "self_check": []})

if "# Phase 4" in prompt:
    emit({"phase": "verdict", "prompt_version": "v3J", "verdict_window": "leaning_debt",
          "verdict_all_history": "balanced", "rubric": {}, "key_items": [], "self_assessment": {},
          "method_feedback": [], "self_check": []})

if "# Phase 5" in prompt or (repair and '"phase": "architecture"' in prompt):
    units = am["units"]
    groups = {}
    for u in units:
        key = u["path"].split("/")[0].split("-")[-1][:12] or "root"
        groups.setdefault(key, []).append(u["id"])
    buckets = list(groups.values())
    while len(buckets) > 8:  # merge the two smallest
        buckets.sort(key=len)
        buckets = [buckets[0] + buckets[1]] + buckets[2:]
    while len(buckets) < min(6, len(units)):
        buckets.sort(key=len)
        big = buckets.pop()
        buckets += [big[: len(big) // 2], big[len(big) // 2:]]
    comps = [{"id": f"K{i}", "name": f"component {i}", "responsibility": "mock grouping",
              "kind": ["core", "api", "extension", "integration", "infrastructure", "tooling"][i % 6],
              "units": sorted(b), "evidence": [ev(main_files[0])]} for i, b in enumerate(buckets, 1)]
    if not repair:
        comps[-1]["units"] = comps[-1]["units"][1:] or comps[-1]["units"]  # leave one unit out on purpose
    emit({"phase": "architecture", "prompt_version": "v3J", "components": comps, "grouping_rationale": "mock",
          "style": {"summary": "mock style", "basis": "inferred", "evidence": []},
          "rule_violations": [], "docs_vs_code": [], "suspected_unconfirmed": [], "self_check": []})

if "# Phase 6a" in prompt:
    ic = json.loads((rd / "05d-item-components.json").read_text())
    out = []
    for x in ic["items"]:
        debt = x["kind"] == "debt"
        prim = {"characteristic": "maintainability", "sub_characteristic": "modifiability",
                "direction": "harms" if debt else "supports", "mechanism": "mock", "basis": "observed",
                "confidence": "medium", "evidence": [ev(main_files[0])]}
        ce = {"characteristic": "compatibility" if debt else "performance_efficiency",
              "sub_characteristic": "co_existence" if debt else "time_behaviour",
              "direction": "supports" if debt else "harms", "mechanism": "mock",
              "basis": "inferred", "confidence": "low", "evidence": []}
        if x["id"].endswith("2"):  # some items have no counter-effect
            ce = None
        out.append({"id": x["id"], "component_ids": x["component_ids"], "component_note": None,
                    "primary_effect": prim, "counter_effect": ce,
                    "counter_effect_note": None if ce else "mock: checked commit messages, none found",
                    "secondary_effects": []})
    emit({"phase": "effects", "prompt_version": "v3J", "items": out, "suspected_unconfirmed": [], "self_check": []})

if "# Phase 6b" in prompt:
    ds = json.loads((rd / "06a-decisions.json").read_text())["decisions"]
    graph = json.loads((rd / "05c-component-graph.json").read_text())
    k = graph["components"][0]["id"]
    decs = []
    for d in ds:
        has_debt = bool(d["debt_ids"])
        decs.append({"decision_id": d["decision_id"], "intent": "deliberate" if d["decision_id"] == "DEC-01" else "not_evidenced",
                     "intent_evidence": [dict(ev(None, commits[0]), quote=" ".join(
                         git("log", "-1", "--format=%s", commits[0]).split()[:4]))] if d["decision_id"] == "DEC-01" else [],
                     "intent_note": None,
                     "repayment": {"cost_to_other_qualities": "mock", "gained_quality_still_needed": "unknown",
                                   "why": "mock"} if has_debt else None, "confidence": "low"})
    chars = ["functional_suitability", "performance_efficiency", "compatibility", "interaction_capability",
             "reliability", "security", "maintainability", "flexibility", "safety"]
    emit({"phase": "tradeoffs", "prompt_version": "v3J", "decisions": decs,
          "sensitivity_points": [{"component": k, "characteristic": "performance_efficiency", "description": "mock",
                                  "evidence": [ev(main_files[0])]}],
          "quality_profile": [{"characteristic": c, "assessable_from_repo": c in ("maintainability", "compatibility"),
                               "assessment": "mock"} for c in chars],
          "architecture_findings": ["mock one.", "mock two.", "mock three."],
          "uncovered_architecture_debt": [], "suspected_unconfirmed": [], "self_check": []})

print(json.dumps({"type": "result", "is_error": True, "result": "mock: unknown phase"}))
sys.exit(1)
