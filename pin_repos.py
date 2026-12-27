#!/usr/bin/env python3
"""
Pin every repository in a list to the commit its default branch points at now, so a large study analyses
fixed snapshots and can be rerun or extended later on exactly the same code.

Input: one repository per line, "name url" (a third column, an existing commit, is kept as it is).
Lines starting with # are comments. Output: the same format with the commit filled in, ready for
reliability.py, plus a comment line recording when the list was pinned.

Usage:
    python pin_repos.py repos-study.txt --out repos-study-pinned.txt
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def head_commit(url: str) -> str | None:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")  # a missing or private repository fails instead of asking for a login
    r = subprocess.run(["git", "ls-remote", url, "HEAD"], capture_output=True, text=True, timeout=120, env=env)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return r.stdout.split()[0]


def main():
    p = argparse.ArgumentParser(description="Pin repositories to their current default-branch commit.")
    p.add_argument("repo_list", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=8)
    a = p.parse_args()
    rows = []
    for line in a.repo_list.read_text().splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        if len(parts) < 2:
            sys.exit(f"Line without a URL: {line!r} (expected: name url [commit])")
        rows.append(parts[:3])
    names = [r[0] for r in rows]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        sys.exit(f"Repository names must be unique; repeated: {', '.join(dupes)}")
    todo = [r for r in rows if len(r) == 2]
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        found = dict(zip((r[0] for r in todo), pool.map(lambda r: head_commit(r[1]), todo)))
    failed = [n for n, c in found.items() if not c]
    width = max(len(r[0]) for r in rows)
    out = [f"# name  url  commit. Pinned {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by pin_repos.py "
           f"(default-branch HEAD at that time)."]
    for r in rows:
        commit = r[2] if len(r) == 3 else found.get(r[0])
        if commit:
            out.append(f"{r[0]:<{width}}  {r[1]}  {commit}")
        else:
            out.append(f"# NOT PINNED (unreachable): {r[0]}  {r[1]}")
    a.out.write_text("\n".join(out) + "\n")
    print(f"Wrote {a.out}: {len(rows) - len(failed)} pinned" + (f", {len(failed)} unreachable: {', '.join(failed)}"
                                                                 if failed else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
