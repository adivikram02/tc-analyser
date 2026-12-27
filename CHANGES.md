# v3.1: fixes from the v3J study, and tools for a 100+ repository study (Dec 2026)

Phases 2-5 prompts are unchanged apart from the version label, so v3.1's debt, credit, verdict and architecture results stay comparable with v2.1 and v3J. The changes target what the v3J study (6 repositories x 3 runs) showed to be unstable or unchecked.

**Quality trade-offs (phases 6a, 6b)**
- `counter_effect` is a required field for every item: what a debt bought (supports) or what a credit costs (harms), or null with `counter_effect_note` saying what was checked. In v3J this question was answered only if Claude chose to add an optional secondary effect; it was the least stable judgement (Fleiss' kappa -0.14 to 0.66) and suspiciously frequent (78% of debt items). Other secondary effects: at most two.
- Evidence of intent is verified: every `intent_evidence` entry needs a `quote` of at least three words, and the validator checks that it appears in the cited commit's message or patch, or in the cited file (quotes split at "..." are checked part by part). A quote that is not found triggers a repair.
- Sensitivity points are "zero to five, only where evidence shows them" (in v3J every run gave exactly five).
- Evidence pointing at the tool's own files (arch-units.md, the JSON files of earlier phases, run folders) is rejected.

**Pipeline**
- Up to two repair rounds (was one): in v2.1, two runs still had text evidence after their single repair. This applies to every phase.
- Phase 1b ignores test-scope dependencies (Maven `<scope>test</scope>`, Gradle `test*` configurations) when marking an import as declared in the build. Claude noticed one such case in Debezium.

**Large studies**
- `reliability.py`: repositories are prepared (clone, Phase 1, Phase 1b) in parallel, and a repository that cannot be prepared is skipped and listed instead of stopping the batch; `--max-cost` stops starting new runs once the runs under the tag have cost that much (rerun with a higher cap to continue). Default tag `v3.1`.
- New `pin_repos.py`: pins every repository in a list to its current default-branch commit, so the study analyses fixed snapshots.

**Not changed, and why:** blank all-history counts were only 7% of items in the v2.1 runs, and all-history counts are usually 1.6-3.5 times the window counts. The similarity of the two balances comes mainly from each run listing the 10-15 items that matter today (debt repaid long ago never enters the ledger), which is a limitation to state, not a bug.

---

# v3J.1: the human labels are now used (Dec 2026)

Reported by Aditya: no script read `borderline.csv`, `match_runs.py` could not read labels at all, and `match_v3.py --clusters` dropped items marked "no" instead of keeping them as their own group. So the labels would not have changed any number. Analysis scripts only; prompts and runs are unchanged.

- New `labels.py`: `agree` (Cohen's kappa, raw agreement and a disagreement list for two labellers) and `apply` (labelled groups from the final labels: "no" items leave their group, "yes" borderline pairs are merged transitively, contradictions and debt-credit merges stop the script with a list, blank labels keep the matcher's decision).
- `match_runs.py --clusters`: statistics from the labelled groups, written to `comparison-labelled/` and `reliability-<tag>-labelled.*`. A labelled group may hold several items from one run (the "part of" rule), so pairwise F1 now counts each run's matched items, the "found in two or more runs" share counts distinct runs, and status, category and count agreement use groups with exactly one item per run (the count is reported). Without labels the results are identical to before (checked: the v2.1 F1 values reproduce exactly).
- `match_v3.py --clusters` takes `labels.py`'s output (it refuses a raw clusters.csv), skips repositories without a labels file instead of silently using the matcher, and writes `reliability-<tag>-labelled-v3.*`.
- `tests/test_labels.py`.

---

# v3J: architecture and quality trade-offs (Dec 15, 2026)

Built on v2.1 with the shape fix applied (the exact code of the 24 v2.1 runs). Design and reasons: `V3J-DESIGN.md`.

**New files**
- `archmetrics.py`: Phase 1b, no AI. Main-source files, build units (with automatic splitting of a dominant unit), Java and Python import graph, declared Maven and Gradle dependencies, external libraries, window change coupling without merges, bots and sweep commits. Writes `arch-metrics.json` and `arch-units.md`.
- `arch.py`: component graph from Claude's grouping (dependencies, cycles as strongly connected components, normalised and hidden coupling) and the item-to-component map (`05c`, `05d`).
- `quality.py`: ISO/IEC 25010:2023 keys; derives decision supports and harms, trade-off point, trade-off type, the weighted profile, item rankings, hotspots (`06a-decisions.json`, `06c-quality.json`).
- `report_v3.py`: architecture diagram (inline SVG), component and coupling tables, quality profile, trade-off matrix, effects, sensitivity points, findings.
- `match_v3.py`: adjusted Rand index and best-match Jaccard of components; Fleiss' kappa of primary characteristic, sub-characteristic, opposite effect and trade-off type on items found in every run; profile cosine.
- `prompts/v3J/`: phases 2-4 from v2.1 (label only), `05-architecture.md`, `06a-effects.md`, `06b-tradeoffs.md`.
- `tests/test_v3.py` (offline tests with fixture repositories), `tests/mock_claude.py` (stand-in for `claude`).
- `docs/V3-DESIGN-prof-draft1.md`, `prompts/v3-prof-draft1/`: the professor's draft, for reference.

**Changed files**
- `run_claude.py`: phases architecture, effects, tradeoffs; their validators (every unit in exactly one component, ISO keys, primary effect direction, runtime-evidence rule, evidence objects everywhere, every item and decision exactly once, nine characteristics); program steps after each phase; runs `archmetrics.py` when needed; default prompts `prompts/v3J` and all six phases; records the prompt folder name as the prompt version.
- `reliability.py`: `--from-tag` copies finished runs and runs only the new phases; computes Phase 1b once per repository; default tag `v3J`.
- `report.py`: shows the v3J sections when their files exist.
- `inspect_run.py`: architecture and trade-off lines, two new checklist items (items placed in components; primary effects not mostly maintainability).
- `analyse.py`: all six phases by default.
- `README.md`, `PROMPT_LOG.md` (v2.1 rows filled in with the study results; shape fix; v3J row).

**Unchanged:** `metrics.py`, `score.py` (rubric 1.1), `match_runs.py`, the v2.1 prompts.

---

# v2.1: changes after the v2-single runs

v2.1 merges two sets of fixes found in the professor's six `v2-single` runs (debezium, dubbo, resilience4j, scikit-learn, transformers, zookeeper, Dec 8–9): Student B's v2.1 patch and Student A's pipeline fixes. Everything was tested on those six runs.

The v2.0 prompts (`prompts/v2/`, `prompts/v2-reworded/`) are kept unchanged as the record of what the pilot runs used. The reliability study uses v2.1 for every run.

## 1. Rubric 1.1 (`score.py`, both `04-verdict.md`)

- **Null all-history counts fall back to the window count** (a lower bound, since all history contains the window). Items filled this way are listed as `all_history_filled_from_window`. Transformers' all-history rubric went from "clearly in credit" (+1.00, all 13 debt counts null) to "leaning debt" (−0.30), matching Claude.
- **Frequency floor of 1 for realised and partial items**, as already for potential and anticipated. In 1.0, a realised item with no window commits had zero weight, less than a potential item; four of six verdict phases flagged this.
- Both verdict prompts state both rules, so Claude's rubric totals match the program's.
- `RUBRIC_VERSION = "1.1"` is recorded in every run log and `05-rubric.json`.

Rubric 1.1 on the six pilot runs (window / all history):

| Repo | Rubric 1.1 | Claude |
|---|---|---|
| resilience4j | leaning debt (−0.51) / leaning debt (−0.32) | clearly in debt / leaning debt |
| zookeeper | leaning debt (−0.54) / leaning debt (−0.48) | leaning debt / leaning debt |
| dubbo | leaning debt (−0.57) / leaning debt (−0.35) | leaning debt / leaning debt |
| debezium | balanced (−0.12) / balanced (−0.10) | balanced / balanced |
| scikit-learn | leaning debt (−0.29) / balanced (−0.11) | leaning debt / balanced |
| transformers | leaning debt (−0.33) / leaning debt (−0.30) | leaning debt / leaning debt |

Agreement: 5 of 6 (window), 6 of 6 (all history). Without the floor, resilience4j, ZooKeeper and Dubbo were "clearly in debt" in the window and agreement was 4 of 6.

## 2. Evidence format (`run_claude.py`, `score.py`, `report.py`, `match_runs.py`)

- The validator rejects evidence entries that are not objects or that name neither a file nor a commit, which triggers the repair step (only resilience4j's debt phase was affected).
- `score.evidence(item)` turns leftover strings into `{"note": ...}`, so reports and matching no longer crash on older runs.
- `match_runs.py` extracts file paths from text evidence, so items with text evidence still get file overlap when matched.

## 3. Rescoring everywhere (`report.py`, `inspect_run.py`, `match_runs.py`)

All three recompute the rubric from the items with the current `score.py` instead of reading the saved `05-rubric.json`, so a run scored with an older rubric is never shown with stale numbers. The report shows the rubric version and the filled items.

## 4. Logging (`run_claude.py`)

- Coverage ("files read") matches paths against the repository path, its resolved path and the session's working directory from the stream log. On the professor's machine, symbolic-link paths made it report 0 files read.
- Every run records `prompt_version` and `rubric_version`.

## 5. Health check (`inspect_run.py`)

Missing window counts on `not_yet_assessable` credit items (9 in the pilot, all with a reason, 0 weight) are counted separately instead of as checklist failures. Filled all-history counts are reported.

## 6. Matching (`match_runs.py`)

Borderline band for human labelling widened from 0.20–0.40 to 0.15–0.40: comparing v1 and v2 showed clearly matching items scored 0.2–0.3 when they cited different evidence.

## 7. Version labels and prompts

- `PROMPT_VERSION = "v2.1"`, default prompts `prompts/v2.1`, default tag `v2.1` in `reliability.py` and `match_runs.py`.
- Prompts write `"prompt_version": "v2.1"` or `"v2.1-reworded"`.
- The reworded system prompt no longer says it is a "reworded variant".

## Commands for the study

```
python3 reliability.py repos-reliability.txt --only resilience4j --runs 1 --tag v2.1-smoke
python3 inspect_run.py runs/resilience4j/v2.1-smoke/run-1
python3 reliability.py repos-reliability.txt --runs 3 --jobs 6 --tag v2.1
python3 reliability.py repos-reliability.txt --runs 1 --jobs 6 --tag v2.1-reworded --prompts prompts/v2.1-reworded
python3 match_runs.py runs --tag v2.1 --compare reworded=runs/{repo}/v2.1-reworded
```

Estimated cost from the pilot: about $6.40 and 19 minutes per run, so about $155 for all 24 runs.
