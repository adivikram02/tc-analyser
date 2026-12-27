# Prompt engineering log

Record every prompt version, the settings it ran with, and what it produced. Do not edit a version after its runs have started: create a new version instead.

| Version | Date frozen | Model | Claude Code | Settings | Runs | Main results |
|---|---|---|---|---|---|---|
| manual | Oct 2026 | Opus 5.5 | 2.1.305 | interactive phases | yolov5 | leaning debt (window), leaning credit (all history) |
| v1 | Oct 2026 | default (Opus 5.5, 1M context) | 2.1.280–2.1.305 | free-form weighting, raw frequencies | yolov5, 6 + 7 repos | 11 of 14 repos lean debt in the window; credit "realised" 91–94%; 126 blocked commands in batch 2; missing counts in Dubbo and MLflow |
| v2.0 | not frozen (pilot) | claude-opus-5-5 | 2.1.280 (prof runs), 2.1.310 (smoke test) | MIN_INTEREST=2, MIN_CASHIN=3, window 24 months; rescored with rubric 1.1 | resilience4j smoke test; 6 repos x 1 run (`v2-single`, Dec 8–9) | 0 blocked commands; credit realised 53% (36 of 68), debt realised 92%; rubric 1.1 matches Claude's verdict in 5 of 6 (window) and 6 of 6 (all history); about $6.43 and 18.6 min per repo; found the issues fixed in v2.1 |
| v2.1 | Dec 13, 2026 | claude-opus-5-5 | 2.1.280 (all 24 runs) | as v2.0; rubric 1.1 (null all-history count filled from window; floor 1 for realised, partial, potential, anticipated), stated in the verdict prompt; evidence must be objects naming a file or commit; shape fix added before the main batch (see below) | v2.1: 6 repos x 3 runs; v2.1-reworded: 6 x 1 run; all at the pinned commits, all finished first attempt | window verdicts: debezium B x3; resilience4j LD x3; zookeeper LD x3; scikit-learn B x3; transformers LD, LD, B; dubbo LD, CD, LD; no run flips sign, every difference is one step. Rubric 1.1 vs Claude: 23 of 24 (window), 21 of 24 (all history); not independent, Claude sees the rubric. Item level before labelling: mean pairwise F1 0.61-0.77, dubbo 0.37. $200.55 incl. smoke test (about $7.73 and 20 min per run) |
| v2.1-reworded | same as v2.1 | same | 2.1.280 | same settings, reworded prompts | 6 x 1 run | window verdicts: debezium B, resilience4j LD, zookeeper LD, scikit-learn LD, transformers LD, dubbo CD; each the same as the v2.1 runs or one step away |
| v3J | _date of freeze_ | claude-opus-5-5 | _same as v2.1 (2.1.280)_ | phases 2-4 = v2.1 prompts (label only); new phases 5, 6a, 6b on copies of the v2.1 runs (`--from-tag v2.1`); Phase 1b archmetrics.py schema 3J.1 (split 35%/100 files/2-40 groups, sweeps >50 files or >50% of units, coupling >= 5 shared commits); rubric 1.1 unchanged | _to fill_ | _to fill_ |

## v1 to v2 changes

See "What's new in v2" in README.md. Motivation, from the v1 runs:
- All 13 v1 verdict phases asked for typed frequencies (interest or cash-in commits, not touched files).
- Most asked for a shared decision register, a fixed rubric and one counting convention.
- 126 commands were blocked in batch 2, mostly pipes to non-allowed tools and `cd` or `git -C`, causing missing counts.
- Credit "realised" was 91–94%, including items used once in six years and bot-driven cash-ins.

## Calibration note on the rubric

Applying the v2 rubric to the v1 items (which lack typed frequencies, so this is only indicative) gives the same window verdict as Claude in 4 of 13 repositories and the same all-history verdict in 1 of 13. The rubric is less extreme than Claude's own judgement and shows little difference between the window and all history. Decide whether the rubric is the primary verdict or a reference before the reliability runs, and do not tune its weights to match Claude's verdicts, since that would make the comparison circular.

## Rubric 1.1 (Dec 12, 2026)

The rubric is computed afterwards in `score.py`, so changing it needs no new Claude runs; every run is rescored with the current version. Changes from 1.0, both raised by the v2 verdict phases themselves:

1. **Missing all-history counts fall back to the window count.** In Transformers, Phase 2 classified only window commits for all 13 debt items, so rubric 1.0 scored all-history debt as 0 and returned "clearly in credit" (+1.0). Window commits are part of all history, so the window count is a valid lower bound.
2. **Realised and partial items get the same frequency floor of 1 as potential and anticipated items.** In 1.0, log2(1 + 0) = 0 gave a realised item with no window commits zero weight, less than a potential item. Four of six verdict phases flagged this. It mostly removed old credit (paid off before the window) and turned three window verdicts into "clearly in debt".

Effect on the six `v2-single` runs (window verdict): resilience4j, ZooKeeper and Dubbo move from "clearly in debt" to "leaning debt"; the others are unchanged. Agreement with Claude's own window verdict rises from 4 to 5 of 6; both earlier disagreements (ZooKeeper, Dubbo) were Claude overriding the rubric one step milder, citing the same issue.

The v2.0 prompts describe rubric 1.0; the v2.1 prompts describe rubric 1.1, so Claude's own rubric totals and the program's are computed the same way. The program's rubric is the primary rubric verdict; Claude's verdict is its judged verdict.

## Pipeline fixes after the v2-single runs (in v2.1)

- Validation now rejects evidence written as free text (one of 12 phase outputs, resilience4j debt, used text instead of objects); this triggers the usual repair.
- Coverage logging matched no files on the professor's machine (symbolic-link paths); it now matches on the session's working directory.
- `match_runs.py` handles text evidence, always rescores with the current rubric, and uses a wider borderline band (0.15–0.40) for human labelling, because the 0.30 threshold missed clearly matching items whose evidence was cited differently.

## v2.1 shape fix (Dec 13, 2026, before the main batch)

The resilience4j smoke test crashed because Claude wrote `credit_test` as a sentence instead of an object, and the validator broke before the repair step could run (the same kind of bug as the v2 text evidence, in other fields). `run_claude.py`, `score.py` and `report.py` now treat a wrongly shaped `credit_test`, `frequency`, `classified` or `bots_excluded` as a validation problem, which triggers the repair step; `tests/test_validate_shapes.py` is built from the real failing answer. Acceptance rules are unchanged. All 24 runs used it (`v2.1-shape-fix.patch`, included in this folder's code). After their one repair, two runs still had sentence-form evidence: dubbo run-3 (all 13 credit items) and zookeeper run-1 (1 item); both are scored and matched (paths are taken from the text).

## v3J (Dec 15, 2026)

See `V3J-DESIGN.md`. Prompt changes relative to v2.1: phases 2-4 only the version label (`prompts/v3J/` vs `prompts/v2.1/`, checked with diff); new `05-architecture.md`, `06a-effects.md`, `06b-tradeoffs.md`. Relative to the professor's draft (`prompts/v3-prof-draft1/`): Claude no longer counts imports or co-changes (Phase 1b measures them), Phase 6 is split in two, each item has one primary effect, and the fields that follow from the effects (decision supports and harms, trade-off point, profile rankings) are computed by `quality.py` instead of written by Claude.

Before the v3J runs: fill in the date and Claude Code version above, and do not change the Phase 1b settings during the runs (they change every component graph).

## v3.1 (Dec 18, 2026)

Prompt changes relative to v3J: `06a-effects.md` (required `counter_effect`, or null with `counter_effect_note`; at most two other secondary effects; tool files are not evidence), `06b-tradeoffs.md` (a `quote` for every intent evidence entry, checked against the repository; zero to five sensitivity points with no target number). Phases 2-5: version label only. Pipeline: up to two repair rounds; Phase 1b schema 3.1 (test-scope dependencies not declared). Before the large study, compare v3.1 with v3J on the same items (README, "What's new in v3.1", step 1) and record the result here.
