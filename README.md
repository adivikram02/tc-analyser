# tc-analyser: technical debt and technical credit analysis

A proof of concept that takes a GitHub repository and produces an analysis of its **technical debt** and **technical credit**, ending in a self-contained HTML report.

## Paper

This repository accompanies the paper *Measuring Technical Debt and Technical Credit in Software Repositories* (Vishal Rajpal, Jayraj Magar, Aditya Vikram Singh, Northeastern University). It contains the tool (version 3.1), every prompt version, the analysis outputs, the human labels and the correctness ratings used in the paper:

- `runs/<repo>/<tag>/run-k/`: the analyses (findings, verdicts, rubric scores, run logs and raw agent transcripts). The cloned repositories themselves are not included; `inventory.json` records the exact commit of each.
- `labels/`: the hand labels of uncertain matches and the agreement between the two labellers.
- `repos-reliability.txt`: the six systems of the reliability study at their pinned commits.
- `repos-study-pinned.txt`: the 171 systems of the large study at their pinned commits.
- `correctness/`: the random sample of 40 classified commits and 20 findings, with both raters' answers.
- `sensitivity/`: the script and output that recompute the 171 balances under the alternative scoring rules.

The tool needs Python 3.11 or later (standard library only), git, and Claude Code; the paper's runs used Claude Code 2.1.280 with the `claude-opus-5-5` model.

## What's new in v3.1

v3.1 fixes what the v3J study showed to be unstable or unchecked, and adds tools for a study of 100+ repositories. See `CHANGES.md` for the details. In short: every item must now say what a debt bought or a credit costs (or that nothing was found); quoted evidence of intent is checked against the repository; sensitivity points have no quota; the tool's own files are not accepted as evidence; a second repair round; test-scope build dependencies no longer count as declared; parallel, fault-tolerant preparation, a cost cap, and `pin_repos.py`.

### 1. Check that v3.1 is more stable than v3J (before the large study)

Run only the trade-off phases of v3.1 on copies of the v2.1 runs of two repositories, three runs each, so the items are identical to v3J and any difference comes from the v3.1 prompts (about $25):

    python3 tests/test_v3.py && python3 tests/test_labels.py
    python3 reliability.py repos-reliability.txt --from-tag v2.1 --tag v3.1-check --only resilience4j,debezium --runs 3 --jobs 6
    python3 match_v3.py runs --tag v3.1-check --clusters 'labels/{repo}/labelled-clusters.csv'

Compare the "opposite effect" and "trade-off type" kappas with v3J (resilience4j 0.66 and 0.36; Debezium -0.14 and 0.23).

### 2. The large study

    python3 pin_repos.py repos-study.txt --out repos-study-pinned.txt          # list of "name url"
    python3 reliability.py repos-study-pinned.txt --runs 1 --jobs 6 --tag v3.1 --only <10 names> --max-cost 150   # pilot
    python3 reliability.py repos-study-pinned.txt --runs 1 --jobs 6 --tag v3.1 --max-cost 1300                    # all

A full run costs about $12 and 30 minutes per repository (v2.1 phases about $7.73, v3J phases about $3.98). Finished phases are skipped, so the same command resumes an interrupted or capped batch.

## What's new in v3J

v3J adds the two layers planned after v2.1, an **architecture diagram** and a **trade-off analysis between ISO/IEC 25010 quality characteristics and technical debt**, as phases 5 and 6. It implements the professor's v3 design (`docs/V3-DESIGN-prof-draft1.md`) with the changes described in **`V3J-DESIGN.md`**. In short:

- Phases 2–4 are exactly the v2.1 prompts (only the version label differs), and rubric 1.1 is unchanged, so v3J's debt, credit and verdict results are comparable with v2.1.
- **`archmetrics.py`** (no AI) measures units, imports, declared dependencies, external libraries and change coupling. In Phase 5 Claude only groups the units into components and names them; **`arch.py`** computes the component graph and places the items.
- Phase 6 is split into **6a** (one primary and up to three secondary quality effects per item) and **6b** (evidence of intent, repayment, sensitivity points, what the repository can show, findings). **`quality.py`** derives trade-off points and types, the weighted quality profile and hotspots.
- **`reliability.py --from-tag v2.1`** runs only the new phases on copies of the finished v2.1 runs. **`match_v3.py`** measures how stable the new phases are across runs.
- The report gains an architecture section (diagram, components, cycles, coupling) and a quality trade-offs section (profile, trade-off matrix, effects, findings).

### Commands for the v3J study (on the existing v2.1 runs)

Run from the tool folder, in the same `runs/` folder that holds the v2.1 runs, with the same Claude Code version as the v2.1 runs (2.1.280) and auto-updates off (`export DISABLE_AUTOUPDATER=1`).

    # 0. Offline checks (no Claude, no cost)
    python3 tests/test_v3.py
    python3 tests/test_validate_shapes.py

    # 1. Smoke test: one repository, one run, then check it
    python3 reliability.py repos-reliability.txt --from-tag v2.1 --tag v3J --only debezium --runs 1
    python3 inspect_run.py runs/debezium/v3J/run-1
    open runs/debezium/v3J/run-1/report.html

    # 2. All 18 v2.1 runs (6 repositories x 3); finished runs are skipped, so this continues the smoke test
    python3 reliability.py repos-reliability.txt --from-tag v2.1 --tag v3J --runs 3 --jobs 6

    # 3. Reliability of the new phases
    python3 match_v3.py runs --tag v3J

Each `runs/<repo>/v3J/run-k` starts as a copy of `runs/<repo>/v2.1/run-k` (the v2.1 folders are never changed; `source.json` records where it came from). Optional: `--from-tag v2.1-reworded --tag v3J-reworded --runs 1` adds the reworded runs.

To run all six phases on a new repository: `python3 analyse.py <url-or-path>`. To rerun exactly v2.1: `--prompts prompts/v2.1 --phases debt,credit,verdict`.

## Definitions

- **Technical debt:** a shortcut or sub-optimal choice that makes future change more expensive. The recurring extra cost is the "interest".
- **Technical credit** (Gorton, Bucaioni and Pelliccione, CACM): a design decision that cost more up front but makes future change cheaper. Credit counts as *realised* only once it has actually been used; an investment that is never used may be over-engineering.

The tool automates a four-phase method first run by hand on `ultralytics/yolov5`.

## What's new in v2.1

v2.1 is the version to freeze for the reliability study. It keeps everything in v2 below and adds:

- **Prompts (`prompts/v2.1/`, `prompts/v2.1-reworded/`):** version labels, an explicit rule that a missing all-history count is filled from the window count, the frequency floor of 1 for realised and partial items as well as potential and anticipated, and a reworded system prompt that no longer tells Claude it is the "reworded variant".
- **Rubric 1.1 (`score.py`):** missing all-history counts fall back to the window count (listed as `all_history_filled_from_window`), and realised and partial items get the frequency floor. Every script rescores with the current rubric, so old `05-rubric.json` files are never shown stale.
- **Validation:** evidence must be objects naming a file or a commit; free-text evidence triggers the usual repair. Scripts still read older runs with text evidence (paths are pulled out of the text for matching).
- **Logging:** coverage matches files by the session's working directory (fixes "files read 0" with symbolic-link paths); every run records the prompt version and rubric version.
- **Matching:** borderline band widened to 0.15–0.40 for human labelling.
- **Health check:** `inspect_run.py` counts not-yet-assessable nulls separately from missing counts and reports filled all-history counts.

The six `v2-single` runs (prompt v2.0) are pilot data: they can be rescored and compared, but not mixed with v2.1 runs. See `PROMPT_LOG.md` and `CHANGES.md`.

## What's new in v2

v2 is the version for the reliability study. It changes the prompts, the runner, the measurement script and the outputs, and adds tools for repeated runs:

| Change | Where |
|---|---|
| Shared rules moved into a system prompt, appended with `--append-system-prompt-file` | `prompts/v2.1/system.md` |
| Model pinned to `claude-opus-5-5`; the model actually used is recorded per phase | `run_claude.py` |
| Every tool call logged (`stream-json`): files read, commands run, blocked commands | `raw/<phase>.stream.jsonl`, `run_log.json` |
| More read-only tools allowed (`sort`, `uniq`, `head`, `tail`, `cut`, `paste`, `tr`, `comm`, `bc`, `grep`), and explicit working-directory rules, to stop blocked commands | prompts, `run_claude.py` |
| Typed frequencies: raw matches vs classified interest or cash-in commits, bot commits excluded, commit hashes listed | item schema |
| Status thresholds checked against listed commits: realised debt needs 2 interest commits, realised credit needs 3 cash-ins | `MIN_INTEREST`, `MIN_CASHIN` in `run_claude.py` |
| Credit statuses aligned with the TC-ADR Manager: realised, partial, anticipated, not_yet_assessable, failed; plus a `tc_adr_category` per item | prompts, validation |
| Credit test accepts balanced trade-offs (refined definition, ICSE 2026 SEIP) | prompts |
| One role per commit; `pays_down` links from credit to debt; shared decision IDs | prompts, validation warnings |
| Missing counts rejected unless a reason is given | validation |
| Fixed rubric verdict computed in Python from the items, saved next to Claude's verdict (rubric 1.1: see PROMPT_LOG.md) | `score.py`, `05-rubric.json` |
| Phase 1: bot commit counts, churn baseline (median commits per file), CI workflows classified by what they run (following local composite actions), Maven properties, Gradle version catalogs, `setup.py` and `setup.cfg` dependencies, fewer debt-keyword false positives | `metrics.py` |
| Repeated runs in parallel, matching items across runs, reliability statistics | `reliability.py`, `match_runs.py` |
| A reworded prompt with the same schema, for the prompt-sensitivity test | `prompts/v2.1-reworded/` |
| A quick health check for a run | `inspect_run.py` |

v1 and v2.0 prompts are kept in `prompts/v1/` and `prompts/v2/` for reference (`--prompts prompts/v1` does not work with the v2 validator; use the v1 release to rerun v1).

### Settings that need sign-off before freezing

These are research choices, not bugs. Changing any of them after the reliability runs start invalidates comparisons, so confirm them first and record them in `PROMPT_LOG.md`:

- `MIN_INTEREST = 2` and `MIN_CASHIN = 3` in `run_claude.py`.
- The rubric weights and thresholds in `score.py` (`RUBRIC`).
- The 24-month window (`WINDOW_MONTHS` in `metrics.py`).
- The pinned model (`DEFAULT_MODEL` in `run_claude.py`).

## Reliability study workflow

These are the commands that produced the v2.1 data (done Dec 13, 2026). In v3J the defaults of `reliability.py` and `run_claude.py` are the v3J prompts and all six phases, so to repeat any v2.1 run, add `--prompts prompts/v2.1` (or `prompts/v2.1-reworded`) to `reliability.py`, or `--prompts prompts/v2.1 --phases debt,credit,verdict` to `run_claude.py`.

1. **Smoke test** on one repository, then check it:

       python3 reliability.py repos-reliability.txt --only resilience4j --runs 1 --tag v2.1-smoke
       python3 inspect_run.py runs/resilience4j/v2.1-smoke/run-1

   The checklist at the end should show few blocked commands, no missing counts, and a credit "realised" share well below the v1 level.

2. **Freeze v2.1**: record the settings above and the date in `PROMPT_LOG.md`, and don't change prompts, thresholds or the model during the runs.

3. **Reliability runs**: six repositories, three runs each, at the v1 commits listed in `repos-reliability.txt`. All three runs use prompt v2.1 (the earlier `v2-single` runs are pilot data and are not reused). Finished phases are skipped, so an interrupted batch can be restarted with the same command.

       python3 reliability.py repos-reliability.txt --runs 3 --jobs 6 --tag v2.1

   Use one Claude Code version for every run (check with `claude --version`); every run records its version.

4. **Prompt-sensitivity run** with the reworded prompt:

       python3 reliability.py repos-reliability.txt --runs 1 --jobs 6 --tag v2.1-reworded --prompts prompts/v2.1-reworded

5. **Compare**:

       python3 match_runs.py runs --tag v2.1 --compare reworded=runs/{repo}/v2.1-reworded

   Add `--compare v1=PATH/{repo}` or `--compare pilot=runs/{repo}/v2-single` to compare with the v1 or pilot run of each repository.

6. **Shared labelling** (read by `labels.py`; nothing else reads the labels):
   - Each repository's `comparison/borderline.csv` lists item pairs whose match is uncertain: type `yes` or `no` in `human_label_same_item`. `clusters.csv` lists the matcher's groups: type `no` in `human_check_same_item` next to an item that does not belong in its group.
   - Rules: same part of the code and the same issue or benefit = yes; one item is part of the other = yes; debt in one run and credit in the other = no. If you mark a pair `no` that the matcher had put together (`matched_by_tool` TRUE), also mark the item that does not belong `no` in `clusters.csv`.
   - Both labellers label the shared repositories without comparing, then:

         python3 labels.py agree --a 'labels/{repo}/borderline-jayraj.csv' --b 'labels/{repo}/borderline-aditya.csv' --repos debezium dubbo
         python3 labels.py agree --a 'labels/{repo}/clusters-jayraj.csv' --b 'labels/{repo}/clusters-aditya.csv' --repos debezium dubbo

     This gives Cohen's kappa and `labels/agreement/disagreements-*.csv` to settle together.
   - Save the agreed labels as `labels/<repo>/borderline-final.csv` and `clusters-final.csv`, then build the labelled groups (blank labels keep the matcher's decision; contradictory labels stop the script and are listed):

         python3 labels.py apply --clusters 'labels/{repo}/clusters-final.csv' --borderline 'labels/{repo}/borderline-final.csv' --out 'labels/{repo}/labelled-clusters.csv' --repos debezium dubbo resilience4j zookeeper scikit-learn transformers

   - Recompute the statistics with the labels (written next to the matcher-only results, which are kept):

         python3 match_runs.py runs --tag v2.1 --clusters 'labels/{repo}/labelled-clusters.csv'   # after labelling
         python3 match_v3.py runs --tag v3J --clusters 'labels/{repo}/labelled-clusters.csv'     # v3J, after labelling

     The v3J runs are copies of the v2.1 runs with the same item IDs, so the same labelled groups serve both.

### What match_runs.py measures

Items are matched across runs by evidence-file overlap, directory overlap, text similarity of title and description, and category; debt never matches credit, and a cluster never holds two items from the same run. For each repository it reports: how many item clusters appear in every run (separately for debt and credit), the share of items found in two or more runs, mean pairwise F1 between runs, status agreement and Fleiss' kappa on clusters found in every run, category agreement, the variation of window counts, verdict agreement (exact and in steps) for Claude's verdict and for the rubric verdict, overlap of the items that drove the verdict, and cost. Variants (`--compare`) report how many of their items also appear in the base runs.

---

## Contents

1. [How it works](#how-it-works)
2. [Prerequisites](#prerequisites)
3. [Installation](#installation)
4. [Running an analysis](#running-an-analysis)
5. [What a run produces](#what-a-run-produces)
6. [Useful options](#useful-options)
7. [Troubleshooting](#troubleshooting)
8. [Time and cost](#time-and-cost)
9. [Design choices](#design-choices)
10. [Project structure](#project-structure)
11. [Customising the analysis](#customising-the-analysis)
12. [Results so far](#results-so-far)
13. [Known limitations](#known-limitations)
14. [Sharing the PoC](#sharing-the-poc)

---

## How it works

```
GitHub URL or local clone
        │
        ▼
  metrics.py ─────────────►  inventory.json      Phase 1: measured facts, no AI
        │
        ▼
  run_claude.py
    ├─ debt phase    ─────►  02-debt.json        Phase 2
    ├─ credit phase  ─────►  03-credit.json      Phase 3 (reads Phase 2)
    └─ verdict phase ─────►  04-verdict.json     Phase 4 (reads Phases 2 and 3)
        │
        ▼
  report.py ──────────────►  report.html         charts, tables and run statistics
```

`analyse.py` runs all three steps in order. Each step reads only the files the earlier steps wrote, so you can stop after any step, inspect its output, and resume.

**Phase 1, measurement (`metrics.py`).** Clones the repository with its full history and measures it with git and file parsing: commits, size, the largest and most-changed files, debt-marker comments (TODO, FIXME and similar), tests, CI workflows, dependency pinning, and documentation. It detects whether the repository is mainly Python or Java and uses matching checks. No AI is involved, so the same commit always gives the same numbers.

**Phases 2 to 4, interpretation (`run_claude.py`).** Runs Claude Code in headless mode (`claude -p`), once per phase:

- **Debt:** the most significant debt, with evidence, how often its interest is paid, and how much of the codebase it affects.
- **Credit:** the most significant credit, an explicit credit test, measured cash-in, and credit-debt pairs.
- **Verdict:** two verdicts on a five-point scale (one for the last 24 months, one for all history), a self-assessment, and suggestions for improving the method.

Each phase is a separate Claude Code process with read-only tools. Its answer must follow a fixed JSON shape, which the script checks before saving.

**Report (`report.py`).** Turns the saved files into one HTML file with the verdict, a ledger of all findings, expandable tables with evidence, credit-debt pairs, charts, the self-assessment, and run statistics. It needs no internet connection.

---

## Prerequisites

| Requirement | Check with | Notes |
|---|---|---|
| macOS, Linux, or Windows with WSL | | |
| Python 3.9 or newer | `python3 --version` | Python 3.11+ also reads dependencies from `pyproject.toml` |
| Git | `git --version` | needed to clone and read history |
| Claude Code | `claude --version` | install guide: https://code.claude.com/docs/en/setup |
| A Claude plan that includes Claude Code | `claude`, then `/login` | Pro, Max, Team or Enterprise |

No extra Python packages are needed. Analysing Java repositories does not require Java, because the tool only reads the code.

### Installing Claude Code (macOS, Linux, WSL)

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

If the installer says `~/.local/bin` is not in your PATH, run the command it prints, for example:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

Then log in once:

```bash
claude        # opens Claude Code; type /login, approve in the browser, then /exit
```

---

## Installation

```bash
mkdir -p ~/ra-tech-credit
cd ~/ra-tech-credit
unzip ~/Downloads/tc-analyser.zip
cd tc-analyser
ls
```

You should see `analyse.py`, `metrics.py`, `run_claude.py`, `report.py`, `prompts/` and this `README.md`.

**Updating to a new version:** delete the old zip in Downloads first, so the browser doesn't save the new one as `tc-analyser (1).zip`, then unzip with `-o` to overwrite. Your `runs/` folder is never included in the zip, so existing results are kept.

```bash
cd ~/ra-tech-credit
unzip -o ~/Downloads/tc-analyser.zip
```

---

## Running an analysis

### 1. Check that Claude Code is logged in

```bash
claude -p --output-format json "Reply with the word ok"
```

If the output contains `"is_error":false`, you are ready. If it says the OAuth session expired, run `claude`, type `/login`, approve in the browser, then `/exit`.

### 2. Run the analysis

```bash
cd ~/ra-tech-credit/tc-analyser
python3 analyse.py https://github.com/OWNER/REPO --open
```

What you will see:

1. **Phase 1** (under a minute): the clone, then `Wrote runs/REPO/inventory.json`.
2. **Phases 2 to 4** (about 15 to 20 minutes): `[debt] running claude ...`, then the same for credit and verdict. The terminal stays quiet while each phase works; this is normal.
3. **Report** (about a second): `Wrote runs/REPO/report.html`, and the report opens in your browser.

Keep the terminal open and don't let the computer sleep during the run.

### 3. Open the report later

```bash
open runs/REPO/report.html          # macOS
xdg-open runs/REPO/report.html      # Linux
```

---

## What a run produces

Everything is saved in `runs/REPO/`:

| File | Contents |
|---|---|
| `report.html` | the report; open it in any browser |
| `inventory.json`, `inventory.md` | Phase 1 measured facts, each with the method used |
| `02-debt.json` | debt findings |
| `03-credit.json` | credit findings and credit-debt pairs |
| `04-verdict.json` | verdicts, self-assessment and method feedback |
| `run_log.json` | prompt version, Claude Code version, model requested and models used, allowed tools, thresholds, commit, time, turns, cost estimate, blocked commands, coverage (repository files read, commands run), validation problems and warnings, and whether the repository stayed unchanged |
| `05-rubric.json` | the fixed rubric verdict computed from the items, Claude's own rubric totals and verdict, and any reason Claude gave for differing |
| `raw/<phase>.stream.jsonl` | every message and tool call of the phase |
| `raw/<phase>.files_read.txt` | the repository files Claude opened in the phase |
| `raw/system.prompt.md` | the exact system prompt appended for this run |
| `raw/<phase>.prompt.md` | the exact prompt sent to Claude |
| `raw/<phase>.response.json` | Claude's full answer, with token usage and session ID |
| `raw/last_error.txt` | only if a phase failed: Claude Code's full error output |
| `repo/` | the cloned repository (URL mode only) |

### What each finding contains

Every debt and credit item follows the same shape:

- `id`, `kind`, `category`, `title`, `description`
- `decision_id`: the design decision it comes from. Debt and credit with the same decision form a pair.
- `evidence`: files, line ranges and commits
- `basis`: `observed` (seen directly) or `inferred` (Claude's interpretation)
- `confidence_exists` and `confidence_impact`: low, medium or high
- `status`: for debt `realised` or `potential`; for credit `realised`, `potential` or `over_engineering`
- `frequency`: commit counts for all history and for the window, with the command used
- `footprint`: small, medium or large
- `impact`: the interest (debt) or measured cash-in (credit)
- `credit_test` (credit only): extra cost up front, whether it makes change cheaper, and any before-and-after comparison

---

## Useful options

| Goal | Command |
|---|---|
| Resume an interrupted run | `python3 analyse.py <url> --skip-existing` |
| Analyse a repository you already cloned | `python3 analyse.py ~/path/to/repo --name REPO` |
| Run one Claude phase | `python3 run_claude.py runs/REPO --phases debt` |
| Run several phases | `python3 run_claude.py runs/REPO --phases credit,verdict` |
| Use a specific model | add `--model <name>` |
| Only measure (no AI) | `python3 metrics.py <url-or-path> --out runs/REPO` |
| Rebuild only the report | `python3 report.py runs/REPO --open` |

Phases must run in order: credit needs `02-debt.json`, and the verdict needs `03-credit.json`.

### Starting a run from scratch

To rerun a repository completely, for example for a demo, rename its run folder rather than deleting it, so you keep the old results as a backup:

```bash
mv runs/REPO runs/REPO-backup
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Failed to authenticate: OAuth session expired` | run `claude`, type `/login`, then `/exit` |
| `claude: command not found` | add `~/.local/bin` to your PATH (see Prerequisites), then open a new terminal |
| `No such file or directory` for a `.py` file | you are in the wrong folder, or unzipped an old version; check with `ls` |
| A phase fails with `claude exited with code 1` | read `runs/REPO/raw/last_error.txt`, fix the cause, rerun with `--skip-existing` |
| `validation_problems` listed in `run_log.json` | Claude's answer didn't fully match the JSON shape even after one repair attempt; the file is still saved, but check the listed fields |
| `repo_unchanged: false` in `run_log.json` | the repository has uncommitted changes after a phase; inspect with `git status` in `runs/REPO/repo` |
| A phase runs for more than 75 minutes | the script stops it automatically; check `raw/last_error.txt` and rerun |
| Many blocked commands in `run_log.json` | check which ones in `raw/<phase>.response.json` (`permission_denials`); either tighten the environment rules in `prompts/v2.1/system.md` or, if the command is read-only, add it to `TEXT_TOOLS` in `run_claude.py` |
| `The clone is at X but the inventory was measured at Y` | the clone moved to another commit; check out the inventory commit or rerun `metrics.py` |

---

## Time and cost

Measured on `ultralytics/yolov5` (3,044 commits, 52 Python files):

| Phase | Time | Turns | Claude Code cost estimate |
|---|---|---|---|
| Phase 1 (script) | under 1 min | | none |
| Debt | 8.6 min | 80 | $2.27 |
| Credit | 8.5 min | 86 | $2.84 |
| Verdict | 1.9 min | 10 | $0.78 |
| **Total** | **about 19 min** | **176** | **about $5.89** |

Cost figures are Claude Code's own estimates and may differ from actual billing on a subscription or organisation plan. Smaller repositories are usually faster. The verdict phase is cheap because it mostly reads the saved phase files.

---

## Design choices

| Choice | Problem it solves |
|---|---|
| Phase 1 as a plain script | Measurement needs no judgment; a script gives identical results on every run, at no cost |
| One Claude process per phase | Each phase starts in a fresh session and only sees the saved files |
| Read-only tools | Claude can use Read, Grep, Glob, `wc`, `ls` and read-only git subcommands (`log`, `show`, `grep`, `ls-files`, `rev-list`, `rev-parse`, `blame`, `diff`, `shortlog`, `cat-file`). It has no write tools, and commands such as `git checkout` are not allowed. `git status` is checked after every phase |
| Two fixed time windows | All history, and the 24 months before the HEAD commit date. Counting back from the commit rather than from today makes reruns identical. The verdict depends strongly on the window, so it is fixed in advance |
| Decision IDs | Debt and credit from the same decision share an ID, so pairs are found automatically and no decision is counted twice |
| Split confidence | Separate confidence for whether an item exists and for how much it matters |
| Explicit credit test | Extra cost up front, makes change cheaper (not just a user feature), and a before-and-after comparison |
| Self-check | Each phase re-derives every number it quotes and backs every "none" or "all" claim with a command |
| Fixed JSON shape with validation | Results are comparable across repositories and can be charted; one automatic repair attempt, remaining problems logged |
| Everything recorded | Prompts, responses, versions, timings and costs are saved, so every result can be audited and reproduced |

---

## Project structure

```
tc-analyser/
  analyse.py            one command for the whole pipeline
  metrics.py            Phase 1: measurement, no AI
  archmetrics.py        Phase 1b (v3J): units, imports, declared dependencies, externals, change coupling, no AI
  run_claude.py         Phases 2-6: runs Claude Code headless, validates the answers, runs the program steps
  score.py              fixed rubric 1.1 and helpers shared by the scripts (unchanged in v3J)
  arch.py               after Phase 5 (v3J): component graph and item-to-component map
  quality.py            after Phase 6 (v3J): trade-off points and types, quality profile, hotspots
  report.py, report_v3.py   build runs/<repo>/report.html (report_v3.py: the architecture and trade-off sections)
  reliability.py        repeated runs in parallel at pinned commits; --from-tag reuses finished runs
  match_runs.py         matches items across runs and computes reliability statistics
  match_v3.py           reliability of the architecture and trade-off phases (v3J)
  pin_repos.py          pins each repository of a study list to its current commit
  labels.py             reads the human labels: labeller agreement, and labelled groups for the statistics
  inspect_run.py        quick health check of one run
  repos-reliability.txt the six repositories and commits for the reliability study
  V3J-DESIGN.md         what v3J adds and why
  PROMPT_LOG.md         prompt versions, settings and results
  CHANGES.md            what changed in each version and why
  docs/                 the professor's v3 design draft
  tests/                offline tests and a stand-in for the claude command (mock_claude.py)
  prompts/
    v3.1/               current: as v3J, with the counter-effect, quoted intent and optional sensitivity points
    v3J/                v2.1 phases 2-4 (label only changed) plus 05-architecture, 06a-effects, 06b-tradeoffs
    v3-prof-draft1/     the professor's v3 draft prompts, kept for reference (not runnable with this code)
    v2.1/               the prompts of the v2.1 reliability study
    v2.1-reworded/      same schema and rules, different wording and order
    v2/, v2-reworded/   prompt v2.0, used for the v2-single pilot runs
    v1/                 the original prompts, kept for reference
  runs/                 one folder per analysed repository (created on first run)
  README.md
```

---

## Customising the analysis

### Changing the prompts

Edit the files in `prompts/`. `common.md` holds the definitions and rules shared by every phase; each phase file holds its task and required JSON shape. Placeholders such as `{head_short}`, `{window_since}` and `{inventory_path}` are filled in automatically.

If you change the JSON shape, update the matching checks in `validate()` in `run_claude.py`.

Keep a record of each prompt version and its results (a prompt engineering log). Run a new version into a separate folder, for example `--name yolov5-v2`, so you can compare versions.

### Python and Java categories

The language detected in Phase 1 decides which domain categories are added to the prompts:

- **Python:** machine-learning debt (glue code, pipeline jungles, dead experimental paths, configuration debt, hidden data dependencies; Sculley et al., 2015) and machine-learning credit (reproducibility, experiment tracking, cheap experiment configuration, tools such as automatic batch sizing or hyperparameter search).
- **Java:** distributed-systems debt (error-handling shortcuts, concurrency workarounds, hardcoded configuration, missing retries or timeouts) and distributed-systems credit (resilience patterns, observability, versioned APIs, externalised configuration).

These live in the `DOMAIN` dictionary in `run_claude.py`.

### Changing the time window

Set `WINDOW_MONTHS` in `metrics.py` (default 24). Rerun Phase 1 and all later phases afterwards, since the prompts use the window from the inventory.

---

## Results so far

**YOLOv5, commit `794e40d9` (20 Oct 2026):**

- **Phase 1 validated.** The script reproduced the manual Phase 1 inventory exactly for commits, files, lines, largest and most-changed files, tests, dependencies, CI and docstrings. Two small differences (debt-marker comments 6 vs 7, authors on `train.py` 67 vs 64) come from documented method differences.
- **Verdicts.** Last 24 months: *leaning debt*, the same as the manual analysis. All history: *balanced*, one step from the manual *leaning credit*.
- **Findings.** 14 debt items and 13 credit items, with 5 credit-debt pairs. The central findings match the manual run: copied detect/segment/classify scripts as the main debt, the shared inference layer (`DetectMultiBackend`) as the strongest credit.
- **Time-window effect.** Most architectural credit shows no cash-in in the last 24 months (it paid off earlier), while nearly every debt item charges interest in that window.

---

## Known limitations

- **"Realised" debt is too generous in prompt v1.** All 14 YOLOv5 debt items were marked realised. Claude tends to count any commit touching the affected files as interest paid.
- **Bot commits may inflate credit.** Auto-formatting and Dependabot commits were counted as cash-in.
- **Over-engineering is under-reported.** The automated run found none; the manual run found five candidates.
- **Claude doesn't run the code.** Bugs are found by reading, so some suspicions can't be settled.
- **Run-to-run consistency is not yet measured.** Each repository should be analysed at least twice.
- **Weighing is still judgment.** The verdict weighs items by status, frequency, footprint and confidence, but not yet with a fixed numeric formula.
- **Authentication.** Headless runs need a valid Claude Code login; a long unattended batch would need a stable setup such as an API key.

### Addressed in prompt v2

These came from Claude's own method feedback in the verdict phase:

1. Split every frequency into raw matches and commits actually classified as interest or cash-in, listing excluded commits.
2. Give each commit exactly one role, with a commit-to-decision map.
3. Use a fixed numeric weighting formula for the verdict.
4. Stop using raw file churn as interest, and compare hotspots with a per-repository baseline.
5. In Phase 1, classify CI workflows by what they run and count bot commits.

---

## Sharing the PoC

### Package the tool with results

From the folder above `tc-analyser`, package the tool and finished runs, leaving out cloned repositories (large, and easy to re-download):

```bash
cd ~/ra-tech-credit
zip -r tc-analyser-share.zip tc-analyser -x "*/repo/*" "*/__pycache__/*" "*/.DS_Store"
ls -lh tc-analyser-share.zip
```

Remove any backup run folders first if you don't want them included.

### Share in Microsoft Teams

1. Open the chat, click the **paperclip** (Attach) below the message box, choose **Upload from this device**, and select the zip.
2. Recipients download it, unzip it, and open `runs/<repo>/report.html` in a browser. HTML reports may not preview inside Teams.
3. Share large files such as a demo video through OneDrive or a video platform link instead of attaching them.

### Longer term: a Git repository

A private Git repository gives version history and makes prompt versions easy to track. Add a `.gitignore` so cloned repositories are not committed:

```
runs/*/repo/
__pycache__/
.DS_Store
```
