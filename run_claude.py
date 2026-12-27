#!/usr/bin/env python3
"""
Phases 2-6 of the technical debt / technical credit analysis, run through Claude Code headless mode.

v3J adds three phases after the verdict, without changing phases 2-4 (their prompts are the v2.1 prompts
with only the version label changed):
  - architecture (Phase 5): Claude groups the units measured by archmetrics.py into components and names
    them; arch.py then computes the component graph and maps items to components (05c, 05d)
  - effects (Phase 6a): one primary and up to three secondary ISO/IEC 25010 effects per item
  - tradeoffs (Phase 6b): evidence of intent, repayment, sensitivity points, assessability, findings;
    quality.py derives trade-off points, the quality profile and hotspots (06c)

v2 changes:
  - shared rules go in a system prompt (--append-system-prompt-file); the user prompt holds only the task
  - the model is pinned (default claude-opus-5-5); the model actually used is recorded
  - every tool call is logged (--output-format stream-json), giving coverage figures and blocked commands
  - more read-only tools are allowed (sort, uniq, head, tail, cut, paste, tr, comm, bc, grep)
  - validation rejects missing counts without a reason, checks status thresholds against listed
    commits, and flags commits used by more than one item
  - the fixed rubric verdict is computed from the items (score.py) and saved next to Claude's verdict

Usage:
    python run_claude.py runs/yolov5 --repo ~/ra-tech-credit/yolov5
    python run_claude.py runs/yolov5 --phases debt
    python run_claude.py runs/yolov5 --phases architecture,effects,tradeoffs   # only the v3J phases
    python run_claude.py runs/yolov5 --prompts prompts/v2.1 --phases debt,credit,verdict   # exactly v2.1
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import arch
import archmetrics
import quality
import score

HERE = Path(__file__).resolve().parent
PROMPT_VERSION = "v3.1"
DEFAULT_PROMPTS = HERE / "prompts" / "v3.1"
MAX_REPAIRS = 2  # v3.1: a second repair round when problems remain after the first
DEFAULT_MODEL = "claude-opus-5-5"
TIMEOUT_SECONDS = 75 * 60
MIN_INTEREST = 2     # debt "realised" needs at least this many listed interest commits
MIN_CASHIN = 3       # credit "realised" needs at least this many listed cash-in commits

PHASES = {
    "debt": {"file": "02-debt.md", "out": "02-debt.json"},
    "credit": {"file": "03-credit.md", "out": "03-credit.json"},
    "verdict": {"file": "04-verdict.md", "out": "04-verdict.json"},
    "architecture": {"file": "05-architecture.md", "out": "05b-architecture.json"},
    "effects": {"file": "06a-effects.md", "out": "06a-effects.json"},
    "tradeoffs": {"file": "06b-tradeoffs.md", "out": "06b-tradeoffs.json"},
}
NEEDS = {"credit": ["02-debt.json"], "verdict": ["02-debt.json", "03-credit.json"],
         "architecture": [], "effects": ["02-debt.json", "03-credit.json", "05b-architecture.json"],
         "tradeoffs": ["02-debt.json", "03-credit.json", "04-verdict.json", "06a-effects.json"]}
DEFAULT_PHASES = "debt,credit,verdict,architecture,effects,tradeoffs"
COMPONENT_KINDS = {"core", "api", "extension", "integration", "infrastructure", "tooling", "other"}
MAX_COMPONENTS = 15
MAX_SECONDARY_EFFECTS = 2  # v3.1: plus the required counter_effect
TOOL_FILES = re.compile(r"(^|/)(arch-units\.md|arch-metrics\.json|inventory\.(json|md)|0[2-6][a-d]?-[\w-]+\.json|run_log\.json)$"
                        r"|(^|/)runs/[^/]+/[^/]+/run-\d+/")
QUOTE_MIN_WORDS = 3
MAX_SENSITIVITY_POINTS = 5

READ_ONLY_GIT = ["log", "show", "grep", "ls-files", "rev-list", "rev-parse", "blame", "diff", "shortlog", "cat-file"]
TEXT_TOOLS = ["wc", "ls", "grep", "sort", "uniq", "head", "tail", "cut", "paste", "tr", "comm", "bc"]
DEFAULT_TOOLS = ",".join(["Read", "Grep", "Glob"] + [f"Bash({t}:*)" for t in TEXT_TOOLS]
                         + [f"Bash(git {c}:*)" for c in READ_ONLY_GIT])

DOMAIN = {
    "python": {
        "debt": '- "ml": machine-learning debt from Sculley et al. (2015): glue code, pipeline jungles, '
                'dead experimental code paths, configuration debt and hidden data dependencies',
        "credit": '- "ml": machine-learning credit: reproducibility of results, experiment-tracking integrations, '
                  'configuration that makes experiments cheap, and tools such as automatic batch sizing or hyperparameter search',
    },
    "java": {
        "debt": '- "systems": distributed-systems debt: error-handling shortcuts, concurrency workarounds, '
                'hardcoded configuration, and missing retry or timeout handling',
        "credit": '- "systems": distributed-systems credit: resilience patterns (retries, circuit breakers, timeouts), '
                  'observability (logging, metrics, tracing), versioned APIs and externalised configuration',
    },
}

LEVELS = {"low", "medium", "high"}
FOOTPRINTS = {"small", "medium", "large"}
STATUS = {"debt": {"realised", "potential"},
          "credit": {"realised", "partial", "anticipated", "not_yet_assessable", "failed"}}
FREQ_KINDS = {"interest", "cash_in", "adoption", "proxy"}
TC_ADR = {"abstraction", "modularity", "api-stability", "automation", "compliance-readiness",
          "knowledge-preservation", "configurability", "observability", "reusability"}
ITEM_KEYS = ["id", "kind", "decision_id", "category", "title", "description", "evidence", "basis",
             "confidence_exists", "confidence_impact", "status", "frequency", "footprint", "impact"]


# ---------------------------------------------------------------- prompts

def fill(text: str, values: dict) -> str:
    # Plain replacement rather than str.format, because the templates contain JSON braces.
    for k, v in values.items():
        text = text.replace(k, v)
    return text


def prompt_values(run_dir: Path, inventory: dict) -> dict:
    meta = inventory["meta"]
    lang = inventory["language"]["primary"]
    domain = DOMAIN.get(lang, {"debt": "", "credit": ""})
    bots = inventory.get("history", {}).get("authors", {}).get("bots") or []
    return {
        "{head_short}": meta["head_short"],
        "{window_since}": meta["window"]["since"],
        "{window_until}": meta["window"]["until"],
        "{repo_name}": meta["source"],
        "{language}": lang,
        "{inventory_path}": str((run_dir / "inventory.json").resolve()),
        "{debt_path}": str((run_dir / PHASES["debt"]["out"]).resolve()),
        "{credit_path}": str((run_dir / PHASES["credit"]["out"]).resolve()),
        "{verdict_path}": str((run_dir / PHASES["verdict"]["out"]).resolve()),
        "{architecture_path}": str((run_dir / PHASES["architecture"]["out"]).resolve()),
        "{effects_path}": str((run_dir / PHASES["effects"]["out"]).resolve()),
        "{arch_units_path}": str((run_dir / "arch-units.md").resolve()),
        "{component_graph_path}": str((run_dir / "05c-component-graph.json").resolve()),
        "{item_components_path}": str((run_dir / "05d-item-components.json").resolve()),
        "{decision_summary_path}": str((run_dir / "06a-decisions.json").resolve()),
        "{min_components}": str(min_components(run_dir)),
        "{domain_debt}": domain["debt"],
        "{domain_credit}": domain["credit"],
        "{bot_authors}": ", ".join(f"`{b}`" for b in bots[:20]) or "none detected in Phase 1",
        "{min_interest}": str(MIN_INTEREST),
        "{min_cashin}": str(MIN_CASHIN),
        "{min_cashin_minus_one}": str(MIN_CASHIN - 1),
    }


def min_components(run_dir: Path) -> int:
    p = run_dir / "arch-metrics.json"
    if not p.exists():
        return 6
    return max(1, min(6, len(json.loads(p.read_text()).get("units") or [])))


# ---------------------------------------------------------------- claude

def claude_version() -> str:
    try:
        return subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        sys.exit("The 'claude' command was not found. Install Claude Code and check 'claude --version'.")


def call_claude(prompt: str, system_file: Path, repo: Path, run_dir: Path, tools: str, model: str,
                extra: list[str], stream_path: Path) -> dict:
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose",
           "--model", model,
           "--append-system-prompt-file", str(system_file),
           "--allowedTools", tools,
           "--add-dir", str(run_dir.resolve())] + extra
    started = time.time()
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=repo, timeout=TIMEOUT_SECONDS)
    elapsed = round(time.time() - started, 1)
    stream_path.write_text(proc.stdout)
    events = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    result = next((ev for ev in reversed(events) if ev.get("type") == "result"), None)
    if proc.returncode != 0 or result is None or result.get("is_error"):
        (run_dir / "raw" / "last_error.txt").write_text(
            f"exit code: {proc.returncode}\n\n--- result event ---\n{json.dumps(result, indent=2)}\n\n"
            f"--- stderr ---\n{proc.stderr}\n\n--- last stdout lines ---\n" + "\n".join(proc.stdout.splitlines()[-20:]))
        detail = (result or {}).get("result") or proc.stderr.strip() or "no result event in the output"
        raise RuntimeError(f"claude failed (exit code {proc.returncode}): {str(detail)[:1500]}\n"
                           f"Full output saved to {run_dir / 'raw' / 'last_error.txt'}")
    result = dict(result)
    result["_elapsed_seconds"] = elapsed
    result["_coverage"] = coverage(events, repo)
    return result


def coverage(events: list[dict], repo: Path) -> dict:
    """What Claude looked at, from the tool calls in the stream."""
    files_read, globs, greps = set(), 0, 0
    bash = Counter()
    # Match every form of the repository path: as given, fully resolved, and as Claude Code reports it
    # (symbolic links such as /var -> /private/var make these differ).
    roots = {str(repo), str(repo.resolve())}
    for ev in events:
        if ev.get("type") == "system" and ev.get("cwd"):
            roots.add(str(ev["cwd"]))
    roots = sorted({r.rstrip("/") for r in roots}, key=len, reverse=True)
    for ev in events:
        if ev.get("type") != "assistant":
            continue
        for block in (ev.get("message") or {}).get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name, inp = block.get("name"), block.get("input") or {}
            if name == "Read":
                p = str(inp.get("file_path", ""))
                root = next((r for r in roots if p.startswith(r + "/")), None)
                if root:
                    files_read.add(p[len(root):].lstrip("/"))
                elif not p.startswith("/"):
                    files_read.add(p)
            elif name == "Glob":
                globs += 1
            elif name == "Grep":
                greps += 1
            elif name == "Bash":
                words = str(inp.get("command", "")).strip().split()
                key = " ".join(words[:2]) if words[:1] == ["git"] else (words[0] if words else "?")
                bash[key] += 1
    return {"repo_files_read": len(files_read), "files_read": sorted(files_read),
            "glob_calls": globs, "grep_calls": greps,
            "bash_calls": sum(bash.values()), "bash_by_command": dict(bash.most_common())}


def extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object found in Claude's answer")
    return json.loads(text[start:end + 1])


# ---------------------------------------------------------------- validation

def _int_or_reasoned(v, reason, label, iid, problems):
    if not isinstance(v, int) and not reason:
        problems.append(f"{iid}: {label} is {v!r}; give a number or explain it in frequency.null_reason")


def validate(phase: str, data: dict, debt_data: dict | None = None, ctx: dict | None = None) -> tuple[list[str], list[str]]:
    """Returns (problems that trigger a repair, warnings that are only logged)."""
    if phase in ("architecture", "effects", "tradeoffs"):
        return validate_v3(phase, data, ctx or {})
    problems, warnings = [], []
    if data.get("phase") != phase:
        problems.append(f'"phase" should be "{phase}"')
    if phase in ("debt", "credit"):
        items = data.get("items")
        if not isinstance(items, list) or not items:
            return problems + ['"items" must be a non-empty list'], warnings
        seen_commits: dict[str, str] = {}
        if phase == "credit" and debt_data:
            for it in debt_data.get("items", []):
                for c in score.commits(it):
                    seen_commits[c[:8]] = it.get("id", "?")
        for it in items:
            iid = it.get("id", "?")
            for k in ITEM_KEYS:
                if k not in it:
                    problems.append(f"{iid}: missing '{k}'")
            if it.get("kind") != phase:
                problems.append(f"{iid}: kind should be '{phase}'")
            status = it.get("status")
            if status not in STATUS[phase]:
                problems.append(f"{iid}: status '{status}' not in {sorted(STATUS[phase])}")
            if it.get("basis") not in ("observed", "inferred"):
                problems.append(f"{iid}: basis must be 'observed' or 'inferred'")
            for k in ("confidence_exists", "confidence_impact"):
                if it.get(k) not in LEVELS:
                    problems.append(f"{iid}: {k} must be low, medium or high")
            if it.get("footprint") not in FOOTPRINTS:
                problems.append(f"{iid}: footprint must be small, medium or large")
            if not it.get("evidence"):
                problems.append(f"{iid}: evidence is empty")
            elif any(not isinstance(e, dict) or not (e.get("file") or e.get("commit")) for e in it["evidence"]):
                problems.append(f"{iid}: every evidence entry must be an object with \"file\", \"lines\", "
                                f"\"commit\" and \"note\", naming at least a file or a commit "
                                f"(plain strings are not accepted)")
            # Claude sometimes writes a sentence where an object is required: report it so the
            # repair step fixes it, instead of crashing on .get().
            f = it.get("frequency") or {}
            if not isinstance(f, dict):
                problems.append(f"{iid}: frequency must be an object, not {type(f).__name__}")
                f = {}
            if f.get("kind") not in FREQ_KINDS:
                problems.append(f"{iid}: frequency.kind must be one of {sorted(FREQ_KINDS)}")
            for part in ("raw_matches", "classified", "bots_excluded"):
                if not isinstance(f.get(part), dict):
                    problems.append(f"{iid}: frequency.{part} is missing")
            cl = f.get("classified") if isinstance(f.get("classified"), dict) else {}
            reason = f.get("null_reason")
            _int_or_reasoned(cl.get("all"), reason, "classified.all", iid, problems)
            _int_or_reasoned(cl.get("window"), reason, "classified.window", iid, problems)
            listed = score.commits(it)
            if not isinstance(f.get("commits"), list):
                problems.append(f"{iid}: frequency.commits must be a list (it may be empty)")
            if phase == "debt" and status == "realised" and len(listed) < MIN_INTEREST:
                problems.append(f"{iid}: realised debt needs at least {MIN_INTEREST} listed interest commits "
                                f"(found {len(listed)}); list them or use 'potential'")
            if phase == "credit":
                if status == "realised" and len(listed) < MIN_CASHIN:
                    problems.append(f"{iid}: realised credit needs at least {MIN_CASHIN} listed cash-in commits "
                                    f"(found {len(listed)}); list them or use 'partial'")
                if "credit_test" not in it:
                    problems.append(f"{iid}: missing 'credit_test'")
                elif not isinstance(it["credit_test"], dict):
                    problems.append(f"{iid}: credit_test must be an object with upfront_cost, "
                                    f"makes_change_cheaper and before_after, not {type(it['credit_test']).__name__}")
                elif it["credit_test"].get("makes_change_cheaper") is False:
                    problems.append(f"{iid}: makes_change_cheaper is false, so it is not credit; remove the item")
                if it.get("tc_adr_category") not in TC_ADR:
                    problems.append(f"{iid}: tc_adr_category must be one of {sorted(TC_ADR)}")
                if not isinstance(it.get("pays_down", []), list):
                    problems.append(f"{iid}: pays_down must be a list")
            for c in listed:
                key = c[:8]
                if key in seen_commits and seen_commits[key] != iid:
                    warnings.append(f"commit {key} is listed by both {seen_commits[key]} and {iid}")
                else:
                    seen_commits[key] = iid
        if phase == "credit" and "pairs" not in data:
            problems.append('missing "pairs"')
    else:
        for k in ("verdict_window", "verdict_all_history"):
            if data.get(k) not in score.VERDICTS:
                problems.append(f"{k} must be one of {score.VERDICTS}")
        for k in ("rubric", "key_items", "self_assessment", "method_feedback"):
            if k not in data:
                problems.append(f"missing '{k}'")
    if "self_check" not in data:
        problems.append('missing "self_check"')
    return problems, warnings


def _evidence_problems(ev, where: str, allow_empty: bool = False) -> list[str]:
    if not isinstance(ev, list):
        return [f"{where}: evidence must be a list of objects"]
    if not ev and not allow_empty:
        return [f"{where}: evidence is empty"]
    if any(not isinstance(e, dict) or not (e.get("file") or e.get("commit")) for e in ev):
        return [f"{where}: every evidence entry must be an object with \"file\", \"lines\", \"commit\" and \"note\", "
                f"naming at least a file or a commit (plain strings are not accepted)"]
    tool = [e["file"] for e in ev if isinstance(e.get("file"), str) and TOOL_FILES.search(e["file"].strip())]
    if tool:
        return [f"{where}: evidence must point at the repository's own files or commits, not at this tool's files "
                f"({', '.join(tool[:3])}); cite the source file, build file or commit behind the claim"]
    return []


def _norm_text(t: str) -> str:
    t = (t or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", t).strip().lower()


def quote_found(repo: Path | None, commit: str | None, file: str | None, quote: str) -> bool | None:
    """True if every part of the quote (split at ...) appears in the commit message, the commit's patch or the
    file at HEAD; None if there is no repository to check against."""
    if repo is None:
        return None
    hay = []
    if commit:
        for args in (["show", "-s", "--format=%B", commit], ["show", "--format=", commit]):
            r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace")
            if r.returncode == 0:
                hay.append(r.stdout[:2_000_000])
    if file:
        p = repo / file.strip().lstrip("/")
        if p.is_file():
            try:
                hay.append(p.read_text(errors="replace")[:2_000_000])
            except OSError:
                pass
    text = _norm_text(" ".join(hay))
    parts = [_norm_text(x).strip(" \"'") for x in re.split(r"\.\.\.|\u2026", quote or "")]
    parts = [x for x in parts if x]
    return bool(parts) and all(x in text for x in parts)


def _effect_problems(eff, where: str) -> list[str]:
    if not isinstance(eff, dict):
        return [f"{where} must be an object, not {type(eff).__name__}"]
    out = []
    ch, sub = eff.get("characteristic"), eff.get("sub_characteristic")
    if ch not in quality.CHARACTERISTICS:
        out.append(f"{where}: characteristic '{ch}' is not one of {sorted(quality.CHARACTERISTICS)}")
    elif sub not in quality.CHARACTERISTICS[ch]:
        out.append(f"{where}: sub_characteristic '{sub}' is not one of {quality.CHARACTERISTICS[ch]} for {ch}")
    if eff.get("direction") not in ("harms", "supports"):
        out.append(f"{where}: direction must be 'harms' or 'supports'")
    if not isinstance(eff.get("mechanism"), str) or not eff.get("mechanism").strip():
        out.append(f"{where}: mechanism must be a sentence")
    if eff.get("basis") not in ("observed", "inferred"):
        out.append(f"{where}: basis must be 'observed' or 'inferred'")
    if eff.get("confidence") not in LEVELS:
        out.append(f"{where}: confidence must be low, medium or high")
    ev = eff.get("evidence", [])
    out += _evidence_problems(ev, where, allow_empty=eff.get("basis") == "inferred")
    if ch in quality.RUNTIME and isinstance(ev, list) and not ev and (eff.get("basis") != "inferred"
                                                                      or eff.get("confidence") != "low"):
        out.append(f"{where}: an effect on {ch} without evidence must be basis 'inferred' with confidence 'low'")
    return out


def validate_v3(phase: str, data: dict, ctx: dict) -> tuple[list[str], list[str]]:
    problems, warnings = [], []
    if data.get("phase") != phase:
        problems.append(f'"phase" should be "{phase}"')
    if phase == "architecture":
        units = ctx.get("units") or []
        comps = data.get("components")
        if not isinstance(comps, list) or not comps:
            return problems + ['"components" must be a non-empty list'], warnings
        seen_ids, seen_units = set(), {}
        for c in comps:
            if not isinstance(c, dict):
                problems.append(f"each component must be an object, not {type(c).__name__}")
                continue
            cid = c.get("id")
            if not isinstance(cid, str) or not re.fullmatch(r"K\d+", cid):
                problems.append(f"component id {cid!r} must look like K1, K2, ...")
            elif cid in seen_ids:
                problems.append(f"component id {cid} is used twice")
            seen_ids.add(cid)
            for k in ("name", "responsibility"):
                if not isinstance(c.get(k), str) or not c.get(k).strip():
                    problems.append(f"{cid}: {k} is missing")
            if c.get("kind") not in COMPONENT_KINDS:
                problems.append(f"{cid}: kind must be one of {sorted(COMPONENT_KINDS)}")
            if not isinstance(c.get("units"), list) or not c.get("units"):
                problems.append(f"{cid}: units must be a non-empty list of unit IDs")
            else:
                for u in c["units"]:
                    if units and u not in units:
                        problems.append(f"{cid}: unit {u!r} is not in the units table")
                    elif u in seen_units:
                        problems.append(f"unit {u} is in both {seen_units[u]} and {cid}; put it in one component")
                    else:
                        seen_units[u] = cid
            problems += _evidence_problems(c.get("evidence"), cid)
        missing = [u for u in units if u not in seen_units]
        if missing:
            problems.append(f"{len(missing)} unit(s) are in no component; every unit must be in exactly one: "
                            + ", ".join(missing[:40]) + (" ..." if len(missing) > 40 else ""))
        lo = ctx.get("min_components", 6)
        if not lo <= len(comps) <= MAX_COMPONENTS:
            problems.append(f"give {lo} to {MAX_COMPONENTS} components (found {len(comps)})")
        st = data.get("style")
        if not isinstance(st, dict) or st.get("basis") not in ("observed", "inferred") or not st.get("summary"):
            problems.append('"style" must be an object with "summary", "basis" (observed or inferred) and "evidence"')
        for r in data.get("rule_violations", []) if isinstance(data.get("rule_violations"), list) else [None]:
            if not isinstance(r, dict):
                problems.append('"rule_violations" must be a list of objects')
                break
            if r.get("from") not in seen_ids or r.get("to") not in seen_ids:
                problems.append(f"rule violation {r.get('rule')!r}: from and to must be component IDs")
            if not r.get("rule") or not r.get("source"):
                problems.append("each rule violation must cite the rule and the file that states it")
        if not isinstance(data.get("docs_vs_code", []), list):
            problems.append('"docs_vs_code" must be a list')
    elif phase == "effects":
        kinds = ctx.get("item_kinds") or {}
        comp_ids = set(ctx.get("component_ids") or []) | {"other"}
        items = data.get("items")
        if not isinstance(items, list) or not items:
            return problems + ['"items" must be a non-empty list'], warnings
        seen = set()
        for it in items:
            if not isinstance(it, dict):
                problems.append(f"each item must be an object, not {type(it).__name__}")
                continue
            iid = it.get("id")
            if kinds and iid not in kinds:
                problems.append(f"{iid}: not a debt or credit item ID")
                continue
            if iid in seen:
                problems.append(f"{iid} appears twice; give each item once")
            seen.add(iid)
            prim = it.get("primary_effect")
            problems += _effect_problems(prim, f"{iid} primary_effect")
            if isinstance(prim, dict) and kinds.get(iid):
                want = "harms" if kinds[iid] == "debt" else "supports"
                if prim.get("direction") != want:
                    problems.append(f"{iid}: the primary effect of a {kinds[iid]} item must be '{want}'")
            if "counter_effect" not in it:
                problems.append(f"{iid}: counter_effect is missing; give the quality a debt bought (supports) or a "
                                f"credit costs (harms), or null with counter_effect_note saying what you checked")
            elif it["counter_effect"] is None:
                if not isinstance(it.get("counter_effect_note"), str) or not it["counter_effect_note"].strip():
                    problems.append(f"{iid}: counter_effect is null, so counter_effect_note must say what you checked")
            else:
                ce = it["counter_effect"]
                problems += _effect_problems(ce, f"{iid} counter_effect")
                if isinstance(ce, dict) and kinds.get(iid):
                    want = "supports" if kinds[iid] == "debt" else "harms"
                    if ce.get("direction") != want:
                        problems.append(f"{iid}: the counter_effect of a {kinds[iid]} item must be '{want}' "
                                        f"(what the debt bought, or what the credit costs)")
            sec = it.get("secondary_effects", [])
            if not isinstance(sec, list):
                problems.append(f"{iid}: secondary_effects must be a list (it may be empty)")
            else:
                if len(sec) > MAX_SECONDARY_EFFECTS:
                    problems.append(f"{iid}: at most {MAX_SECONDARY_EFFECTS} secondary effects (found {len(sec)})")
                for n, eff in enumerate(sec, 1):
                    problems += _effect_problems(eff, f"{iid} secondary effect {n}")
            cids = it.get("component_ids")
            if not isinstance(cids, list):
                problems.append(f"{iid}: component_ids must be a list")
            elif any(c not in comp_ids for c in cids):
                problems.append(f"{iid}: component_ids {cids} must be IDs from the component graph")
        missing = [i for i in kinds if i not in seen]
        if missing:
            problems.append("items missing from the answer (give every debt and credit item once): " + ", ".join(missing))
    else:  # tradeoffs
        dec_ids = ctx.get("decision_ids") or []
        with_debt = set(ctx.get("decisions_with_debt") or [])
        comp_ids = set(ctx.get("component_ids") or []) | {"other"}
        decs = data.get("decisions")
        if not isinstance(decs, list):
            return problems + ['"decisions" must be a list'], warnings
        seen = set()
        for d in decs:
            if not isinstance(d, dict):
                problems.append(f"each decision must be an object, not {type(d).__name__}")
                continue
            did = d.get("decision_id")
            if dec_ids and did not in dec_ids:
                problems.append(f"{did}: not a decision in the decision summary")
            if did in seen:
                problems.append(f"{did} appears twice")
            seen.add(did)
            if d.get("intent") not in ("deliberate", "not_evidenced"):
                problems.append(f"{did}: intent must be 'deliberate' or 'not_evidenced'")
            if d.get("intent") == "deliberate":
                ev_probs = _evidence_problems(d.get("intent_evidence"), f"{did} intent_evidence")
                problems += ev_probs
                if not ev_probs:
                    for e in d["intent_evidence"]:
                        q = e.get("quote")
                        if not isinstance(q, str) or len(q.split()) < QUOTE_MIN_WORDS:
                            problems.append(f"{did}: each intent_evidence entry needs a quote of at least "
                                            f"{QUOTE_MIN_WORDS} words copied from the commit message or file")
                            continue
                        found = quote_found(ctx.get("repo"), e.get("commit"), e.get("file"), q)
                        if found is False:
                            problems.append(f"{did}: the quote \"{q[:80]}\" was not found in "
                                            f"{e.get('commit') or ''} {e.get('file') or ''}".rstrip()
                                            + "; copy the words exactly, or set intent to not_evidenced")
            rp = d.get("repayment")
            if did in with_debt:
                if not isinstance(rp, dict) or rp.get("gained_quality_still_needed") not in ("yes", "no", "unknown"):
                    problems.append(f"{did}: has debt, so repayment must be an object with cost_to_other_qualities, "
                                    f"gained_quality_still_needed (yes, no or unknown) and why")
            elif rp is not None:
                warnings.append(f"{did}: has no debt items but gives a repayment")
            if d.get("confidence") not in LEVELS:
                problems.append(f"{did}: confidence must be low, medium or high")
        missing = [i for i in dec_ids if i not in seen]
        if missing:
            problems.append("decisions missing from the answer: " + ", ".join(map(str, missing)))
        sp = data.get("sensitivity_points", [])
        if not isinstance(sp, list):
            problems.append('"sensitivity_points" must be a list')
        else:
            if len(sp) > MAX_SENSITIVITY_POINTS:
                problems.append(f"at most {MAX_SENSITIVITY_POINTS} sensitivity points (found {len(sp)})")
            for n, x in enumerate(sp, 1):
                if not isinstance(x, dict):
                    problems.append(f"sensitivity point {n} must be an object")
                    continue
                if x.get("component") not in comp_ids:
                    problems.append(f"sensitivity point {n}: component must be an ID from the component graph")
                if x.get("characteristic") not in quality.CHARACTERISTICS:
                    problems.append(f"sensitivity point {n}: characteristic must be one of the nine keys")
                problems += _evidence_problems(x.get("evidence"), f"sensitivity point {n}")
        qp = data.get("quality_profile")
        chars = [q.get("characteristic") for q in qp if isinstance(q, dict)] if isinstance(qp, list) else []
        if sorted(chars) != sorted(quality.CHARACTERISTICS):
            problems.append("quality_profile must contain each of the nine characteristics exactly once: "
                            + ", ".join(quality.CHARACTERISTICS))
        elif any(not isinstance(q.get("assessable_from_repo"), bool) for q in qp):
            problems.append("quality_profile: assessable_from_repo must be true or false for every characteristic")
        af = data.get("architecture_findings")
        if not isinstance(af, list) or not all(isinstance(x, str) for x in af):
            problems.append('"architecture_findings" must be a list of sentences')
        elif not 3 <= len(af) <= 5:
            warnings.append(f"architecture_findings has {len(af)} sentences (asked for 3 to 5)")
        ua = data.get("uncovered_architecture_debt", [])
        if not isinstance(ua, list):
            problems.append('"uncovered_architecture_debt" must be a list')
        else:
            for n, x in enumerate(ua, 1):
                if not isinstance(x, dict):
                    problems.append(f"uncovered architecture debt {n} must be an object")
                    continue
                if any(c not in comp_ids for c in x.get("components") or []):
                    problems.append(f"uncovered architecture debt {n}: components must be IDs from the component graph")
                problems += _evidence_problems(x.get("evidence"), f"uncovered architecture debt {n}")
    if "self_check" not in data:
        problems.append('missing "self_check"')
    return problems, warnings


def phase_context(phase: str, run_dir: Path, repo: Path | None = None) -> dict:
    """What the validator needs to check a v3J phase against the earlier phases."""
    def j(name):
        p = run_dir / name
        return json.loads(p.read_text()) if p.exists() else {}
    if phase == "architecture":
        am = j("arch-metrics.json")
        units = [u["id"] for u in am.get("units") or []]
        return {"units": units, "min_components": max(1, min(6, len(units)))}
    debt, credit = j("02-debt.json").get("items", []), j("03-credit.json").get("items", [])
    comp_ids = [c.get("id") for c in j("05b-architecture.json").get("components") or [] if isinstance(c, dict)]
    ctx = {"item_kinds": {i.get("id"): ("debt" if i.get("kind") == "debt" else "credit") for i in debt + credit},
           "component_ids": comp_ids, "repo": repo}
    if phase == "tradeoffs":
        decs = {}
        for i in debt + credit:
            decs.setdefault(i.get("decision_id"), set()).add(i.get("kind"))
        ctx["decision_ids"] = sorted(d for d in decs if d is not None)
        ctx["decisions_with_debt"] = sorted(d for d, k in decs.items() if d is not None and "debt" in k)
    return ctx


def after_phase(phase: str, run_dir: Path, repo: Path, data: dict) -> None:
    """Program steps that follow a v3J phase (no AI)."""
    def j(name):
        p = run_dir / name
        return json.loads(p.read_text()) if p.exists() else {}
    debt, credit = j("02-debt.json").get("items", []), j("03-credit.json").get("items", [])
    if phase == "architecture":
        am = j("arch-metrics.json")
        (run_dir / "05c-component-graph.json").write_text(json.dumps(arch.component_graph(am, data), indent=2))
        if debt or credit:
            (run_dir / "05d-item-components.json").write_text(
                json.dumps(arch.item_components(debt + credit, am, data, repo), indent=2))
    elif phase == "effects":
        d = quality.derive(debt, credit, data, None, j("05d-item-components.json"))
        summary = [{k: x[k] for k in ("decision_id", "debt_ids", "credit_ids", "supports", "harms", "tradeoff_point")}
                   for x in d["decisions"] if x["decision_id"] is not None]
        (run_dir / "06a-decisions.json").write_text(json.dumps({"decisions": summary, "method":
            "computed by quality.py from the Phase 6a effects of each decision's items; tradeoff_point = supports at "
            "least one characteristic and harms at least one other"}, indent=2))
    elif phase == "tradeoffs":
        out = quality.derive(debt, credit, j("06a-effects.json"), data, j("05d-item-components.json"))
        (run_dir / "06c-quality.json").write_text(json.dumps(out, indent=2))


def repair_prompt(phase: str, answer: str, problems: list[str]) -> str:
    return (
        f"Your answer for the {phase} phase could not be accepted. Fix only these problems and return the "
        "corrected JSON object, with no prose and no code fences. You may run read-only commands to find "
        "missing commit hashes or counts. Keep every other finding as it is.\n\nProblems:\n- "
        + "\n- ".join(problems) + "\n\nYour previous answer:\n" + answer
    )


# ---------------------------------------------------------------- main

def run_phase(phase: str, run_dir: Path, repo: Path, inventory: dict, args) -> dict:
    raw = run_dir / "raw"
    raw.mkdir(exist_ok=True)
    values = prompt_values(run_dir, inventory)
    system_file = raw / "system.prompt.md"
    system_file.write_text(fill((args.prompts / "system.md").read_text(), values))
    prompt = fill((args.prompts / PHASES[phase]["file"]).read_text(), values)
    (raw / f"{phase}.prompt.md").write_text(prompt)
    print(f"[{phase}] running claude ({args.model}) ...", file=sys.stderr)

    response = call_claude(prompt, system_file, repo, run_dir, args.tools, args.model, args.claude_arg,
                           raw / f"{phase}.stream.jsonl")
    cov = response.pop("_coverage")
    (raw / f"{phase}.response.json").write_text(json.dumps(response, indent=2))
    (raw / f"{phase}.files_read.txt").write_text("\n".join(cov["files_read"]))
    answer = response.get("result", "")
    denials = response.get("permission_denials") or []
    entry = {"phase": phase, "elapsed_seconds": response.get("_elapsed_seconds"),
             "session_id": response.get("session_id"), "repaired": False,
             "models_used": sorted((response.get("modelUsage") or {}).keys()),
             "permission_denials": len(denials),
             "coverage": {k: v for k, v in cov.items() if k != "files_read"}}
    for key in ("total_cost_usd", "num_turns", "usage", "duration_ms"):
        if key in response:
            entry[key] = response[key]

    debt_data = None
    if phase == "credit" and (run_dir / PHASES["debt"]["out"]).exists():
        debt_data = json.loads((run_dir / PHASES["debt"]["out"]).read_text())
    ctx = phase_context(phase, run_dir, repo) if phase in ("architecture", "effects", "tradeoffs") else None
    try:
        data = extract_json(answer)
        problems, warnings = validate(phase, data, debt_data, ctx)
    except (ValueError, json.JSONDecodeError) as e:
        data, problems, warnings = None, [f"answer was not valid JSON: {e}"], []

    last_answer = answer
    for round_ in range(1, MAX_REPAIRS + 1):
        if not problems:
            break
        print(f"[{phase}] {len(problems)} validation problem(s); asking Claude to repair (round {round_}) ...",
              file=sys.stderr)
        suffix = "" if round_ == 1 else f"{round_}"
        fix = call_claude(repair_prompt(phase, last_answer, problems), system_file, repo, run_dir, args.tools,
                          args.model, args.claude_arg, raw / f"{phase}.repair{suffix}.stream.jsonl")
        fix.pop("_coverage", None)
        (raw / f"{phase}.repair{suffix}.response.json").write_text(json.dumps(fix, indent=2))
        entry["repaired"] = True
        entry["repair_rounds"] = round_
        entry.setdefault("problems_before_repair", problems)
        entry[f"problems_before_repair_{round_}"] = problems
        entry["repair_cost_usd"] = (entry.get("repair_cost_usd") or 0) + (fix.get("total_cost_usd") or 0)
        entry["repair_turns"] = (entry.get("repair_turns") or 0) + (fix.get("num_turns") or 0)
        last_answer = fix.get("result", "")
        try:
            data = extract_json(last_answer)
            problems, warnings = validate(phase, data, debt_data, ctx)
        except (ValueError, json.JSONDecodeError) as e:
            problems = [f"repaired answer was not valid JSON: {e}"]

    entry["validation_problems"] = problems
    entry["validation_warnings"] = warnings
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    entry["repo_unchanged"] = status.strip() == ""
    if not entry["repo_unchanged"]:
        print(f"[{phase}] WARNING: the repository has uncommitted changes:\n{status}", file=sys.stderr)
    if data is not None:
        (run_dir / PHASES[phase]["out"]).write_text(json.dumps(data, indent=2))
        notes = []
        if problems:
            notes.append(f"{len(problems)} remaining problem(s)")
        if denials:
            notes.append(f"{len(denials)} blocked command(s)")
        if warnings:
            notes.append(f"{len(warnings)} warning(s)")
        print(f"[{phase}] saved {PHASES[phase]['out']}" + (f" ({'; '.join(notes)})" if notes else ""), file=sys.stderr)
        if phase == "verdict":
            save_rubric(run_dir, data)
        elif phase in ("architecture", "effects", "tradeoffs"):
            try:
                after_phase(phase, run_dir, repo, data)
            except Exception as e:  # keep Claude's answer even if a program step fails on an odd shape
                entry["program_step_error"] = f"{type(e).__name__}: {e}"
                print(f"[{phase}] program step failed: {e}", file=sys.stderr)
    else:
        print(f"[{phase}] FAILED: no usable JSON. See raw/{phase}.response.json", file=sys.stderr)
    return entry


def save_rubric(run_dir: Path, verdict: dict) -> None:
    debt = json.loads((run_dir / PHASES["debt"]["out"]).read_text()).get("items", [])
    credit = json.loads((run_dir / PHASES["credit"]["out"]).read_text()).get("items", [])
    computed = score.rubric(debt, credit)
    claude = {"window": verdict.get("verdict_window"), "all_history": verdict.get("verdict_all_history")}
    out = {"rubric_version": score.RUBRIC_VERSION, "rubric_computed": computed,
           "rubric_reported_by_claude": verdict.get("rubric"),
           "claude_verdict": claude,
           "override_reason": verdict.get("override_reason"),
           "steps_between_rubric_and_claude": {w: score.steps_apart(computed[w]["verdict"], claude[w]) for w in claude},
           "rubric_weights": score.RUBRIC}
    (run_dir / "05-rubric.json").write_text(json.dumps(out, indent=2, default=list))


def main():
    p = argparse.ArgumentParser(description="Phases 2-6 through Claude Code headless mode (prompt v3.1).")
    p.add_argument("run_dir", type=Path, help="folder containing inventory.json from metrics.py")
    p.add_argument("--repo", type=Path, help="path to the cloned repository (default: <run_dir>/repo)")
    p.add_argument("--phases", default=DEFAULT_PHASES,
                   help=f"comma-separated (default {DEFAULT_PHASES}); for v2.1 run folders use "
                        "architecture,effects,tradeoffs")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"model passed to claude --model (default {DEFAULT_MODEL})")
    p.add_argument("--prompts", type=Path, default=DEFAULT_PROMPTS, help="prompt folder (default prompts/v3.1)")
    p.add_argument("--tools", default=DEFAULT_TOOLS, help="value for claude --allowedTools")
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--claude-arg", action="append", default=[], help="extra argument passed to claude (repeatable)")
    args = p.parse_args()
    args.prompts = args.prompts if args.prompts.is_absolute() else (Path.cwd() / args.prompts).resolve()
    if not (args.prompts / "system.md").exists():
        sys.exit(f"{args.prompts / 'system.md'} not found.")

    run_dir = args.run_dir.expanduser().resolve()  # absolute: Claude runs from the repository folder
    inventory_path = run_dir / "inventory.json"
    if not inventory_path.exists():
        sys.exit(f"{inventory_path} not found. Run metrics.py first.")
    inventory = json.loads(inventory_path.read_text())
    repo = (args.repo or run_dir / "repo").expanduser().resolve()
    if not (repo / ".git").exists():
        sys.exit(f"No git repository at {repo}. Pass --repo /path/to/clone.")
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head and head != inventory["meta"]["head_commit"]:
        sys.exit(f"The clone is at {head[:8]} but the inventory was measured at {inventory['meta']['head_short']}. "
                 "Check out the inventory commit, or rerun metrics.py.")

    phases = [x.strip() for x in args.phases.split(",") if x.strip()]
    for ph in phases:
        if ph not in PHASES:
            sys.exit(f"Unknown phase '{ph}'. Choose from {', '.join(PHASES)}.")

    log_path = run_dir / "run_log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {"runs": []}
    run = {"started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "prompt_version": args.prompts.name, "prompts_dir": str(args.prompts),
           "claude_version": claude_version(), "model": args.model, "allowed_tools": args.tools,
           "thresholds": {"min_interest": MIN_INTEREST, "min_cashin": MIN_CASHIN},
           "rubric_version": score.RUBRIC_VERSION,
           "head_commit": inventory["meta"]["head_commit"], "phases": []}
    for ph in phases:
        if args.skip_existing and (run_dir / PHASES[ph]["out"]).exists():
            print(f"[{ph}] output exists, skipping", file=sys.stderr)
            continue
        missing = [n for n in NEEDS.get(ph, []) if not (run_dir / n).exists()]
        if missing:
            sys.exit(f"The {ph} phase needs {', '.join(missing)}. Run the earlier phases first.")
        if not (args.prompts / PHASES[ph]["file"]).exists():
            sys.exit(f"{args.prompts / PHASES[ph]['file']} not found: the {ph} phase needs the v3J prompts.")
        if ph == "architecture" and not (run_dir / "arch-metrics.json").exists():
            print("[architecture] measuring units and dependencies (Phase 1b, no AI) ...", file=sys.stderr)
            archmetrics.run(run_dir, repo)
        run["phases"].append(run_phase(ph, run_dir, repo, inventory, args))
        log_path.write_text(json.dumps({"runs": log["runs"] + [run]}, indent=2))
    run["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    log["runs"].append(run)
    log_path.write_text(json.dumps(log, indent=2))
    print(f"Done. Log: {log_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
