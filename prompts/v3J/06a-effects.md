# Phase 6a: quality effects of every item

Repository: {repo_name}, HEAD {head_short}.
Read with the Read tool: Phase 2 debt `{debt_path}`, Phase 3 credit `{credit_path}`, the component graph `{component_graph_path}` (components, their dependencies, cycles and change coupling, computed by the program from Phase 5) and the item-to-component map `{item_components_path}` (computed by the program from each item's evidence files).

In this phase the system rules on working environment, evidence, self-check and output apply. The rules on frequencies, statuses, decisions and the 10 to 15 items are for the debt and credit phases and do not apply here.

The debt and credit items are fixed: do not add, remove, re-score or re-status them. This phase says what each item does to software quality. Run commands only to find evidence for a quality effect or to check the component map.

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

For a library or framework, `interaction_capability` covers the developer experience of its API and documentation.

## For every debt and credit item

1. **One primary effect.** The single most important effect: for a debt item, the quality it **harms** most; for a credit item, the quality it **supports** most. Name the characteristic, the sub-characteristic and the mechanism in one sentence (for example "modifiability: the same fix must be applied to four copied adapters"). Do not default to maintainability: choose it only when the mechanism really is about changing the code, and name the sub-characteristic.
2. **Up to three secondary effects**, most important first, in either direction. Look in particular for:
   - what a debt item **bought**: a shortcut often supports another quality (for example dual Spring Boot 3 and 4 starters support co_existence, or hand-inlined code supports time_behaviour). Record that as a "supports" effect.
   - what a credit item **costs**: an investment often harms another quality (for example an abstraction layer adds call overhead to time_behaviour, or a plugin mechanism widens the attack surface). Record that as a "harms" effect.
   Leave `secondary_effects` empty rather than guess.
3. **Evidence for runtime effects.** An effect on performance_efficiency, reliability, security or safety needs evidence in code, configuration or a commit (a benchmark, a bug-fix commit, a CVE fix, a timeout or retry setting). Without it, mark the effect `inferred` with confidence `low`. Any effect marked `observed` needs at least one evidence entry.
4. **Components.** The program assigned components from the item's evidence files (`{item_components_path}`). If the assignment is right, copy its `component_ids` and set `component_note` to null. If it is wrong or empty, give the corrected IDs (from the component graph) and say why in `component_note`.

Return JSON in exactly this shape:

{
  "phase": "effects",
  "prompt_version": "v3J",
  "items": [
    {
      "id": "D1",
      "component_ids": ["K2", "K3"],
      "component_note": null,
      "primary_effect": {"characteristic": "maintainability", "sub_characteristic": "modifiability", "direction": "harms", "mechanism": "one sentence", "basis": "observed", "confidence": "high", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]},
      "secondary_effects": [
        {"characteristic": "compatibility", "sub_characteristic": "co_existence", "direction": "supports", "mechanism": "one sentence", "basis": "observed", "confidence": "medium", "evidence": [{"file": "path", "lines": null, "commit": "abc12345 or null", "note": "what this shows"}]}
      ]
    }
  ],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

`items` must contain every debt and credit item exactly once. `direction` is "harms" or "supports"; `basis` is "observed" or "inferred"; `confidence` is "low", "medium" or "high". Every `evidence` entry is an object naming at least a file or a commit; `evidence` may be an empty list only for an `inferred` effect.
