# Phase 6: quality trade-offs

Repository: {repo_name}, HEAD {head_short}.
Read with the Read tool: Phase 1 facts {inventory_path}, Phase 2 debt {debt_path}, Phase 3 credit {credit_path}, Phase 4 verdict {verdict_path}, Phase 5 architecture {architecture_path}, and the item-to-component map {item_components_path}.

The debt and credit items are fixed: do not add, remove, re-score or re-status them. This phase explains them in terms of software quality: what each design decision costs and what it buys, and where in the architecture that happens. Run commands only to find evidence of intent, to check a quality effect, or to settle a contradiction between the files.

## Quality model: ISO/IEC 25010:2023

Use these characteristic keys and sub-characteristic keys exactly:

- `functional_suitability`: functional_completeness, functional_correctness, functional_appropriateness
- `performance_efficiency`: time_behaviour, resource_utilization, capacity
- `compatibility`: co_existence, interoperability
- `interaction_capability`: appropriateness_recognizability, learnability, operability, user_error_protection, user_engagement, inclusivity, user_assistance, self_descriptiveness
- `reliability`: faultlessness, availability, fault_tolerance, recoverability
- `security`: confidentiality, integrity, non_repudiation, accountability, authenticity, resistance
- `maintainability`: modularity, reusability, analysability, modifiability, testability
- `flexibility`: adaptability, scalability, installability, replaceability
- `safety`: operational_constraint, risk_identification, fail_safe, hazard_warning, safe_integration

For a library, `interaction_capability` covers the developer experience of its API and documentation.

## Part 1: quality effects of every item

For each debt and credit item, list its `quality_effects`. Each effect names one characteristic and one sub-characteristic, a `direction` ("harms" or "supports"), the mechanism in one sentence, and a basis.

- Do not default to maintainability. Name the sub-characteristic and the mechanism, for example "modifiability: the same fix must be applied to four copied adapters".
- Debt often bought something. If a shortcut supports another quality (for example dual Spring Boot 3 and 4 starters support compatibility, or hand-inlined code supports time behaviour), record that as a "supports" effect of the debt item.
- Credit often costs something. If an investment harms another quality (for example an abstraction layer adds call overhead, or a plugin mechanism widens the attack surface), record that as a "harms" effect of the credit item.
- An effect on a runtime quality (performance_efficiency, reliability, security, safety) needs evidence in code, configuration or a commit: a benchmark, a bug-fix commit, a CVE fix, a timeout or retry. Without it, mark the effect `inferred` and its confidence `low`.
- Give 1 to 4 effects per item, most important first.

Check the component map for each item. The program assigned components from the item's evidence files. If an assignment is wrong, give the corrected `component_ids` and say why in `component_note`; otherwise copy the program's IDs.

## Part 2: trade-offs per design decision

For every `decision_id` used by at least one item, combine the effects of its debt and credit items:

- `tradeoff_type`:
  - "deliberate": there is evidence that the team accepted a cost in one characteristic to gain another, such as a commit message, code comment, ADR, design document or issue that says so. Cite it in `intent_evidence`. A plausible reason is not evidence of intent.
  - "emergent": the effects pull in different directions, but there is no evidence of intent.
  - "no_tradeoff": all effects point the same way.
- `tradeoff_point`: true when the decision supports at least one characteristic and harms at least one other (the ATAM notion of a trade-off point).
- `repayment`, for decisions that have debt: what paying the debt down would cost in other characteristics, and whether the quality it bought is still needed (for example "dual starters stay needed while Spring Boot 3 is supported upstream"). Use null for decisions without debt.

Also list up to five `sensitivity_points`: single components, parameters or mechanisms where a small change strongly affects one characteristic (for example a shared event processor whose locking decides throughput for all modules). Each needs evidence.

## Part 3: quality profile

For each of the nine characteristics, say whether it can be assessed from the code and history at all (`assessable_from_repo`). Runtime qualities often cannot: say so rather than guess. Then give a one- or two-sentence assessment and the IDs of the items that most support and most harm it. Do not compute weights; the program computes the weighted profile from your effects and the rubric weights.

## Part 4: architecture findings

- `architecture_findings`: 3 to 5 sentences on where debt and credit concentrate in the architecture, using the component IDs, the dependency and change-coupling data, and the cycles.
- `uncovered_architecture_debt`: architecture-level problems the debt phase did not report (for example a cycle, a rule violation or hidden change coupling), with evidence. They are listed in the report but not scored.

Return JSON in exactly this shape:

{
  "phase": "tradeoffs",
  "prompt_version": "v3",
  "items": [
    {
      "id": "D1",
      "component_ids": ["K2", "K3"],
      "component_note": null,
      "quality_effects": [
        {"characteristic": "maintainability", "sub_characteristic": "modifiability", "direction": "harms", "mechanism": "one sentence", "basis": "observed", "confidence": "high", "evidence": {"file": "path or null", "commit": "abc12345 or null"}},
        {"characteristic": "compatibility", "sub_characteristic": "interoperability", "direction": "supports", "mechanism": "one sentence", "basis": "observed", "confidence": "medium", "evidence": {"file": "path or null", "commit": null}}
      ]
    }
  ],
  "decisions": [
    {
      "decision_id": "DEC-01",
      "debt_ids": ["D1"],
      "credit_ids": ["C3"],
      "supports": ["compatibility"],
      "harms": ["maintainability"],
      "tradeoff_type": "deliberate",
      "tradeoff_point": true,
      "intent_evidence": [{"file": "path or null", "lines": null, "commit": "abc12345 or null", "note": "what it says about the choice"}],
      "repayment": {"cost_to_other_qualities": "one or two sentences", "gained_quality_still_needed": "yes", "why": "one sentence"},
      "confidence": "medium"
    }
  ],
  "sensitivity_points": [{"component": "K3", "characteristic": "performance_efficiency", "description": "one or two sentences", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]}],
  "quality_profile": [
    {"characteristic": "maintainability", "assessable_from_repo": true, "assessment": "one or two sentences", "most_supporting": ["C1"], "most_harming": ["D1", "D4"]}
  ],
  "architecture_findings": ["sentence"],
  "uncovered_architecture_debt": [{"title": "short title", "components": ["K1", "K4"], "evidence": "what shows it"}],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

`items` must contain every debt and credit item exactly once. `gained_quality_still_needed` is "yes", "no" or "unknown". `quality_profile` must contain all nine characteristics.
