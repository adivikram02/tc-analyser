"""Claude sometimes returns a sentence where the schema wants an object. The validator must report
that as a problem (which triggers the repair step), not crash."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_claude as rc

RAW = Path(__file__).resolve().parents[1] / "runs/resilience4j/v2.1-smoke/run-1/raw/credit.response.json"


def credit_item(**over):
    it = {"id": "C1", "kind": "credit", "status": "partial", "basis": "observed",
          "confidence_exists": "high", "confidence_impact": "high", "footprint": "small",
          "evidence": [{"file": "a.java", "lines": None, "commit": None, "note": "x"}],
          "frequency": {"kind": "cash_in", "raw_matches": {}, "classified": {"all": 1, "window": 1},
                        "bots_excluded": {}, "commits": []},
          "credit_test": {"upfront_cost": True, "makes_change_cheaper": True, "before_after": None},
          "tc_adr_category": next(iter(rc.TC_ADR)), "pays_down": []}
    it.update(over)
    return {"phase": "credit", "items": [it]}


def check(data, needle):
    problems, _ = rc.validate("credit", data)
    assert any(needle in p for p in problems), problems


check(credit_item(credit_test="A sentence instead of an object."), "credit_test")
check(credit_item(frequency="12 commits"), "frequency")
f = credit_item()["items"][0]["frequency"]
f["classified"] = "about 3"
check(credit_item(frequency=f), "classified")

# The real smoke-test answer (12 string credit_tests) must validate without raising.
if RAW.exists():
    data = rc.extract_json(json.loads(RAW.read_text()).get("result", ""))
    problems, _ = rc.validate("credit", data)
    assert sum("credit_test" in p for p in problems) == 12, problems
print("ok")
