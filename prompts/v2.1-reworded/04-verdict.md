# Phase 4: verdict and self-assessment

You are analysing {repo_name} at HEAD {head_short}.
Use the Read tool to open the Phase 1 measurements {inventory_path}, the Phase 2 debt findings {debt_path} and the Phase 3 credit findings {credit_path}. Work from these files, and run commands only when you need to settle a contradiction between them.

## Part 1: the verdict

Return two verdicts, each chosen from "clearly_in_debt", "leaning_debt", "balanced", "leaning_credit" and "clearly_in_credit": `verdict_window`, which estimates what the next change will cost based on the period {window_since} to {window_until}, and `verdict_all_history`, which judges the balance across the whole life of the repository.

Apply this fixed rubric; the program will also calculate it from your items:
- Each item's weight is its status weight times its footprint weight times its confidence weight times its frequency factor.
- Status weights: realised debt 1.0, potential debt 0.4; realised credit 1.0, partial 0.6, anticipated 0.3, not_yet_assessable 0, failed 0.
- Footprint weights: small 1, medium 2, large 3.
- Confidence weight comes from the lower of the two confidences: low 0.5, medium 0.75, high 1.0.
- Frequency factor: log2(1 + classified commits in the period being judged), never below 1 for realised, partial, potential and anticipated items. Where the all-history count is missing, take the window count instead, as a lower bound.
- Balance is (credit total minus debt total) divided by (credit total plus debt total).
- Map the balance to a verdict: −0.6 or less is clearly in debt; above that up to −0.2 is leaning debt; between −0.2 and 0.2 is balanced; from 0.2 up to 0.6 is leaning credit; 0.6 or more is clearly in credit.

Put the rubric totals in `rubric`. If your own judgement differs from the rubric verdict, explain why in `override_reason`; if not, set it to null. Then name the three items with the most influence on the window verdict and state what the verdict would be if each turned out to be wrong.

## Part 2: self-assessment

Report the findings you are least sure of, the ones resting most on inference, the questions the code and history cannot answer (and the data that would answer them), the findings a different analyst would most likely report differently, and every contradiction between the phase files, saying whether and how you resolved it.

## Part 3: method feedback

Suggest at most five changes to the prompts that would make the analysis more reliable or easier to compare between repositories.

Return JSON in exactly this shape:

{
  "phase": "verdict",
  "prompt_version": "v2.1-reworded",
  "verdict_window": "leaning_debt",
  "verdict_all_history": "leaning_credit",
  "rubric": {
    "window": {"debt_total": 0.0, "credit_total": 0.0, "balance": 0.0, "verdict": "leaning_debt"},
    "all_history": {"debt_total": 0.0, "credit_total": 0.0, "balance": 0.0, "verdict": "leaning_credit"}
  },
  "override_reason": null,
  "weighing_notes": "anything the rubric does not capture, in a few sentences",
  "key_items": [{"id": "D1", "why": "why it mattered", "verdict_if_wrong": "balanced"}],
  "self_assessment": {
    "least_confident": [{"id": "C4", "reason": "why"}],
    "most_inferred": [{"id": "D9", "reason": "why"}],
    "undeterminable": [{"question": "what could not be settled", "data_needed": "what would settle it"}],
    "likely_to_differ": [{"id": "D3", "reason": "why"}],
    "contradictions": [{"description": "what disagrees", "resolved": true, "resolution": "what you found, with the command used, or null"}]
  },
  "method_feedback": ["suggestion"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}
