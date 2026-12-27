"""
v3J program step after Phase 6 (no AI): everything that follows from Claude's quality effects is
derived here instead of being written by Claude, so it can never contradict the effects.

  - per decision: which characteristics its items support and harm, whether it is a trade-off point
    (supports one characteristic and harms another, as in ATAM), and the trade-off type, combining that
    with Claude's evidence of intent (Phase 6b)
  - the weighted quality profile: rubric 1.1 item weights spread over each item's effects
  - component hotspots: rubric 1.1 item weights spread over each item's components

Rubric 1.1 itself (score.py) is unchanged, and none of this changes the verdict.
"""

from __future__ import annotations

from collections import defaultdict

import score

QUALITY_MODEL = "ISO/IEC 25010:2023"
CHARACTERISTICS = {
    "functional_suitability": ["functional_completeness", "functional_correctness", "functional_appropriateness"],
    "performance_efficiency": ["time_behaviour", "resource_utilization", "capacity"],
    "compatibility": ["co_existence", "interoperability"],
    "interaction_capability": ["appropriateness_recognizability", "learnability", "operability", "user_error_protection",
                               "user_engagement", "inclusivity", "user_assistance", "self_descriptiveness"],
    "reliability": ["faultlessness", "availability", "fault_tolerance", "recoverability"],
    "security": ["confidentiality", "integrity", "non_repudiation", "accountability", "authenticity", "resistance"],
    "maintainability": ["modularity", "reusability", "analysability", "modifiability", "testability"],
    "flexibility": ["adaptability", "scalability", "installability", "replaceability"],
    "safety": ["operational_constraint", "risk_identification", "fail_safe", "hazard_warning", "safe_integration"],
}
RUNTIME = {"performance_efficiency", "reliability", "security", "safety"}
PRIMARY_SHARE_WITH_SECONDARY = 0.5   # the primary effect carries half the item's weight when it has secondary effects


def effects_of(entry: dict) -> list[tuple[dict, float]]:
    """(effect, share of the item's weight) for one 06a item entry."""
    prim = entry.get("primary_effect") if isinstance(entry.get("primary_effect"), dict) else None
    sec = ([entry["counter_effect"]] if isinstance(entry.get("counter_effect"), dict) else []) + \
          [x for x in entry.get("secondary_effects") or [] if isinstance(x, dict)]
    out = []
    if prim:
        out.append((prim, PRIMARY_SHARE_WITH_SECONDARY if sec else 1.0))
    for x in sec:
        out.append((x, (1 - PRIMARY_SHARE_WITH_SECONDARY) / len(sec) if prim else 1.0 / len(sec)))
    return out


def derive(debt: list[dict], credit: list[dict], effects: dict, tradeoffs: dict | None,
           item_comp: dict | None = None) -> dict:
    items = {i.get("id"): i for i in debt + credit}
    entries = {e.get("id"): e for e in effects.get("items") or [] if isinstance(e, dict)}
    fallback_comp = {x["id"]: x.get("component_ids") or [] for x in (item_comp or {}).get("items", [])}

    # ---- quality profile
    prof = {c: {"supports": {"window": 0.0, "all_history": 0.0}, "harms": {"window": 0.0, "all_history": 0.0},
                "contributions": defaultdict(float)} for c in CHARACTERISTICS}
    for iid, it in items.items():
        w = {"window": score.item_weight(it, True), "all_history": score.item_weight(it, False)}
        for eff, share in effects_of(entries.get(iid, {})):
            ch, d = eff.get("characteristic"), eff.get("direction")
            if ch in prof and d in ("supports", "harms"):
                for k in w:
                    prof[ch][d][k] += w[k] * share
                prof[ch]["contributions"][(iid, d)] += w["window"] * share
    assess = {q.get("characteristic"): q for q in (tradeoffs or {}).get("quality_profile") or [] if isinstance(q, dict)}
    profile = []
    for ch, p in prof.items():
        contrib = sorted(p["contributions"].items(), key=lambda kv: -kv[1])
        profile.append({
            "characteristic": ch,
            "supports": {k: round(v, 3) for k, v in p["supports"].items()},
            "harms": {k: round(v, 3) for k, v in p["harms"].items()},
            "net": {k: round(p["supports"][k] - p["harms"][k], 3) for k in ("window", "all_history")},
            "most_supporting": [i for (i, d), _ in contrib if d == "supports"][:5],
            "most_harming": [i for (i, d), _ in contrib if d == "harms"][:5],
            "assessable_from_repo": assess.get(ch, {}).get("assessable_from_repo"),
            "assessment": assess.get(ch, {}).get("assessment"),
        })

    # ---- decisions
    by_dec = defaultdict(lambda: {"debt_ids": [], "credit_ids": []})
    for it in debt:
        by_dec[it.get("decision_id")]["debt_ids"].append(it.get("id"))
    for it in credit:
        by_dec[it.get("decision_id")]["credit_ids"].append(it.get("id"))
    claude_dec = {d.get("decision_id"): d for d in (tradeoffs or {}).get("decisions") or [] if isinstance(d, dict)}
    decisions = []
    for dec, ids in sorted(by_dec.items(), key=lambda kv: str(kv[0])):
        sup, harm = set(), set()
        for iid in ids["debt_ids"] + ids["credit_ids"]:
            for eff, _ in effects_of(entries.get(iid, {})):
                (sup if eff.get("direction") == "supports" else harm).add(eff.get("characteristic"))
        sup.discard(None)
        harm.discard(None)
        point = any(s != h for s in sup for h in harm)
        cd = claude_dec.get(dec, {})
        intent = cd.get("intent")
        ttype = ("deliberate" if intent == "deliberate" else "emergent") if point else "no_tradeoff"
        decisions.append({"decision_id": dec, **ids, "supports": sorted(sup), "harms": sorted(harm),
                          "tradeoff_point": point, "tradeoff_type": ttype, "intent": intent,
                          "intent_without_tradeoff_point": intent == "deliberate" and not point,
                          "intent_evidence": cd.get("intent_evidence"), "repayment": cd.get("repayment"),
                          "confidence": cd.get("confidence")})

    # ---- component hotspots
    hot = defaultdict(lambda: {"debt": {"window": 0.0, "all_history": 0.0}, "credit": {"window": 0.0, "all_history": 0.0},
                               "items": []})
    for iid, it in items.items():
        comps = entries.get(iid, {}).get("component_ids") or fallback_comp.get(iid) or ["unmapped"]
        kind = "debt" if it.get("kind") == "debt" else "credit"
        for c in comps:
            for k, win in (("window", True), ("all_history", False)):
                hot[c][kind][k] += score.item_weight(it, win) / len(comps)
            hot[c]["items"].append(iid)
    hotspots = []
    for c, h in hot.items():
        row = {"component": c, "items": h["items"]}
        for k in ("window", "all_history"):
            d, cr = h["debt"][k], h["credit"][k]
            row[k] = {"debt": round(d, 3), "credit": round(cr, 3),
                      "balance": round((cr - d) / (cr + d), 3) if cr + d else 0.0}
        hotspots.append(row)
    hotspots.sort(key=lambda r: -(r["window"]["debt"] + r["window"]["credit"]))

    counts = {t: sum(d["tradeoff_type"] == t for d in decisions) for t in ("deliberate", "emergent", "no_tradeoff")}
    return {"quality_model": QUALITY_MODEL, "rubric_version": score.RUBRIC_VERSION,
            "weights": {"item": "rubric 1.1 item weight (score.item_weight), window and all history",
                        "effects": f"primary effect {PRIMARY_SHARE_WITH_SECONDARY} and the rest split equally over "
                                   f"secondary effects; primary alone carries 1.0",
                        "components": "item weight split equally over the item's components"},
            "profile": profile, "decisions": decisions, "decision_counts": counts,
            "tradeoff_points": sum(d["tradeoff_point"] for d in decisions),
            "hotspots": hotspots,
            "debt_buys_quality": sorted(i for i, e in entries.items() if items.get(i, {}).get("kind") == "debt"
                                        and _bought_or_cost(e, "supports")),
            "credit_costs_quality": sorted(i for i, e in entries.items() if items.get(i, {}).get("kind") == "credit"
                                           and _bought_or_cost(e, "harms"))}


def _bought_or_cost(entry: dict, direction: str) -> bool:
    """v3.1 answers the question in counter_effect; v3J answers it only through secondary effects."""
    if "counter_effect" in entry:
        ce = entry["counter_effect"]
        return isinstance(ce, dict) and ce.get("direction") == direction
    return any(x.get("direction") == direction for x, _ in effects_of(entry))
