# Phase 2: technical debt

Repository: {repo_name} (primary language: {language}), HEAD {head_short}.
Phase 1 facts, measured by a script without AI: {inventory_path}. Read it first with the Read tool.

Identify the most significant technical debt in this repository.

Use these categories (exact names):
- "code": overly large or complex files and functions, duplication, commented-out code, dead code
- "design": tight coupling, unclear module boundaries, workarounds instead of proper fixes
- "test": missing or weak tests for important code
- "dependency": loose pinning, version-specific workarounds, packaging and build problems
- "documentation": missing design rationale, or docs that no longer match the code
{domain_debt}

Also look for implicit self-admitted debt: comments that describe a workaround, limitation or hack without words such as TODO or FIXME. The keyword count in the inventory undercounts these.

For each item, classify the interest commits: commits that needed extra work because of this debt (for example the same fix applied to several copies, a bug fix caused by the debt, or a version workaround added or changed). List them in `frequency.commits`.

Return JSON in exactly this shape:

{
  "phase": "debt",
  "prompt_version": "v2.1",
  "decisions": [
    {"decision_id": "DEC-01", "description": "one line", "introduced_commit": "abc12345 or null"}
  ],
  "items": [
    {
      "id": "D1",
      "kind": "debt",
      "decision_id": "DEC-01",
      "category": "code",
      "title": "short title",
      "description": "two or three sentences",
      "evidence": [{"file": "path/to/file", "lines": "10-40 or null", "commit": "abc12345 or null", "note": "what this shows"}],
      "basis": "observed",
      "confidence_exists": "high",
      "confidence_impact": "medium",
      "status": "realised",
      "frequency": {
        "kind": "interest",
        "raw_matches": {"all": 40, "window": 12, "command": "exact git command"},
        "classified": {"all": 18, "window": 6, "method": "how commits were classified"},
        "bots_excluded": {"all": 0, "window": 0},
        "commits": ["abc12345", "def67890"],
        "null_reason": null
      },
      "footprint": "medium",
      "footprint_note": "why, relative to the repository baseline",
      "impact": "the interest this debt charges, and on which kind of change"
    }
  ],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

For debt, "status" is "realised" or "potential".
