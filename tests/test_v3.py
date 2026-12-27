"""Offline tests for the v3J additions. Run: python3 tests/test_v3.py (needs git, no network, no Claude)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import arch
import archmetrics
import match_v3
import quality
import run_claude as rc


def sh(repo, *cmd, env=None):
    subprocess.run(cmd, cwd=repo, check=True, capture_output=True, env=env)


def write(repo: Path, rel: str, text: str):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def commit(repo, msg, author="Dev One <dev@x>"):
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "-m", msg, "--author", author,
       "--date", "2026-06-01T00:00:00")


def java_fixture(root: Path) -> Path:
    repo = root / "jrepo"
    repo.mkdir()
    sh(repo, "git", "init", "-q")
    write(repo, "pom.xml", "<project><artifactId>parent</artifactId><modules><module>api</module></modules></project>")
    write(repo, "api/pom.xml", "<project><parent><artifactId>parent</artifactId></parent><artifactId>demo-api</artifactId></project>")
    write(repo, "core/pom.xml", "<project><artifactId>demo-core</artifactId><dependencies><dependency><groupId>g</groupId>"
                                "<artifactId>demo-api</artifactId></dependency></dependencies></project>")
    write(repo, "ext/pom.xml", "<project><artifactId>demo-ext</artifactId><dependencies><dependency>"
                               "<artifactId>demo-core</artifactId></dependency><dependency><artifactId>demo-api"
                               "</artifactId><scope>test</scope></dependency></dependencies></project>")
    write(repo, "api/src/main/java/org/demo/api/Api.java", "package org.demo.api;\nimport org.demo.core.Engine;\npublic interface Api {}\n")
    write(repo, "core/src/main/java/org/demo/core/Engine.java",
          "package org.demo.core;\nimport org.demo.api.Api;\nimport io.netty.buffer.ByteBuf;\nimport java.util.List;\npublic class Engine {}\n")
    write(repo, "core/src/main/java/org/demo/core/util/Helper.java", "package org.demo.core.util;\nimport static org.demo.core.Engine.run;\nclass Helper {}\n")
    write(repo, "ext/src/main/java/org/demo/ext/Plugin.java", "package org.demo.ext;\nimport org.demo.core.*;\nimport org.demo.api.Api.Inner;\nclass Plugin {}\n")
    write(repo, "core/src/test/java/org/demo/core/EngineTest.java", "package org.demo.core;\nimport org.demo.ext.Plugin;\nclass EngineTest {}\n")
    write(repo, "demo-examples/src/main/java/Ex.java", "class Ex {}\n")
    commit(repo, "initial")
    for k in range(6):  # core and ext change together six times (ext imports core, so the coupling is not hidden)
        write(repo, f"core/src/main/java/org/demo/core/Engine.java",
              f"package org.demo.core;\nimport org.demo.api.Api;\nimport io.netty.buffer.ByteBuf;\npublic class Engine {{ int v = {k}; }}\n")
        write(repo, "ext/src/main/java/org/demo/ext/Plugin.java", f"package org.demo.ext;\nimport org.demo.core.*;\nimport org.demo.api.Api.Inner;\nclass Plugin {{ int v = {k}; }}\n")
        commit(repo, f"change {k}")
    write(repo, "api/src/main/java/org/demo/api/Api.java", "package org.demo.api;\nimport org.demo.core.Engine;\npublic interface Api { }\n")
    write(repo, "core/src/main/java/org/demo/core/Engine.java", "package org.demo.core;\nimport org.demo.api.Api;\nimport io.netty.buffer.ByteBuf;\npublic class Engine { }\n")
    commit(repo, "bot bump", author="dependabot[bot] <b@x>")
    return repo


def inventory_for(repo: Path, out: Path, lang: str) -> Path:
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out.mkdir(parents=True, exist_ok=True)
    (out / "inventory.json").write_text(json.dumps({
        "meta": {"source": str(repo), "head_commit": head, "head_short": head[:8],
                 "window": {"since": "2024-01-01", "until": "2027-01-01"}},
        "language": {"primary": lang}, "history": {"authors": {"bots": []}}}))
    return out


def test_java(root):
    repo = java_fixture(root)
    run = inventory_for(repo, root / "jrun", "java")
    am = archmetrics.run(run, repo)
    paths = {u["path"]: u["id"] for u in am["units"]}
    assert set(paths) == {"api", "core", "ext"}, paths            # tests and demo modules are not main source
    edges = {(d["from"], d["to"]): d for d in am["dependencies"]}
    api, core, ext = paths["api"], paths["core"], paths["ext"]
    assert (api, core) in edges and (core, api) in edges           # a cycle
    assert edges[(core, api)]["declared"] is True                  # core's pom declares demo-api
    assert edges[(api, core)]["declared"] is False                 # api imports core without declaring it
    assert (ext, core) in edges and (ext, api) in edges            # wildcard package import and nested class import
    assert edges[(ext, api)]["declared"] is False                  # declared only in test scope, so not declared
    assert any(x["name"] == "io.netty" for x in am["external"])
    assert am["change"]["stats"]["bot_commits_skipped"] == 1
    groups = {"components": [{"id": "K1", "units": [api]}, {"id": "K2", "units": [core]}, {"id": "K3", "units": [ext]}]}
    g = arch.component_graph(am, groups)
    assert g["cycles"] and set(g["cycles"][0]["components"]) == {"K1", "K2"}
    assert any(set(c["components"]) == {"K2", "K3"} and not c["hidden"] for c in g["change_coupling"])
    items = [{"id": "D1", "kind": "debt", "evidence": [{"file": "core/src/test/java/org/demo/core/EngineTest.java"}]},
             {"id": "D2", "kind": "debt", "evidence": [{"file": "ext/pom.xml"}]},
             {"id": "C1", "kind": "credit", "evidence": [{"file": "nowhere/x.txt"}]}]
    ic = {x["id"]: x for x in arch.item_components(items, am, groups, repo)["items"]}
    assert ic["D1"]["component_ids"] == ["K2"], ic["D1"]
    assert ic["D2"]["component_ids"] == ["K3"], ic["D2"]
    assert ic["C1"]["component_ids"] == [] and ic["C1"]["basis"] == "unmapped"


def test_python(root):
    repo = root / "prepo"
    repo.mkdir()
    sh(repo, "git", "init", "-q")
    write(repo, "pkg/__init__.py", "")
    write(repo, "pkg/base.py", "import numpy as np\n")
    write(repo, "pkg/models/__init__.py", "from ..base import thing\nfrom . import linear\n")
    write(repo, "pkg/models/linear.py", "from pkg.utils.helpers import f\nimport os\n")
    write(repo, "pkg/utils/__init__.py", "")
    write(repo, "pkg/utils/helpers.py", "from pkg import base\n")
    write(repo, "pkg/models/tests/test_linear.py", "import pkg.models\n")
    write(repo, "setup.py", "import setuptools\n")
    commit(repo, "initial")
    run = inventory_for(repo, root / "prun", "python")
    am = archmetrics.run(run, repo)
    paths = {u["path"]: u["id"] for u in am["units"]}
    assert set(paths) == {"pkg", "pkg/models", "pkg/utils"}, paths
    e = {(d["from"], d["to"]) for d in am["dependencies"]}
    assert (paths["pkg/models"], paths["pkg"]) in e           # relative import ..base
    assert (paths["pkg/models"], paths["pkg/utils"]) in e     # absolute import
    assert (paths["pkg/utils"], paths["pkg"]) in e
    assert [x["name"] for x in am["external"]] == ["numpy"]   # os is standard library, setup.py is not main source


def test_split():
    fu = {f"m/src/main/java/org/a/{d}/F{i}.java": "m" for d in ("x", "y") for i in range(80)}
    fu.update({f"n/N{i}.java": "n" for i in range(10)})
    notes = []
    out = archmetrics.split_large(dict(fu), notes)
    assert set(out.values()) == {"m/src/main/java/org/a/x", "m/src/main/java/org/a/y", "n"}, set(out.values())


def eff(ch, sub, d, basis="observed", conf="high", ev=True):
    return {"characteristic": ch, "sub_characteristic": sub, "direction": d, "mechanism": "m", "basis": basis,
            "confidence": conf, "evidence": [{"file": "a.java", "lines": None, "commit": None, "note": "n"}] if ev else []}


def test_validators():
    p, _ = rc.validate("architecture", {"phase": "architecture", "components": [
        {"id": "K1", "name": "a", "responsibility": "r", "kind": "core", "units": ["U1", "U2"], "evidence": [{"file": "x"}]},
        {"id": "K2", "name": "b", "responsibility": "r", "kind": "api", "units": ["U2"], "evidence": ["text"]}],
        "style": {"summary": "s", "basis": "observed"}, "self_check": []}, ctx={"units": ["U1", "U2", "U3"], "min_components": 2})
    joined = " | ".join(p)
    assert "U2 is in both" in joined and "U3" in joined and "plain strings" in joined, p

    ctx = {"item_kinds": {"D1": "debt", "C1": "credit"}, "component_ids": ["K1"]}
    good = {"phase": "effects", "self_check": [], "items": [
        {"id": "D1", "component_ids": ["K1"], "primary_effect": eff("maintainability", "modifiability", "harms"),
         "counter_effect": eff("compatibility", "co_existence", "supports"), "counter_effect_note": None,
         "secondary_effects": []},
        {"id": "C1", "component_ids": [], "primary_effect": eff("maintainability", "modularity", "supports"),
         "counter_effect": None, "counter_effect_note": "checked the abstraction's call path; no cost found",
         "secondary_effects": [eff("performance_efficiency", "time_behaviour", "harms", "inferred", "low", False)]}]}
    assert rc.validate("effects", good, ctx=ctx)[0] == []
    bad = json.loads(json.dumps(good))
    bad["items"][0]["primary_effect"]["direction"] = "supports"
    bad["items"][1]["secondary_effects"][0]["confidence"] = "medium"       # runtime, no evidence, not low
    bad["items"][1]["primary_effect"]["sub_characteristic"] = "time_behaviour"
    joined = " | ".join(rc.validate("effects", bad, ctx=ctx)[0])
    assert "must be 'harms'" in joined and "inferred' with confidence 'low'" in joined and "sub_characteristic" in joined, joined

    # v3.1: the counter-effect is required, in the right direction, and a null needs a note
    bad = json.loads(json.dumps(good))
    del bad["items"][0]["counter_effect"]
    bad["items"][1]["counter_effect_note"] = ""
    joined = " | ".join(rc.validate("effects", bad, ctx=ctx)[0])
    assert "counter_effect is missing" in joined and "counter_effect_note must say" in joined, joined
    bad = json.loads(json.dumps(good))
    bad["items"][0]["counter_effect"]["direction"] = "harms"
    bad["items"][0]["primary_effect"]["evidence"] = [{"file": "runs/x/v3.1/run-1/arch-units.md", "lines": None,
                                                      "commit": None, "note": "n"}]
    joined = " | ".join(rc.validate("effects", bad, ctx=ctx)[0])
    assert "counter_effect of a debt item must be 'supports'" in joined and "this tool's files" in joined, joined

    tctx = {"decision_ids": ["DEC-01", "DEC-02"], "decisions_with_debt": ["DEC-01"], "component_ids": ["K1"]}
    chars = list(quality.CHARACTERISTICS)
    t = {"phase": "tradeoffs", "self_check": [], "architecture_findings": ["a", "b", "c"],
         "decisions": [{"decision_id": "DEC-01", "intent": "deliberate", "intent_evidence": [], "repayment": None,
                        "confidence": "low"}],
         "quality_profile": [{"characteristic": c, "assessable_from_repo": True} for c in chars[:8]]}
    joined = " | ".join(rc.validate("tradeoffs", t, ctx=tctx)[0])
    assert "intent_evidence: evidence is empty" in joined and "DEC-02" in joined and "repayment" in joined \
        and "nine characteristics" in joined, joined


def test_intent_quote(root):
    (root / "q").mkdir()
    repo = java_fixture(root / "q")
    head = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%h"], capture_output=True, text=True).stdout.strip()
    assert rc.quote_found(repo, head, None, "bot bump") is True            # commit message
    assert rc.quote_found(repo, None, "core/pom.xml", "<artifactId>demo-core") is True   # file at HEAD
    assert rc.quote_found(repo, head, None, "we chose this on purpose") is False
    assert rc.quote_found(repo, head, None, "bot ... bump") is True         # an ellipsis joins quoted parts
    chars = list(quality.CHARACTERISTICS)
    base = {"phase": "tradeoffs", "self_check": [], "architecture_findings": ["a", "b", "c"],
            "quality_profile": [{"characteristic": c, "assessable_from_repo": True} for c in chars]}
    tctx = {"decision_ids": ["DEC-01"], "decisions_with_debt": [], "component_ids": [], "repo": repo}
    dec = lambda q: dict(base, decisions=[{"decision_id": "DEC-01", "intent": "deliberate", "repayment": None,
                                           "confidence": "low", "intent_evidence": [{"commit": head, "file": None,
                                           "lines": None, "quote": q, "note": "n"}]}])
    probs = rc.validate("tradeoffs", dec("deliberately chose the shortcut"), ctx=tctx)[0]
    assert any("was not found" in p for p in probs), probs
    probs = rc.validate("tradeoffs", dec("bump"), ctx=tctx)[0]
    assert any("at least 3 words" in p for p in probs), probs


def test_quality():
    debt = [{"id": "D1", "kind": "debt", "decision_id": "DEC-01", "status": "realised", "footprint": "medium",
             "confidence_exists": "high", "confidence_impact": "high", "frequency": {"classified": {"all": 3, "window": 3}}}]
    credit = [{"id": "C1", "kind": "credit", "decision_id": "DEC-02", "status": "realised", "footprint": "small",
               "confidence_exists": "high", "confidence_impact": "high", "frequency": {"classified": {"all": 1, "window": 1}}}]
    effects = {"items": [
        {"id": "D1", "component_ids": ["K1"], "primary_effect": eff("maintainability", "modifiability", "harms"),
         "secondary_effects": [eff("compatibility", "co_existence", "supports")]},
        {"id": "C1", "component_ids": ["K2"], "primary_effect": eff("maintainability", "modularity", "supports"),
         "secondary_effects": []}]}
    q = quality.derive(debt, credit, effects, {"decisions": [{"decision_id": "DEC-01", "intent": "not_evidenced"}]})
    d = {x["decision_id"]: x for x in q["decisions"]}
    assert d["DEC-01"]["tradeoff_point"] and d["DEC-01"]["tradeoff_type"] == "emergent"
    assert not d["DEC-02"]["tradeoff_point"] and d["DEC-02"]["tradeoff_type"] == "no_tradeoff"
    prof = {p["characteristic"]: p for p in q["profile"]}
    w = rc.score.item_weight(debt[0], True)
    assert abs(prof["maintainability"]["harms"]["window"] - round(w * 0.5, 3)) < 1e-6   # primary carries half
    assert abs(prof["maintainability"]["supports"]["window"] - round(rc.score.item_weight(credit[0], True), 3)) < 1e-6
    assert q["debt_buys_quality"] == ["D1"] and q["credit_costs_quality"] == []


def test_ari():
    a = {f"f{i}": "A" if i < 5 else "B" for i in range(10)}
    relabelled = {k: {"A": "X", "B": "Y"}[v] for k, v in a.items()}
    assert match_v3.ari(a, relabelled) == 1.0
    mixed = {f"f{i}": "X" if i % 2 else "Y" for i in range(10)}
    assert match_v3.ari(a, mixed) < 0.2
    assert match_v3.best_match_jaccard(a, relabelled) == 1.0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        test_java(root)
        test_python(root)
        test_intent_quote(root)
    test_split()
    test_validators()
    test_quality()
    test_ari()
    print("all v3J tests passed")
