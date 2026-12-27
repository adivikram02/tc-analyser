# Phase 3: credit

You are analysing {repo_name} at HEAD {head_short}; its main language is {language}.
Open these two files with the Read tool before you start: the Phase 1 measurements {inventory_path} and the Phase 2 debt findings {debt_path}.

Your task is to find the technical credit that matters most in this repository.

When a credit item comes from the same design decision as a Phase 2 item, reuse that decision ID; give genuinely new decisions new IDs that continue the numbering. Commits that Phase 2 already listed as interest may not be used again.

Work through each candidate in this order:
1. Locate the commit that introduced the investment (for instance with `git log -S` or `--diff-filter=A`).
2. Find its cash-ins: later changes that relied on it, such as a new variant added through an extension point. Leave out bot commits.
3. For each cash-in, measure containment with `git show --stat` or `--numstat`, that is, how many files or lines changed outside the investment.
4. If you can, compare against the same kind of change made before the investment existed, or against parts of the system that bypass it at the same time.
5. Record the credit test and assign a status.

The credit test goes in `credit_test`: `makes_change_cheaper` asks whether future change becomes cheaper rather than the item only adding a user-facing feature (if not, leave the item out); `upfront_cost` asks whether it cost more up front than the simplest alternative (true, false or null; false is allowed, since a balanced trade-off can also create credit); `before_after` describes your comparison, or is null.

Summarise the measured cash-ins in `containment`, for example "12 of 14 cash-ins changed no files outside the plugin package". Add a `tc_adr_category` from the TC-ADR Manager taxonomy: "abstraction", "modularity", "api-stability", "automation", "compliance-readiness", "knowledge-preservation", "configurability", "observability" or "reusability".

Categories to use, with these exact names:
- "extension_point": designs that make adding a new variant cheap
- "abstraction": code that shields the rest of the system from a library, platform or vendor
- "modularity": clear boundaries that keep changes contained
- "automation": CI, shared test suites, formatting checks and other automated guards
- "documentation": docstrings, tutorials and recorded rationale
{domain_credit}

Finally, list the credit-debt pairs: credit and debt items with the same decision_id, or a credit item that pays down a debt item. State each pair's net value ("credit", "debt" or "neutral") and explain it.

Return JSON in exactly this shape:

{
  "phase": "credit",
  "prompt_version": "v2.1-reworded",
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
