---
status: proposed
version: prompt v3 (draft 1)
builds_on: prompt v2.1, rubric 1.1
date: 2026-12-13
---

# tc-analyser v3: architecture diagram and quality trade-offs

**Status: proposed.** These prompts have not been run. The runner, validator, scorer and report do not support the two new phases yet (see "Code changes needed").

## What v3 adds

v3 adds the two things planned after v2.1: an **architecture diagram** and a **trade-off analysis between quality characteristics and technical debt**.

```
Phase 1  metrics.py           inventory.json          (unchanged)
Phase 2  debt                 02-debt.json            (v2.1 prompt, label only)
Phase 3  credit               03-credit.json          (v2.1 prompt, label only)
Phase 4  verdict              04-verdict.json         (v2.1 prompt, label only)
         score.py             05-rubric.json          (rubric 1.1, unchanged)
Phase 5  architecture         05b-architecture.json   NEW: components, dependencies, cycles, change coupling
         program              05c-item-components.json NEW: items mapped to components from their evidence files
Phase 6  quality trade-offs   06-tradeoffs.json       NEW: ISO/IEC 25010 effects per item, trade-offs per decision
         score.py             06b-quality.json        NEW: weighted quality profile and component hotspots
report.py                     report.html             NEW sections: architecture diagram, trade-off matrix, quality profile
```

## The main design choice: keep phases 2–4 identical to v2.1

`system.md`, `02-debt.md`, `03-credit.md` and `04-verdict.md` are the v2.1 files with only the version label changed (one line each). The new work runs **after** the verdict, as two separate phases.

Why: the v2.1 reliability study measured phases 2–4. If v3 had asked the debt and credit phases to also tag components and quality effects, every v3 finding and verdict would come from a different prompt. v3 results could then not be compared with v1, v2 or v2.1, and the new fields would have changed the old answers in ways we could not separate. With this design, the debt, credit and verdict results of a v3 run are directly comparable with v2.1, and the architecture and trade-off results are new layers on top of the same items.

The cost of this choice: the debt phase does not see the architecture, so it can miss architecture-level debt (cycles, rule violations, hidden coupling). Phase 6 lists those as `uncovered_architecture_debt`. They are shown in the report but not scored, so the verdict stays comparable.

## Phase 5: architecture (`prompts/v3/05-architecture.md`)

- 6 to 15 components, each a set of path prefixes, with at least 90% coverage of main-source files. Component IDs are `K1`, `K2`, … so they never clash with `D` and `C`.
- Dependencies between components are **measured**: import lines from A's main sources that refer to B, with the command. A flag says whether the build also declares the dependency.
- Up to 10 shaping external libraries, cycles, violations of rules the repository states itself (ArchUnit, import-linter, module-info, docs; never invented), and the 10 component pairs most often changed together in the window. Change coupling without an import dependency is flagged as hidden coupling.
- `docs_vs_code` records where the documented architecture differs from the code.
- The prompt asks for structured data, not a picture. `report.py` draws the diagram from it, so the drawing is deterministic and the report stays offline.

## Phase 6: quality trade-offs (`prompts/v3/06-tradeoffs.md`)

- **Quality model: ISO/IEC 25010:2023**, all nine characteristics with their sub-characteristics, as listed at iso25000.com (checked 2026-12-13): functional suitability, performance efficiency, compatibility, interaction capability, reliability, security, maintainability, flexibility, safety.
- **Effects per item:** 1 to 4 effects, each naming a characteristic, a sub-characteristic, harms or supports, the mechanism, basis and confidence. Two rules against the obvious failure modes:
  - no defaulting to maintainability: the sub-characteristic and mechanism must be named;
  - runtime effects (performance, reliability, security, safety) need code, config or commit evidence, or they are marked inferred with low confidence.
- **Debt can buy quality, credit can cost quality.** Debt items record what the shortcut supports (for example, dual Spring Boot 3 and 4 starters support compatibility). Credit items record what the investment harms (for example, abstraction overhead on time behaviour). This is the trade-off.
- **Per decision:** `deliberate` (cited evidence of intent: a commit message, comment, ADR or issue; a plausible reason does not count), `emergent` (effects conflict but there is no evidence of intent) or `no_tradeoff`. Also a `tradeoff_point` flag (supports one characteristic and harms another, as in ATAM) and `repayment`: what paying the debt down would cost elsewhere, and whether the bought quality is still needed.
- **Up to five sensitivity points**, with evidence.
- **Quality profile:** all nine characteristics, each marked `assessable_from_repo`, because runtime qualities often cannot be judged from code and history. Claude does not compute weights; `score.py` does.
- **Component check:** the program maps items to components from their evidence files (longest path prefix). Claude confirms each mapping or corrects it with a reason.

## Code changes needed (not done)

| File | Change |
|---|---|
| `run_claude.py` | Add phases `architecture` (writes `05b-architecture.json`) and `tradeoffs` (`06-tradeoffs.json`) after `verdict`; add placeholders `{verdict_path}`, `{architecture_path}`, `{item_components_path}`; write `05c-item-components.json` before Phase 6; `PROMPT_VERSION = "v3"`. |
| `run_claude.py` `validate()` | Architecture: unique `K` IDs, edges and coupling refer to known components, integer `import_count`, coverage present. Trade-offs: every D and C item exactly once, valid characteristic and sub-characteristic keys, direction is harms or supports, `intent_evidence` non-empty when `deliberate`, all nine characteristics in `quality_profile`, every decision ID known. Type-check nested objects the same way as the v2.1 shape fix. |
| `score.py` | `item_components(items, architecture)` by longest evidence-path prefix; `quality_profile(items, effects)` = rubric 1.1 item weight split across effects, summed per characteristic and direction; `component_hotspots` = item weights split across `component_ids`. Rubric 1.1 itself is unchanged. |
| `report.py` | Architecture diagram as inline SVG: components as boxes sized by lines and coloured by net debt or credit weight, edges sized by `import_count`, cycles in red, hidden coupling dashed. Also a trade-off matrix (decisions × characteristics, + and −) and a quality-profile chart. |
| `match_runs.py` | Component agreement across runs (Jaccard on path sets) and characteristic-level agreement of effects on matched item clusters (Fleiss' kappa), so the new phases get reliability numbers too. |
| `metrics.py` (recommended) | Compute the module and import graph in Phase 1, without AI, and put it in the inventory. Phase 5 would then group and name components over measured edges instead of counting imports itself, which should make the diagram much more stable from run to run. |

## Open decisions for the team

1. **Who measures dependencies:** Claude in Phase 5 (as drafted), or `metrics.py` in Phase 1 with Claude only grouping and naming? I recommend `metrics.py`: import counting is deterministic work, and the v2.1 study showed that what Claude counts varies between runs.
2. **Quality model scope:** all nine ISO/IEC 25010 characteristics (as drafted), or a subset such as maintainability, performance efficiency, reliability, security, compatibility and flexibility? All nine keeps it standard. `assessable_from_repo` handles the ones that code cannot show.
3. **Should trade-offs affect the verdict?** As drafted, no: rubric 1.1 and the verdict stay as in v2.1. A quality-weighted verdict could be a separate, clearly labelled number later.
4. **Reliability runs for v3:** the same six repositories at the same commits? Phases 2–4 are already measured for v2.1, so a v3 study could run only phases 5 and 6 on the v2.1 run folders, which is cheaper and keeps the items identical.

## Cost (estimate, not measured)

Two extra phases per run. Going by the v2.1 phase times (verdict about 2 minutes, debt and credit about 8), I'd guess architecture at 5–8 minutes and trade-offs at 3–5 minutes, adding roughly $2–4 per run. A smoke run would replace this guess with a measurement.
