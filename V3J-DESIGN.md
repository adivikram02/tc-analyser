---
status: ready for a smoke run (tested offline; not yet run with Claude)
version: prompt v3J (draft 1)
builds_on: prompt v2.1 + shape fix, rubric 1.1, the professor's V3-DESIGN.md (draft 1, Dec 13, 2026)
date: 2026-12-15
---

# tc-analyser v3J: architecture diagram and quality trade-offs

v3J is a runnable implementation of the professor's v3 design (kept in `docs/V3-DESIGN-prof-draft1.md`, prompts in `prompts/v3-prof-draft1/`). It keeps the design's main choice and its two new layers, and changes how they are produced so that the results are more stable from run to run and can be measured.

## What stays from the professor's design

- **Phases 2–4 are the v2.1 prompts.** `prompts/v3J/system.md`, `02-debt.md`, `03-credit.md` and `04-verdict.md` differ from `prompts/v2.1/` only in the version label (checked with `diff`). Rubric 1.1 and `score.py` are unchanged.
- **The new work runs after the verdict**, so v3J's debt, credit and verdict results stay comparable with v2.1, and architecture-level debt the debt phase missed is listed (`uncovered_architecture_debt`) but not scored.
- **ISO/IEC 25010:2023, all nine characteristics**, with `assessable_from_repo` for qualities that code and history cannot show; the rules against defaulting to maintainability and against unevidenced runtime claims; debt can buy quality and credit can cost quality; deliberate needs written evidence of intent; repayment; up to five sensitivity points.
- **The diagram is drawn by `report.py`** from structured data, as inline SVG.
- **Reliability runs reuse the six repositories at the same commits**, and run only the new phases on the existing v2.1 runs (the design's open decision 4).

## What v3J changes, and why

Principle: anything a script can compute, a script computes. The v2.1 study showed that Claude's counts and JSON shapes vary between runs.

| # | Change | Why |
|---|---|---|
| 1 | **`archmetrics.py` (Phase 1b, no AI) measures the architecture**: main-source files, build units, the import graph between units, which dependencies the build declares, external libraries, and change coupling. Claude no longer counts imports. | The design's open decision 1 (it recommended this). Counting imports is mechanical and easy to get wrong in Java (same-package classes need no import, wildcard and nested-class imports, package-to-folder mapping) and Python (relative imports). |
| 2 | **Phase 5: Claude only groups units into 6–15 components and names them.** Every unit must be in exactly one component; the validator rejects anything else. `arch.py` computes the component dependencies, cycles and coupling from the grouping. | Two runs that group the units the same way get exactly the same diagram, and run-to-run differences become measurable as grouping differences (adjusted Rand index). |
| 3 | **Change coupling is normalised and filtered**: confidence = shared commits / commits of the less-changed component, at least 5 shared commits; merges, bot commits and sweep commits (more than 50 main-source files, or more than half the units) are skipped. Hidden coupling is computed, not judged. | Raw "most often changed together" counts favour large components, and a formatting sweep links everything. |
| 4 | **Phase 6 is split into 6a (effects per item) and 6b (intent, repayment, sensitivity points, assessability, findings).** | One answer with 20–50 items × 4 effects plus decisions and a profile is the kind of large answer that came back mis-shaped in v2.1. |
| 5 | **One primary effect per item** (what a debt item harms most; what a credit item supports most), plus up to three secondary effects. | "1 to 4 effects" makes run-to-run agreement hard to measure. The primary effect gives one comparable label per item for Fleiss' kappa. |
| 6 | **`quality.py` derives what follows from the effects**: each decision's supports and harms, `tradeoff_point`, `tradeoff_type` (deliberate = trade-off point + evidence of intent; emergent = trade-off point without it; no_tradeoff otherwise), the weighted profile, the item rankings per characteristic and component hotspots. | If Claude writes these it can contradict its own effects. Claude's job per decision is the part a script cannot do: finding evidence of intent and judging repayment. |
| 7 | **Evidence has one format everywhere** (a list of `{file, lines, commit, note}` objects), and `basis` and `confidence` have listed values; validator rules: `observed` needs evidence, a runtime effect without evidence must be `inferred` with confidence `low`. | The v2.1 shape bugs came from mixed formats. |
| 8 | **`reliability.py --from-tag v2.1`** copies each v2.1 run (originals are never changed) and runs only phases 5–6, reusing that run's `inventory.json`, so the window and items are identical. | The window is measured from the HEAD commit date, so it would not drift anyway, but copying makes it explicit and traceable (`source.json`). |
| 9 | **`match_v3.py`** measures reliability of the new phases (below). | The design listed this as a code change; it is needed for paper-level numbers. |

## Pipeline

```
Phase 1   metrics.py       inventory.json                (unchanged)
Phase 1b  archmetrics.py   arch-metrics.json, arch-units.md   NEW, no AI: units, imports, declared deps, externals, coupling
Phase 2   debt             02-debt.json                  (v2.1 prompt)
Phase 3   credit           03-credit.json                (v2.1 prompt)
Phase 4   verdict          04-verdict.json, 05-rubric.json  (v2.1 prompt, rubric 1.1)
Phase 5   architecture     05b-architecture.json         Claude: group units into components, name them, style, stated rules, docs vs code
          arch.py          05c-component-graph.json      program: component dependencies, cycles, coupling, hidden coupling
                           05d-item-components.json      program: items mapped to components from their evidence files
Phase 6a  effects          06a-effects.json              Claude: primary + secondary ISO 25010 effects, component check
          quality.py       06a-decisions.json            program: per decision, supports, harms, trade-off point
Phase 6b  tradeoffs        06b-tradeoffs.json            Claude: intent evidence, repayment, sensitivity, assessability, findings
          quality.py       06c-quality.json              program: trade-off types, weighted profile, hotspots
report.py                  report.html                   NEW sections: architecture diagram and tables, trade-off matrix, quality profile
```

`run_claude.py` runs `archmetrics.py` automatically before Phase 5 if `arch-metrics.json` is missing.

## How the measurements work

**Main source**: tracked `.java` or `.py` files that are not tests (the `metrics.py` rules, plus `conftest.py`, `testing/` and `test_*` folders) and not in test, demo, example, sample, benchmark or docs folders or modules. For Java, only folders above `src/` are checked, so a package such as `org.demo` is not mistaken for a demo folder.

**Units**: Java, the deepest folder with a `pom.xml`, `build.gradle` or `build.gradle.kts`; Python, each top-level package plus one level of subpackage. A unit holding more than 35% of the main-source files (and at least 100 files) is split one folder level deeper, when that gives 2 to 40 groups. On the study repos this splits ZooKeeper's `zookeeper-server` into its packages (`server/quorum`, `server/persistence`, ...); Transformers' `models` (554 model folders) stays one unit.

**Imports**: Java, `import` lines resolved to classes by package and file name (nested classes by stripping segments; wildcard imports count once per target unit); same-package references need no import and are not counted. Python, `ast` over every `import` and `from ... import` (relative imports resolved; imports inside functions and `TYPE_CHECKING` blocks counted). Declared dependencies: Maven `<dependency>` artifactIds (not `dependencyManagement`) or Gradle `project(':x')`. An import that the build does not declare usually relies on a transitive dependency.

**Item placement**: each evidence file maps to a unit (main-source file; else the longest unit path; else, for a test file, the main package it mirrors; else the build module), then to its component. An item gets the components holding at least 25% of its mapped files (at most three). Items with no mappable file use the files changed by their evidence commits. Claude confirms or corrects the placement in Phase 6a, with a reason.

**Weights** (06c): rubric 1.1 item weight (window and all history), split over the item's effects (primary 0.5 and the rest equally over secondary effects; a primary alone carries 1.0), and equally over its components. None of this changes the verdict (the design's open decision 3).

Measured at the pinned commits (Phase 1b, under 15 seconds each):

| Repo | Main-source files | Units | Unit dependencies | Window commits used for coupling |
|---|---|---|---|---|
| resilience4j | 732 | 26 | 124 | 49 |
| ZooKeeper | 485 | 30 | 116 | 104 |
| Dubbo | 2,404 | 71 | 255 | 181 |
| Debezium | 1,850 | 49 | 183 | 1,740 |
| scikit-learn | 346 | 32 | 145 | 919 |
| Transformers | 3,239 | 13 | 64 | 4,831 |

## Reliability measures (`match_v3.py`)

- **Components:** adjusted Rand index between the runs' file-to-component groupings (1 = identical, 0 = chance; IDs and names do not matter) and mean best-match Jaccard.
- **Effects**, on items the matcher finds in every run: Fleiss' kappa (and the share of items where all runs agree) for the primary characteristic, the primary sub-characteristic, whether a debt bought or a credit cost a quality, and the derived trade-off type of the item's decision; mean Jaccard of the units under each item's components.
- **Whole repository:** mean pairwise cosine similarity of the quality profile; decision counts; uncovered architecture debt counts; assessability per characteristic.

Item matching uses `match_runs.py`'s matcher, so it inherits its known undercount. After the human labelling of `clusters.csv`, rerun with `--clusters labelled/{repo}/clusters.csv` for the final numbers.

Consistency is not correctness. Two cheap checks to add: compare components and dependencies with an independent tool (`jdeps` for Java, `pydeps` for Python) and with documented architectures (Dubbo, ZooKeeper); compare `uncovered_architecture_debt` with Designite's architecture smells; hand-check about 20 trade-offs.

## Limitations

- Python `.pyx`/`.pxd` (Cython) files are not parsed, so scikit-learn's Cython modules add no import edges (their evidence files are still placed, by folder).
- Java same-package references and reflection or SPI loading (e.g. `META-INF/services`) are not import edges. SPI use is exactly where Phase 5's style description and `docs_vs_code` matter.
- Coupling uses only files that exist at HEAD; renamed files' older history is not mapped.
- Large Python subpackages that split into more than 40 folders (Transformers `models`) stay one unit.

## Tests and cost

- `python3 tests/test_v3.py`: Java and Python fixture repositories built on the fly (units, imports incl. wildcard, nested, static and relative imports, declared dependencies, cycles, coupling, bot skipping, item placement), unit splitting, all three validators, the derived trade-off fields and weights, and the agreement statistics. `python3 tests/test_validate_shapes.py` is the v2.1 shape-fix test.
- `tests/mock_claude.py` stands in for the `claude` command (put a `claude` wrapper that runs it first on `PATH`). With it, all six phases and `reliability.py --from-tag` ran end to end on the real resilience4j repository, including a forced validation failure and repair. Its answers are mechanical; they test the plumbing, not the analysis.
- Cost is not measured yet. Phases 5, 6a and 6b mostly read files the program prepared; a guess is $2–4 per run, so about $50–100 for the 24 v2.1 runs. The smoke run gives the real number.
