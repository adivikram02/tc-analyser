# Phase 3: technical credit

Repository: {repo_name} (primary language: {language}), HEAD {head_short}.
Phase 1 facts: {inventory_path}. Phase 2 debt results: {debt_path}. Read both first with the Read tool.

Identify the most significant technical credit in this repository.

Reuse the Phase 2 decision IDs when a credit item comes from the same design decision, and add new decisions for new ones, continuing the numbering. Do not use any commit that Phase 2 already listed as interest.

Use these categories (exact names):
- "abstraction": code that isolates the rest of the system from a library, platform or vendor
- "extension_point": designs that make adding a new variant cheap
- "automation": CI, shared test suites, formatting checks and other automated guards
- "modularity": clear boundaries that keep changes contained
- "documentation": docstrings, tutorials and recorded rationale
{domain_credit}

Also give each item a `tc_adr_category` from the TC-ADR Manager taxonomy: "abstraction", "modularity", "api-stability", "automation", "compliance-readiness", "knowledge-preservation", "configurability", "observability" or "reusability".

Procedure for every candidate:
1. Find the investment commit (for example with `git log -S` or `--diff-filter=A`).
2. Find cash-in commits: later changes that used the investment, such as adding a new variant through an extension point. Exclude bot commits.
3. Measure containment for each cash-in with `git show --stat` or `--numstat`: how many files or lines changed outside the investment.
4. Where possible, compare with the same kind of change before the investment existed, or with parts of the system that bypass it at the same time.
5. Apply the credit test and the status rules.

Credit test, recorded in `credit_test`:
- `upfront_cost`: was there extra cost up front compared with the simplest alternative? (true, false or null). False does not disqualify credit: a balanced trade-off can also create credit.
- `makes_change_cheaper`: does it make future change cheaper, as opposed to only adding a user feature? If false, it is not credit; leave it out.
- `before_after`: describe the comparison, or null.

`containment` summarises the measured cash-ins, for example "12 of 14 cash-ins changed 0 files outside the plugin package".

Then list credit-debt pairs: credit and debt items that share a decision_id, or where a credit item pays down a debt item. For each pair, give its net value ("credit", "debt" or "neutral") and why.

Return JSON in exactly this shape:

{
  "phase": "credit",
  "prompt_version": "v2.0",
  "decisions": [
    {"decision_id": "DEC-07", "description": "one line", "introduced_commit": "abc12345 or null"}
  ],
  "items": [
    {
      "id": "C1",
      "kind": "credit",
      "decision_id": "DEC-07",
      "category": "extension_point",
      "tc_adr_category": "reusability",
      "title": "short title",
      "description": "two or three sentences",
      "evidence": [{"file": "path/to/file", "lines": "10-40 or null", "commit": "abc12345 or null", "note": "what this shows"}],
      "basis": "observed",
      "confidence_exists": "high",
      "confidence_impact": "high",
      "status": "realised",
      "frequency": {
        "kind": "cash_in",
        "raw_matches": {"all": 20, "window": 5, "command": "exact git command"},
        "classified": {"all": 14, "window": 4, "method": "how commits were classified"},
        "bots_excluded": {"all": 0, "window": 0},
        "commits": ["abc12345", "def67890", "0a1b2c3d"],
        "null_reason": null
      },
      "containment": "measured containment of the cash-ins",
      "footprint": "large",
      "footprint_note": "why, relative to the repository baseline",
      "impact": "the measured benefit",
      "credit_test": {"upfront_cost": true, "makes_change_cheaper": true, "before_after": "description or null"},
      "pays_down": []
    }
  ],
  "pairs": [
    {"pair_id": "P1", "decision_id": "DEC-01", "debt_ids": ["D1"], "credit_ids": ["C3"], "net": "debt", "explanation": "why"}
  ],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

For credit, "status" is "realised", "partial", "anticipated", "not_yet_assessable" or "failed". "decisions" only needs decisions that are new in this phase.
