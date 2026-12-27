# Phase 2: debt

You are analysing {repo_name} at HEAD {head_short}; its main language is {language}.
Before anything else, open the Phase 1 measurements (produced by a script, with no AI involved) using the Read tool: {inventory_path}.

Your task is to find the technical debt that matters most in this repository.

Look for implicit admissions of debt as well: comments that describe a limitation, a hack or a workaround without using TODO, FIXME or similar keywords. The keyword count in the inventory misses these.

For every item, decide which commits paid its interest, meaning commits that needed extra work because of the debt (for example one fix repeated across several copies, a bug the debt caused, or a version workaround being added or changed), and list them in `frequency.commits`.

Categories to use, with these exact names:
- "design": tight coupling, unclear boundaries between modules, workarounds in place of real fixes
- "code": very large or complex files and functions, duplication, commented-out or dead code
- "dependency": loose version pinning, version-specific workarounds, packaging or build problems
- "test": important code without tests, or with weak tests
- "documentation": design rationale that is missing, or documentation that no longer matches the code
{domain_debt}

Return JSON in exactly this shape:

{
  "phase": "debt",
  "prompt_version": "v2.1-reworded",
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
