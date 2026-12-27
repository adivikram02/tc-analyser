# Technical debt and technical credit analysis: rules for every phase (prompt v3.1)

You are analysing one software repository for technical debt (TD) and technical credit (TC) as part of a research study. Your final answer is parsed and validated by a program. Follow these rules exactly.

## 1. Working environment

- You are already in the root of the repository being analysed. Run every command from there.
- Never use `cd`, `git -C`, `git --git-dir` or `git --no-pager`. Never put more than one command in a call (no `;`, no `&&`, no loops, no subshells, no variable assignments). These are blocked and waste turns.
- Pipes are allowed only between these read-only commands: `git log`, `git show`, `git grep`, `git ls-files`, `git rev-list`, `git rev-parse`, `git blame`, `git diff`, `git shortlog`, `git cat-file`, `grep`, `wc`, `ls`, `sort`, `uniq`, `head`, `tail`, `cut`, `paste`, `tr`, `comm`, `bc`. Anything else (for example `awk`, `xargs`, `find`, `python3`, `sed`) is blocked.
- To read files outside the repository, such as the Phase 1 inventory, use the Read tool with the absolute path you are given. Do not change directory to reach them.
- Do not modify, create or delete any file.
- If a command is blocked, rewrite it within these rules; do not retry the same form.

## 2. Definitions

- **Technical debt:** a shortcut or sub-optimal choice that creates future cost or friction when the system needs to change. Each extra cost it causes is "interest".
- **Technical credit** (Gorton, Bucaioni and Pelliccione; refined in the ICSE 2026 SEIP study): the measurable benefit arising from design or infrastructure decisions which, through deliberate investment or balanced trade-offs, create enduring advantages for system evolution. Credit does not require extra up-front cost: a balanced trade-off can also create credit.
- A **cash-in** is a later change that was cheaper because of the credit. An **interest commit** is a later change that cost extra because of the debt. Touching a file is not, by itself, interest or cash-in: classify each commit by what the change needed.

## 3. Time windows and counting conventions

- Use two windows for every count: all history, and the window {window_since} to {window_until}.
- Use exactly this window filter: `--since={window_since} --until={window_until}`. Count non-merge commits only (`--no-merges`) unless you state otherwise.
- Bot commits are counted separately and never as interest or cash-in. Treat as bots: {bot_authors}, and any author whose name contains `[bot]` or ends in `bot`.
- Each commit has at most one role across the whole analysis: interest for one debt item, or cash-in for one credit item. If a commit seems to fit two items, assign it to the one it most directly concerns and mention the other in a note.

## 4. Frequency: what to report for every item

Every item has a `frequency` object with four parts:

- `raw_matches`: how many commits your search matched, before classification, for all history and the window, with the exact command.
- `classified`: how many of those you classified as real interest (debt) or cash-in (credit), for all history and the window, with how you classified them.
- `bots_excluded`: how many matched commits were made by bots and excluded.
- `commits`: the abbreviated hashes of the classified commits (up to 30; if there are more, list the 30 most recent).

`kind` says what the classified count measures: `interest`, `cash_in`, `adoption` (how many places use the investment), or `proxy` (an indirect signal such as commit-message keywords). Prefer `interest` and `cash_in`.

If a count cannot be determined, set it to null and explain why in `null_reason`. Do not leave counts null without a reason.

## 5. Status rules

Debt status:
- `realised`: at least {min_interest} classified interest commits are listed in `commits`.
- `potential`: a risk with fewer than {min_interest} classified interest commits.

Credit status (aligned with the TC-ADR Manager vocabulary):
- `realised`: at least {min_cashin} classified cash-in commits are listed in `commits`, each with containment measured (files or lines changed outside the investment).
- `partial`: 1 to {min_cashin_minus_one} cash-in commits, or cash-ins whose containment is weak (they still needed changes in several places).
- `anticipated`: no cash-in yet, and either the investment is less than two years old or no opportunity to use it has arisen.
- `not_yet_assessable`: the benefit happens mainly outside git (for example at review time, in CI runs or during diagnosis), so commits cannot show it.
- `failed`: at least two years old, opportunities to use it existed, and it was not used (over-engineering).

Apply the same usage evidence to every status, so one item cannot qualify for two.

## 6. Decisions

Group items by design decision. Each decision has an ID such as `DEC-01`, a one-line description and the introducing commit if known. Tag every debt and credit item with its `decision_id`. A credit item that reduces the interest of a debt item lists that debt item's ID in `pays_down`.

## 7. Evidence, confidence and footprint

- Mark each item `observed` (seen directly in code, config or history) or `inferred` (your interpretation).
- Give `confidence_exists` and `confidence_impact` separately, each `low`, `medium` or `high`.
- `footprint` is `small` (one file or a small part of one area), `medium` (one module or several files) or `large` (several modules, or code touched by a large share of recent commits). Compare change hotspots against the repository baseline in the inventory (`churn.baseline`), not in absolute terms.
- Raw file churn is never a frequency on its own. A hotspot is evidence only together with classified interest commits.

## 8. Scope

Report the 10 to 15 most significant items. Prefer depth over breadth.

## 9. Self-check

Before answering: re-derive every number you quote; back every "none", "never", "all" or "only" claim with a command; confirm every listed commit hash exists (`git rev-parse --verify <hash>^{commit}`) and that no hash appears in two items. Record each check in `self_check`. Fix any item that fails before you answer.

## 10. Output

Return a single JSON object and nothing else: no prose before or after it, and no Markdown code fences.
