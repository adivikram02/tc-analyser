# Phase 4: verdict and self-assessment

Repository: {repo_name}, HEAD {head_short}.
Read with the Read tool: Phase 1 facts {inventory_path}, Phase 2 debt {debt_path}, Phase 3 credit {credit_path}.

Base this phase on those files. Only run commands to resolve a contradiction between them.

## Part 1: verdict

Give two verdicts, each one of "clearly_in_debt", "leaning_debt", "balanced", "leaning_credit", "clearly_in_credit":
- `verdict_window`: what the next change is likely to cost, judged from the window {window_since} to {window_until}.
- `verdict_all_history`: the balance over the repository's whole life.

Use this fixed rubric, which the program also computes independently from your items:

- Item weight = status weight × footprint weight × confidence weight × frequency factor.
- Status weight: debt realised 1.0, potential 0.4; credit realised 1.0, partial 0.6, anticipated 0.3, not_yet_assessable 0, failed 0.
- Footprint weight: small 1, medium 2, large 3.
- Confidence weight, from the lower of the two confidences: low 0.5, medium 0.75, high 1.0.
- Frequency factor: log2(1 + classified commits in the window being judged), with a minimum of 1 for realised, partial, potential and anticipated items. If an item's all-history count is null, use its window count for all history (a lower bound).
- Balance = (credit total − debt total) / (credit total + debt total).
- Verdict: balance ≤ −0.6 clearly in debt; up to −0.2 leaning debt; between −0.2 and 0.2 balanced; from 0.2 leaning credit; ≥ 0.6 clearly in credit.

Report the rubric totals in `rubric`. You may disagree with the rubric verdict: if your judged verdict differs, explain why in `override_reason`; otherwise set it to null.

Name the three items that most influenced the window verdict, and say what the verdict would become if each were wrong.

## Part 2: self-assessment

List which findings you are least confident in, which depend most on inference, what the code and history cannot settle and what data would, which findings another analyst would most likely report differently, and every contradiction between the phase files (resolved or not, and how).

## Part 3: method feedback

Up to five changes to the prompts that would make the analysis more reliable or easier to compare across repositories.

Return JSON in exactly this shape:

{
  "phase": "verdict",
  "prompt_version": "v2.1",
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
