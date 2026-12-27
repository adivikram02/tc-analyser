"""
Fixed rubric for the v2 verdict, plus helpers that read both v1 and v2 item formats.

Change (before freezing v2): a missing all-history count now falls back to the item's window
count, a lower bound, instead of counting as 0; the items filled this way are listed in the output.

The rubric is computed here, in Python, from the item fields, so it is exactly reproducible.
The verdict phase is given the same rubric and reports its own totals; comparing the two shows
whether Claude applied the rubric as written. Edit RUBRIC to change the weights; record any change
in the prompt log, because it changes every rubric verdict.
"""

from __future__ import annotations

import math

VERDICTS = ["clearly_in_debt", "leaning_debt", "balanced", "leaning_credit", "clearly_in_credit"]

RUBRIC_VERSION = "1.1"
# Rubric 1.1 changes from 1.0 (both raised by the v2 verdict phases):
#   - a missing all-history count falls back to the window count, a lower bound (see rubric_count);
#   - realised and partial items get the same frequency floor of 1 as potential and anticipated items, so an
#     investment that paid off before the window is not scored as zero.

RUBRIC = {
    "status": {
        "debt": {"realised": 1.0, "potential": 0.4},
        "credit": {"realised": 1.0, "partial": 0.6, "anticipated": 0.3, "not_yet_assessable": 0.0, "failed": 0.0,
                   # v1 statuses, so v1 runs can be scored for comparison
                   "potential": 0.3, "over_engineering": 0.0},
    },
    "footprint": {"small": 1.0, "medium": 2.0, "large": 3.0},
    "confidence": {"low": 0.5, "medium": 0.75, "high": 1.0},
    "min_frequency_factor_statuses": {"realised", "partial", "potential", "anticipated"},
    "thresholds": [(-0.6, "clearly_in_debt"), (-0.2, "leaning_debt"), (0.2, "balanced"), (0.6, "leaning_credit")],
}

# Coarse mapping used when comparing runs or prompt versions.
COARSE_STATUS = {
    "realised": "realised", "partial": "partial", "potential": "not_yet", "anticipated": "not_yet",
    "not_yet_assessable": "outside_git", "failed": "failed", "over_engineering": "failed",
}


def _obj(x) -> dict:
    """A field that should be an object, or {} when an answer gave a string or null instead."""
    return x if isinstance(x, dict) else {}


def freq(item: dict) -> tuple[int | None, int | None]:
    """(all_history, window) classified counts, for v2 or v1 items."""
    f = _obj(item.get("frequency"))
    if "classified" in f:
        c = _obj(f.get("classified"))
        return c.get("all"), c.get("window")
    return f.get("all_history_commits"), f.get("window_commits")


def raw_freq(item: dict) -> tuple[int | None, int | None]:
    f = _obj(item.get("frequency"))
    r = _obj(f.get("raw_matches"))
    return r.get("all"), r.get("window")


def evidence(item: dict) -> list[dict]:
    """The item's evidence as objects. A phase sometimes returns plain strings; keep them as notes."""
    out = []
    for e in item.get("evidence") or []:
        if isinstance(e, dict):
            out.append(e)
        elif e not in (None, ""):
            out.append({"file": None, "lines": None, "commit": None, "note": str(e)})
    return out


def rubric_count(item: dict, window: bool) -> tuple[int | None, bool]:
    """The classified count the rubric uses, and whether it was filled in.

    All history contains the window, so when the all-history count is missing (null) the window
    count is a lower bound for it and is used instead. Counting a missing value as 0 would
    silently drop the item from the all-history verdict.
    """
    a, w = freq(item)
    if window:
        return w, False
    if a is None and isinstance(w, (int, float)):
        return w, True
    return a, False


def commits(item: dict) -> list[str]:
    return [c for c in (_obj(item.get("frequency")).get("commits") or []) if isinstance(c, str)]


def _num(x) -> float:
    return float(x) if isinstance(x, (int, float)) else 0.0


def item_weight(item: dict, window: bool) -> float:
    kind = item.get("kind", "debt")
    status = item.get("status")
    s = RUBRIC["status"].get(kind, {}).get(status, 0.0)
    fp = RUBRIC["footprint"].get(item.get("footprint"), 1.0)
    conf = min(RUBRIC["confidence"].get(item.get("confidence_exists"), 0.5),
               RUBRIC["confidence"].get(item.get("confidence_impact"), 0.5))
    n = _num(rubric_count(item, window)[0])
    factor = math.log2(1 + n)
    if status in RUBRIC["min_frequency_factor_statuses"]:
        factor = max(factor, 1.0)
    return s * fp * conf * factor


def verdict_from_balance(b: float) -> str:
    for limit, name in RUBRIC["thresholds"]:
        if b <= limit if name in ("clearly_in_debt", "leaning_debt") else b < limit:
            return name
    return "clearly_in_credit"


def rubric(debt_items: list[dict], credit_items: list[dict]) -> dict:
    out = {}
    for name, window in (("window", True), ("all_history", False)):
        d = sum(item_weight(i, window) for i in debt_items)
        c = sum(item_weight(i, window) for i in credit_items)
        b = (c - d) / (c + d) if (c + d) else 0.0
        out[name] = {"debt_total": round(d, 2), "credit_total": round(c, 2), "balance": round(b, 3),
                     "verdict": verdict_from_balance(b)}
        if not window:
            out[name]["all_history_filled_from_window"] = [
                i.get("id") for i in debt_items + credit_items if rubric_count(i, False)[1]]
    return out


def steps_apart(a: str | None, b: str | None) -> int | None:
    if a in VERDICTS and b in VERDICTS:
        return abs(VERDICTS.index(a) - VERDICTS.index(b))
    return None
