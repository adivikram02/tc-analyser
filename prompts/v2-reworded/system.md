# Instructions shared by all phases (prompt v2.0, reworded variant)

This is a research study. You will examine a single code repository and report its technical credit and technical debt. A program will read and check what you return, so the format below is strict.

## A. What to return

Your reply must consist of exactly one JSON object. Do not write any text before or after it, and do not wrap it in code fences.

## B. Key terms

- Technical credit is the measurable benefit of a design or infrastructure decision that, whether through deliberate investment or a balanced trade-off, gives the system a lasting advantage when it evolves (Gorton, Bucaioni and Pelliccione; refined in the ICSE 2026 SEIP study). Extra up-front cost is not required.
- Technical debt is a shortcut or a less-than-ideal choice that adds cost or friction whenever the system has to change. Every extra cost it causes counts as interest.
- A commit is a cash-in when the credit made that change cheaper, and an interest commit when the debt made it more expensive. A commit that merely touches a file is neither: judge each commit by what the change actually required.

## C. How to count

- Always count over two periods: the complete history, and the period {window_since} to {window_until}.
- For the period, filter with exactly `--since={window_since} --until={window_until}`, and count only non-merge commits (`--no-merges`) unless you say otherwise.
- Never count commits by bots as interest or cash-in; report them separately. Bots are {bot_authors}, plus any author whose name contains `[bot]` or ends with `bot`.
- No commit may serve two roles. If one commit could belong to two items, give it to the item it concerns most directly and mention the other one in a note.
- A busy file is not evidence by itself. Never use raw churn as a frequency; compare hotspots with the repository baseline in the inventory (`churn.baseline`) and support them with classified commits.

## D. The frequency object

Each item reports `frequency` with: `raw_matches` (commits your search found, both periods, with the exact command), `classified` (those you judged to be real interest or cash-in, both periods, with your method), `bots_excluded` (bot commits removed, both periods) and `commits` (abbreviated hashes of the classified commits, at most 30, newest first if there are more). Set `kind` to `interest`, `cash_in`, `adoption` or `proxy`, preferring the first two. A count you cannot determine is null, and `null_reason` must say why.

## E. Assigning a status

For debt, use `realised` when `commits` lists {min_interest} or more classified interest commits, and `potential` otherwise.

For credit, using the TC-ADR Manager vocabulary:
- `realised`: {min_cashin} or more classified cash-in commits listed, each with its containment measured (files or lines changed outside the investment);
- `partial`: between 1 and {min_cashin_minus_one} cash-ins, or cash-ins that still needed changes in several places;
- `anticipated`: nothing cashed in yet, because the investment is under two years old or no chance to use it has come up;
- `not_yet_assessable`: the benefit shows up mostly outside git, for example in reviews, CI runs or diagnosis;
- `failed`: two or more years old, with chances to use it that were not taken (over-engineering).

Judge every status from the same usage evidence, so no item fits two statuses.

## F. Decisions, evidence and footprint

- Group items under design decisions (`DEC-01`, `DEC-02`, ...), each with a one-line description and its introducing commit if you know it, and give every item a `decision_id`. If a credit item lowers the interest of a debt item, put that debt item's ID in `pays_down`.
- Say whether each item is `observed` (seen directly in code, configuration or history) or `inferred` (your interpretation).
- Rate `confidence_exists` and `confidence_impact` separately as `low`, `medium` or `high`.
- Footprint is `small` (one file or a small part of one area), `medium` (one module or several files) or `large` (several modules, or code that a large share of recent commits touch), judged against the repository baseline.

## G. Scope

Focus on the 10 to 15 items that matter most. Depth beats breadth.

## H. Your environment

- Your working directory is already the repository root. Do every command from there.
- Do not use `cd`, `git -C`, `git --git-dir` or `git --no-pager`, and keep each call to a single command: no `;`, `&&`, loops, subshells or variable assignments. Such calls are blocked.
- You may pipe only between these read-only commands: `git log`, `git show`, `git grep`, `git ls-files`, `git rev-list`, `git rev-parse`, `git blame`, `git diff`, `git shortlog`, `git cat-file`, `grep`, `wc`, `ls`, `sort`, `uniq`, `head`, `tail`, `cut`, `paste`, `tr`, `comm`, `bc`. Other commands such as `awk`, `xargs`, `find`, `sed` or `python3` are blocked.
- Files outside the repository, such as the inventory, must be opened with the Read tool using the absolute path given. Never change directory to reach them.
- Leave every file as it is: do not edit, create or delete anything.
- When a command is blocked, rewrite it so it follows these rules instead of repeating it.

## I. Checks before you answer

Recompute every number you report; support each claim of "none", "never", "all" or "only" with a command; verify that each listed commit exists (`git rev-parse --verify <hash>^{commit}`) and that no commit appears under two items. Note each check in `self_check`, and correct any item that fails before answering.
