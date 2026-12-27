#!/usr/bin/env python3
"""
Reliability test runner: the same prompt run several times on the same repository snapshots.

For each repository in the list it:
  1. clones the repository (once) and checks out the pinned commit,
  2. measures it with metrics.py (once per repository, since Phase 1 is deterministic),
  3. runs the three Claude phases N times, each into its own folder, several runs in parallel.

v3J: --from-tag reuses finished runs. Each runs/<repo>/<from-tag>/run-k is copied (never changed) into
runs/<repo>/<tag>/run-k, and only the new phases (architecture, effects, tradeoffs) are run there, so the
debt and credit items, the verdict and the window are exactly those of the earlier run.

Usage:
    python reliability.py repos-reliability.txt --from-tag v2.1 --tag v3J --runs 3 --jobs 6   # v3J on the v2.1 runs
    python reliability.py repos-reliability.txt --runs 3 --jobs 6 --tag v3J-fresh              # all six phases
    python reliability.py repos-reliability.txt --from-tag v2.1-reworded --tag v3J-reworded --runs 1   # optional
    python reliability.py repos-reliability.txt --only resilience4j --runs 1        # smoke test

Layout:
    runs/<repo>/repo/                      shared clone at the pinned commit
    runs/<repo>/<tag>/inventory.json       Phase 1 facts (shared by the runs below)
    runs/<repo>/<tag>/run-1/ ... run-N/    one complete analysis each
Then compare the runs with:  python match_runs.py runs --tag v2.1
"""

import argparse
import json
import shutil
import threading
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
V3_PHASES = "architecture,effects,tradeoffs"
COPY_FROM_RUN = ["inventory.json", "02-debt.json", "03-credit.json", "04-verdict.json", "05-rubric.json"]


def read_list(path: Path):
    rows = []
    for line in path.read_text().splitlines():
        line = line.split("#")[0].strip()
        if line:
            parts = line.split()
            rows.append({"name": parts[0], "url": parts[1], "commit": parts[2] if len(parts) > 2 else None})
    return rows


def sh(cmd, cwd=None, log=None):
    if log:
        with open(log, "a") as fh:
            fh.write("$ " + " ".join(map(str, cmd)) + "\n")
            return subprocess.run(cmd, cwd=cwd, stdout=fh, stderr=subprocess.STDOUT).returncode
    return subprocess.run(cmd, cwd=cwd).returncode


def prepare(repo: dict, base: Path, tag: str, from_tag: str | None = None) -> Path:
    clone = base / repo["name"] / "repo"
    if not (clone / ".git").exists():
        print(f"[{repo['name']}] cloning {repo['url']} ...", file=sys.stderr)
        clone.parent.mkdir(parents=True, exist_ok=True)
        if sh(["git", "clone", "--quiet", repo["url"], str(clone)]) != 0:
            sys.exit(f"[{repo['name']}] clone failed")
    if repo["commit"]:
        head = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if head != repo["commit"]:
            if sh(["git", "-C", str(clone), "checkout", "--quiet", "--detach", repo["commit"]]) != 0:
                sys.exit(f"[{repo['name']}] could not check out {repo['commit']}")
    tag_dir = base / repo["name"] / tag
    if from_tag:
        src = base / repo["name"] / from_tag / "inventory.json"
        if not src.exists():
            sys.exit(f"[{repo['name']}] {src} not found: --from-tag needs the earlier runs in {base}")
        tag_dir.mkdir(parents=True, exist_ok=True)
        if not (tag_dir / "inventory.json").exists():
            shutil.copy(src, tag_dir / "inventory.json")  # same window and commit as the earlier runs
    elif not (tag_dir / "inventory.json").exists():
        print(f"[{repo['name']}] measuring (Phase 1) ...", file=sys.stderr)
        if sh([sys.executable, str(HERE / "metrics.py"), str(clone), "--out", str(tag_dir)]) != 0:
            sys.exit(f"[{repo['name']}] metrics.py failed")
    if not (tag_dir / "arch-metrics.json").exists():
        print(f"[{repo['name']}] measuring units and dependencies (Phase 1b) ...", file=sys.stderr)
        if sh([sys.executable, str(HERE / "archmetrics.py"), str(tag_dir), "--repo", str(clone)]) != 0:
            sys.exit(f"[{repo['name']}] archmetrics.py failed")
    return tag_dir


def preflight(model: str | None) -> None:
    """Fail fast if Claude Code cannot answer, instead of starting many runs that all fail."""
    import json
    cmd = ["claude", "-p", "--output-format", "json"] + (["--model", model] if model else []) + ["Reply with the word ok"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except FileNotFoundError:
        sys.exit("The 'claude' command was not found. Install Claude Code first.")
    except subprocess.TimeoutExpired:
        sys.exit("Claude Code did not answer within 3 minutes. Check your connection and login.")
    try:
        res = json.loads(proc.stdout)
    except json.JSONDecodeError:
        res = {"is_error": True, "result": (proc.stdout or proc.stderr).strip()[:500]}
    if proc.returncode != 0 or res.get("is_error"):
        msg = str(res.get("result", ""))
        hint = ("\nYour Claude Code login has expired: run 'claude', type /login, approve in the browser, then /exit."
                if "auth" in msg.lower() or "oauth" in msg.lower() else "")
        sys.exit(f"Claude Code is not ready: {msg}{hint}")
    print("Claude Code login check passed.", file=sys.stderr)


COST_LOCK = threading.Lock()


def spent(base: Path, tag: str) -> float:
    """US dollars recorded in the run logs of every run under this tag (phases plus repairs)."""
    total = 0.0
    for log in base.glob(f"*/{tag}/run-*/run_log.json"):
        try:
            for run in json.loads(log.read_text()).get("runs", []):
                for ph in run.get("phases", []):
                    total += (ph.get("total_cost_usd") or 0) + (ph.get("repair_cost_usd") or 0)
        except (OSError, ValueError):
            pass
    return total


def safe_prepare(repo: dict, base: Path, tag: str, from_tag: str | None):
    """prepare(), but a failure skips this repository instead of stopping the batch."""
    try:
        return repo, prepare(repo, base, tag, from_tag), None
    except SystemExit as e:
        return repo, None, str(e)
    except Exception as e:  # noqa: BLE001 - report and continue with the other repositories
        return repo, None, f"[{repo['name']}] {type(e).__name__}: {e}"


def run_one(name: str, tag_dir: Path, clone: Path, k: int, args) -> tuple[str, int, int]:
    if args.max_cost is not None:
        with COST_LOCK:
            used = spent(args.base, args.tag)
        if used >= args.max_cost:
            print(f"[{name} run-{k}] not started: ${used:.2f} spent under {args.tag}, cap ${args.max_cost:.2f}",
                  file=sys.stderr)
            return name, k, 99
    run_dir = tag_dir / f"run-{k}"
    run_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("inventory.json", "arch-metrics.json", "arch-units.md"):
        if not (run_dir / fname).exists():
            shutil.copy(tag_dir / fname, run_dir / fname)
    cmd = [sys.executable, str(HERE / "run_claude.py"), str(run_dir), "--repo", str(clone), "--skip-existing"]
    if args.from_tag:
        src = tag_dir.parent / args.from_tag / f"run-{k}"
        for fname in COPY_FROM_RUN:
            if (src / fname).exists() and not (run_dir / fname).exists():
                shutil.copy(src / fname, run_dir / fname)
        if (src / "run_log.json").exists() and not (run_dir / "source_run_log.json").exists():
            shutil.copy(src / "run_log.json", run_dir / "source_run_log.json")
        (run_dir / "source.json").write_text(json.dumps({"copied_from": str(src.resolve()), "files": COPY_FROM_RUN}, indent=2))
        cmd += ["--phases", V3_PHASES]
    if args.prompts:
        cmd += ["--prompts", str(Path(args.prompts).resolve())]
    if args.model:
        cmd += ["--model", args.model]
    code = sh(cmd, log=run_dir / "console.log")
    if code == 0 and not args.no_report:
        sh([sys.executable, str(HERE / "report.py"), str(run_dir)], log=run_dir / "console.log")
    return name, k, code


def main():
    p = argparse.ArgumentParser(description="Run the same analysis several times per repository.")
    p.add_argument("repo_list", type=Path, help="text file: name url [commit] per line")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--jobs", type=int, default=6, help="how many runs at once")
    p.add_argument("--tag", default="v3.1", help="folder name for this run set (default v3.1)")
    p.add_argument("--max-cost", type=float, help="stop starting new runs once the runs under this tag have cost this "
                                                  "many US dollars in total (runs already started finish)")
    p.add_argument("--from-tag", help="reuse the finished runs in this tag folder (e.g. v2.1) and run only the "
                                      "architecture, effects and tradeoffs phases on copies of them")
    p.add_argument("--prompts", help="prompt folder (default prompts/v3.1)")
    p.add_argument("--model", help="model (default: the pinned model in run_claude.py)")
    p.add_argument("--base", type=Path, default=Path("runs"))
    p.add_argument("--only", help="comma-separated repository names to include")
    p.add_argument("--no-report", action="store_true")
    args = p.parse_args()

    repos = read_list(args.repo_list)
    if args.only:
        keep = set(args.only.split(","))
        repos = [r for r in repos if r["name"] in keep]
    preflight(args.model or "claude-opus-5-5")
    jobs, skipped = [], []
    print(f"Preparing {len(repos)} repositories ({args.jobs} at a time: clone, Phase 1, Phase 1b) ...", file=sys.stderr)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        prepared = list(pool.map(lambda r: safe_prepare(r, args.base, args.tag, args.from_tag), repos))
    for r, tag_dir, err in prepared:
        if err:
            skipped.append(err)
            print(f"SKIPPED {err}", file=sys.stderr)
            continue
        for k in range(1, args.runs + 1):
            if args.from_tag and not (args.base / r["name"] / args.from_tag / f"run-{k}" / "04-verdict.json").exists():
                print(f"[{r['name']}] {args.from_tag}/run-{k} has no 04-verdict.json; skipped", file=sys.stderr)
                continue
            jobs.append((r["name"], tag_dir, args.base / r["name"] / "repo", k))
    print(f"Starting {len(jobs)} runs, {args.jobs} at a time. Progress is in each run folder's console.log.",
          file=sys.stderr)
    failed, capped = [], []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run_one, n, t, c, k, args) for n, t, c, k in jobs]
        for fut in as_completed(futures):
            name, k, code = fut.result()
            if code == 99:
                capped.append(f"{name} run-{k}")
                continue
            print(f"[{name} run-{k}] {'done' if code == 0 else f'FAILED (exit {code})'}", file=sys.stderr)
            if code != 0:
                failed.append(f"{name} run-{k}")
    if args.max_cost is not None:
        print(f"Spent under {args.tag}: ${spent(args.base, args.tag):.2f} (cap ${args.max_cost:.2f})", file=sys.stderr)
        if capped:
            print(f"{len(capped)} runs were not started because of the cost cap; raise --max-cost and rerun the same "
                  f"command to continue: " + ", ".join(sorted(capped)), file=sys.stderr)
    if skipped:
        print(f"{len(skipped)} repositories could not be prepared and were skipped:\n  " + "\n  ".join(skipped),
              file=sys.stderr)
    if failed:
        print("Failed runs (rerun the same command; finished phases are skipped): " + ", ".join(failed), file=sys.stderr)
        sys.exit(1)
    if capped:
        return
    print(f"All runs finished. Compare them with: python3 match_runs.py {args.base} --tag {args.tag}\n"
          f"and the new phases with: python3 match_v3.py {args.base} --tag {args.tag}", file=sys.stderr)


if __name__ == "__main__":
    main()
