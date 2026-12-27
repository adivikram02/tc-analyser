# Phase 6b: trade-offs, intent and architecture findings

Repository: {repo_name}, HEAD {head_short}.
Read with the Read tool: Phase 2 debt `{debt_path}`, Phase 3 credit `{credit_path}`, Phase 4 verdict `{verdict_path}`, Phase 6a quality effects `{effects_path}`, the component graph `{component_graph_path}`, Phase 5 architecture `{architecture_path}`, and the decision summary `{decision_summary_path}`.

In this phase the system rules on working environment, evidence, self-check and output apply. The rules on frequencies, statuses, decisions and the 10 to 15 items are for the debt and credit phases and do not apply here.

The items and their quality effects are fixed. The program has already worked out, for every design decision, which characteristics its items support and harm and whether it is a trade-off point (it supports one characteristic and harms another, the ATAM notion). Do not restate or recompute those. This phase adds what only reading the history and the documents can show.

## Part 1: intent and repayment, for every decision in the decision summary

- `intent`:
  - "deliberate": there is written evidence that the team chose this knowingly, accepting a cost to gain something: a commit message, code comment, ADR, design document, issue or pull request text that says so. Cite it in `intent_evidence`, and copy the words that show the intent into `quote`, exactly as they appear in the commit message or file (at least a few words; the program checks that the quote is there). A plausible reason is not evidence of intent.
  - "not_evidenced": no such evidence was found. Say briefly where you looked in `intent_note`.
- `repayment`, only for decisions that have debt items (use null otherwise): what paying the debt down would cost in other qualities, whether the quality it bought is still needed ("yes", "no" or "unknown"), and why in one sentence (for example "dual starters stay needed while Spring Boot 3 is supported upstream").
- `confidence`: "low", "medium" or "high".

## Part 2: sensitivity points

Zero to five components, parameters or mechanisms where a small change strongly affects one characteristic (for example a shared event processor whose locking decides throughput for all modules). Each needs a component ID from the component graph, a characteristic key, and evidence. List only points the evidence shows; an empty list is a valid answer, and there is no target number.

## Part 3: what the repository can show

For each of the nine characteristics (`functional_suitability`, `performance_efficiency`, `compatibility`, `interaction_capability`, `reliability`, `security`, `maintainability`, `flexibility`, `safety`), say whether it can be assessed from the code and history at all (`assessable_from_repo`, true or false). Runtime qualities often cannot: say so rather than guess. Add one sentence on what the evidence shows or why it cannot. The program ranks the items per characteristic; do not list them.

## Part 4: architecture findings

- `architecture_findings`: 3 to 5 sentences on where debt and credit concentrate in the architecture, using component IDs and the dependencies, cycles and change coupling in the component graph.
- `uncovered_architecture_debt`: architecture-level problems that no debt item covers, such as a cycle, a broken stated rule or hidden change coupling (coupled in the history with no import dependency), each with the components involved and evidence. They are listed in the report but not scored, so the verdict stays comparable with v2.1.

Return JSON in exactly this shape:

{
  "phase": "tradeoffs",
  "prompt_version": "v3.1",
  "decisions": [
    {
      "decision_id": "DEC-01",
      "intent": "deliberate",
      "intent_evidence": [{"file": "path or null", "lines": null, "commit": "abc12345 or null", "quote": "the exact words that show the intent", "note": "what it says about the choice"}],
      "intent_note": null,
      "repayment": {"cost_to_other_qualities": "one or two sentences", "gained_quality_still_needed": "yes", "why": "one sentence"},
      "confidence": "medium"
    }
  ],
  "sensitivity_points": [{"component": "K3", "characteristic": "performance_efficiency", "description": "one or two sentences", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]}],
  "quality_profile": [{"characteristic": "maintainability", "assessable_from_repo": true, "assessment": "one sentence"}],
  "architecture_findings": ["sentence"],
  "uncovered_architecture_debt": [{"title": "short title", "components": ["K1", "K4"], "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]}],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

`decisions` must contain every decision in the decision summary exactly once. `quality_profile` must contain all nine characteristics. Every `evidence` and `intent_evidence` entry is an object naming at least a file or a commit; `intent_evidence` must be non-empty when `intent` is "deliberate", and each of its entries needs a `quote` copied exactly from the cited commit message or file. Evidence must point at the repository's own files or commits, not at this tool's files.
