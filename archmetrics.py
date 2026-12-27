#!/usr/bin/env python3
"""
Phase 1b (v3J): architecture facts, measured without AI.

Everything Phase 5 needs that can be counted is counted here, so the architecture diagram does not
depend on what Claude happens to count in a given run:

  - main-source files (tests, examples, benchmarks, demos and docs left out)
  - build units: Maven or Gradle modules (Java), or packages one level below each top-level package
    (Python); a unit holding more than 35% of the main sources is split one directory level deeper
  - the import graph between units (Java import statements, Python import / from-import statements),
    with declared build dependencies between modules (Maven, Gradle)
  - external libraries and which units import them
  - change coupling in the analysis window, skipping merges, bot commits and sweep commits

Claude's Phase 5 then only groups these units into components and names them. arch.py turns the
grouping into the component graph (dependencies, cycles, change coupling) with the same numbers.

Usage:
    python archmetrics.py runs/debezium/v3J --repo runs/debezium/repo
    (needs <run_dir>/inventory.json from metrics.py; writes arch-metrics.json and arch-units.md there)

Requires Python 3.9+ and git. No third-party packages.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = "3.1"
SPLIT_SHARE = 0.35        # a unit with more than this share of main-source files is split one level deeper
SPLIT_MIN_FILES = 100     # ... if it also has at least this many files
SPLIT_MAX_GROUPS = 40     # ... and the split gives 2 to this many groups (otherwise it stays one unit)
SPLIT_ROUNDS = 3
SWEEP_MAX_FILES = 50      # commits touching more main-source files than this are sweeps (formatting, licence headers)
SWEEP_MAX_UNIT_SHARE = 0.5  # ... or touching more than this share of units (when there are at least 10 units)
MIN_COCHANGE = 5          # unit or component pairs need at least this many shared commits to count as coupled
EDGE_LIST_LIMIT = 600     # unit edges written to arch-units.md

NON_MAIN_SEGMENT = re.compile(
    r"^(.*[-_])?(test|tests|testing|testsuite|test_\w+|it|itest|integration-tests?|demo|demos|example|examples|sample|samples|"
    r"benchmark|benchmarks|jmh|perf|doc|docs|asv_benchmarks|build_tools|maint_tools)$", re.IGNORECASE)
BOT_RE = re.compile(r"\[bot\]|\bbot$", re.IGNORECASE)
JAVA_PKG = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)
JAVA_IMPORT = re.compile(r"^\s*import\s+(static\s+)?([\w.]+?)(\.\*)?\s*;", re.MULTILINE)
JDK_PREFIXES = ("java.", "javax.", "jdk.", "sun.", "com.sun.", "jakarta.annotation.")
THREE_SEGMENT_ORGS = {"org.apache", "com.google", "com.fasterxml", "org.eclipse", "org.jboss", "io.quarkus",
                      "io.micrometer", "io.opentelemetry", "com.alibaba"}
PY_STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}


# ---------------------------------------------------------------- helpers

def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def read(repo: Path, rel: str) -> str:
    try:
        return (repo / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def parent_dir(path: str) -> str:
    p = str(PurePosixPath(path).parent)
    return "" if p == "." else p


def is_test_file(f: str, lang: str) -> bool:
    name = PurePosixPath(f).name
    if lang == "python":
        return (name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"
                or "/tests/" in f"/{f}" or "/testing/" in f"/{f}")
    return "src/test/" in f or bool(re.search(r"(Test|Tests|IT|TestCase)\.java$", name))


def is_main_source(f: str, lang: str) -> bool:
    ext = ".py" if lang == "python" else ".java"
    if not f.endswith(ext) or is_test_file(f, lang):
        return False
    dirs = f.split("/")[:-1]
    if lang == "java" and "src" in dirs:  # package folders below src/ (org/demo/...) are names, not test or demo folders
        dirs = dirs[:dirs.index("src")]
    return not any(NON_MAIN_SEGMENT.match(seg) for seg in dirs)


# ---------------------------------------------------------------- units

def java_units(files: list[str], all_files: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """file -> unit path (deepest directory with a build file); unit path -> build file."""
    build_dirs = {}
    for f in all_files:
        name = PurePosixPath(f).name
        if name in ("pom.xml", "build.gradle", "build.gradle.kts"):
            d = parent_dir(f)
            if d not in build_dirs or name == "pom.xml":
                build_dirs[d] = f
    out = {}
    for f in files:
        d = parent_dir(f)
        while True:
            if d in build_dirs:
                out[f] = d
                break
            if d == "":
                out[f] = ""
                break
            d = parent_dir(d)
    return out, build_dirs


def python_packages(all_py: list[str]) -> dict[str, str]:
    """top-level package dir -> import root dir (its parent)."""
    inits = {parent_dir(f) for f in all_py if PurePosixPath(f).name == "__init__.py"}
    tops = {}
    for d in inits:
        par = parent_dir(d)
        if d and par not in inits and not any(NON_MAIN_SEGMENT.match(s) for s in d.split("/")):
            tops[d] = par
    return tops


def python_units(files: list[str], tops: dict[str, str]) -> dict[str, str]:
    out = {}
    for f in files:
        top = max((t for t in tops if f.startswith(t + "/")), key=len, default=None)
        if top is None:
            continue  # outside any package: scripts, setup.py and the like are not main source
        rest = f[len(top) + 1:].split("/")
        out[f] = top if len(rest) == 1 else f"{top}/{rest[0]}"
    return out


def split_large(file_unit: dict[str, str], notes: list[str]) -> dict[str, str]:
    """Split a dominant unit one directory level deeper, below its files' common directory."""
    for _ in range(SPLIT_ROUNDS):
        counts = Counter(file_unit.values())
        total = sum(counts.values())
        if not counts:
            break
        unit, n = counts.most_common(1)[0]
        if n <= SPLIT_MIN_FILES or n / total <= SPLIT_SHARE:
            break
        members = [f for f, u in file_unit.items() if u == unit]
        rel = [f[len(unit) + 1:] if unit else f for f in members]
        dirs = [r.split("/")[:-1] for r in rel]
        common = []
        for parts in zip(*dirs):
            if len(set(parts)) == 1:
                common.append(parts[0])
            else:
                break
        base = "/".join(([unit] if unit else []) + common)
        groups = {}
        for f, d in zip(members, dirs):
            nxt = d[len(common)] if len(d) > len(common) else None
            groups[f] = f"{base}/{nxt}" if nxt else f"{base}/(root)"
        n_groups = len(set(groups.values()))
        if not 2 <= n_groups <= SPLIT_MAX_GROUPS:
            notes.append(f"{unit or '(repository root)'} holds {n} of {total} main-source files but splitting it one "
                         f"level below {base or '(root)'} would give {n_groups} groups, so it stays one unit")
            break
        notes.append(f"{unit or '(repository root)'} held {n} of {total} main-source files, so it was split into "
                     f"{n_groups} units one level below {base}")
        file_unit.update(groups)
    return file_unit


# ---------------------------------------------------------------- imports

def java_lib_key(name: str) -> str:
    parts = name.split(".")
    if name.startswith("org.springframework.boot."):
        return "org.springframework.boot"
    two = ".".join(parts[:2])
    return ".".join(parts[:3]) if two in THREE_SEGMENT_ORGS and len(parts) > 3 else two


def java_imports(repo: Path, main: list[str], all_java: list[str], file_unit: dict[str, str]):
    fqn, pkg_files, file_pkg = {}, defaultdict(set), {}
    for f in all_java:
        m = JAVA_PKG.search(read(repo, f)[:20000])
        pkg = m.group(1) if m else ""
        file_pkg[f] = pkg
        fqn[(pkg + "." if pkg else "") + PurePosixPath(f).stem] = f
        pkg_files[pkg].add(f)
    internal_roots = {".".join(p.split(".")[:3]) for p in pkg_files if p}

    def resolve_class(name: str):
        parts = name.split(".")
        for cut in range(0, min(3, len(parts) - 1) + 1):
            cand = ".".join(parts[:len(parts) - cut]) if cut else name
            if cand in fqn:
                return fqn[cand]
        return None

    edges = Counter()
    edge_files = defaultdict(set)
    external = defaultdict(Counter)
    unresolved_internal = 0
    lines_seen = 0
    for f in main:
        src_unit = file_unit[f]
        for static, name, star in JAVA_IMPORT.findall(read(repo, f)):
            lines_seen += 1
            targets = set()
            if star and not static and name in pkg_files:
                targets = {file_unit[t] for t in pkg_files[name] if t in file_unit}
                if not targets:
                    continue  # package exists only in tests or non-main code
            else:
                cls = name if (star or not static) else name.rsplit(".", 1)[0]
                t = resolve_class(cls)
                if t is not None:
                    if t in file_unit:
                        targets = {file_unit[t]}
                    else:
                        continue
                elif ".".join(name.split(".")[:3]) in internal_roots:
                    unresolved_internal += 1
                    continue
                elif not name.startswith(JDK_PREFIXES):
                    external[java_lib_key(name)][src_unit] += 1
                    continue
                else:
                    continue
            for tu in targets:
                if tu != src_unit:
                    edges[(src_unit, tu)] += 1
                    edge_files[(src_unit, tu)].add(f)
    return edges, edge_files, external, {"import_lines": lines_seen, "unresolved_internal": unresolved_internal,
                                         "method": "regex over 'import' lines of main-source .java files; classes "
                                                   "resolved by package + file name (nested classes by stripping "
                                                   "segments); wildcard imports count once per target unit; "
                                                   "same-package references need no import and are not counted"}


def python_imports(repo: Path, main: list[str], tops: dict[str, str], file_unit: dict[str, str]):
    modules = {}
    for top, root in tops.items():
        for f in git(repo, "ls-files", "-z", "--", top).split("\0"):
            if f.endswith(".py"):
                rel = f[len(root) + 1:] if root else f
                mod = rel[:-3].replace("/", ".")
                if mod.endswith(".__init__"):
                    mod = mod[:-9]
                modules[mod] = f
    top_names = {PurePosixPath(t).name for t in tops}

    def resolve(name: str):
        parts = name.split(".")
        for k in range(len(parts), 0, -1):
            m = ".".join(parts[:k])
            if m in modules:
                return modules[m]
        return None

    edges = Counter()
    edge_files = defaultdict(set)
    external = defaultdict(Counter)
    unresolved_internal = failures = statements = 0
    for f in main:
        try:
            tree = ast.parse(read(repo, f))
        except (SyntaxError, ValueError):
            failures += 1
            continue
        top = max((t for t in tops if f.startswith(t + "/")), key=len)
        root = tops[top]
        rel = f[len(root) + 1:] if root else f
        mod = rel[:-3].replace("/", ".")
        is_pkg = mod.endswith(".__init__")
        package = mod[:-9] if is_pkg else mod.rsplit(".", 1)[0]
        src_unit = file_unit[f]
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base_parts = package.split(".")
                    base_parts = base_parts[:len(base_parts) - (node.level - 1)] if node.level > 1 else base_parts
                    base = ".".join(base_parts + ([node.module] if node.module else []))
                else:
                    base = node.module or ""
                names = [base + "." + a.name if a.name != "*" else base for a in node.names]
            else:
                continue
            statements += 1
            targets, ext = set(), set()
            for name in names:
                if not name:
                    continue
                t = resolve(name)
                if t is not None:
                    if t in file_unit:
                        targets.add(file_unit[t])
                elif name.split(".")[0] in top_names:
                    unresolved_internal += 1
                elif name.split(".")[0] not in PY_STDLIB:
                    ext.add(name.split(".")[0])
            for tu in targets:
                if tu != src_unit:
                    edges[(src_unit, tu)] += 1
                    edge_files[(src_unit, tu)].add(f)
            for lib in ext:
                external[lib][src_unit] += 1
    return edges, edge_files, external, {"import_statements": statements, "unresolved_internal": unresolved_internal,
                                         "parse_failures": failures,
                                         "method": "Python ast over main-source .py files: 'import x' and 'from x "
                                                   "import y' (relative imports resolved against the file's package; "
                                                   "'y' tried as a submodule first); imports inside functions and "
                                                   "TYPE_CHECKING blocks are counted too; one count per statement and "
                                                   "target unit"}


# ---------------------------------------------------------------- declared build dependencies

def declared_java(repo: Path, build_dirs: dict[str, str], module_of_unit: dict[str, str]) -> set[tuple[str, str]]:
    """Pairs of module directories (A declares a dependency on B) from pom.xml or build.gradle."""
    artifact, deps = {}, {}
    for d, bf in build_dirs.items():
        text = read(repo, bf)
        if bf.endswith("pom.xml"):
            body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
            own = re.sub(r"<parent>.*?</parent>", "", body, flags=re.S)
            own = re.sub(r"<(dependencyManagement|dependencies|build|profiles|pluginManagement)>.*", "", own, flags=re.S)
            m = re.search(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", own)
            if m:
                artifact[m.group(1)] = d
            managed = re.sub(r"<dependencyManagement>.*?</dependencyManagement>", "", body, flags=re.S)
            deps[d] = {re.search(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", blk).group(1)
                       for blk in re.findall(r"<dependency>(.*?)</dependency>", managed, flags=re.S)
                       if re.search(r"<artifactId>", blk) and not re.search(r"<scope>\s*test\s*</scope>", blk)}
        else:
            artifact[PurePosixPath(d).name or "(root)"] = d
            deps[d] = {p.split(":")[-1] for conf, p in re.findall(
                r"^\s*(\w+)\s*\(?\s*project\(\s*['\"]([:\w.\-]+)['\"]\s*\)", text, flags=re.M)
                if not conf.lower().startswith("test")}  # testImplementation and the like are test scope
    pairs = set()
    for d, names in deps.items():
        for n in names:
            if n in artifact and artifact[n] != d:
                pairs.add((d, artifact[n]))
    return pairs


# ---------------------------------------------------------------- change coupling

def window_commits(repo: Path, since: str, until: str, bots: set[str], file_unit: dict[str, str], n_units: int):
    out = git(repo, "log", "--no-merges", f"--since={since}", f"--until={until}", "--format=@@%h%x09%aN",
              "--name-only", "--no-renames")
    commits, cur = [], None
    for line in out.splitlines():
        if line.startswith("@@"):
            h, _, author = line[2:].partition("\t")
            cur = {"hash": h, "author": author, "files": []}
            commits.append(cur)
        elif line.strip() and cur is not None:
            cur["files"].append(line.strip())
    kept, stats = [], Counter()
    for c in commits:
        stats["window_non_merge_commits"] += 1
        if BOT_RE.search(c["author"]) or c["author"] in bots:
            stats["bot_commits_skipped"] += 1
            continue
        main = [f for f in c["files"] if f in file_unit]
        if not main:
            stats["commits_without_main_source"] += 1
            continue
        units = sorted({file_unit[f] for f in main})
        if len(main) > SWEEP_MAX_FILES or (n_units >= 10 and len(units) > SWEEP_MAX_UNIT_SHARE * n_units):
            stats["sweep_commits_skipped"] += 1
            continue
        stats["commits_used"] += 1
        kept.append((c["hash"], units))
    return kept, dict(stats)


def coupling(commit_groups: list[list[str]], min_shared: int = MIN_COCHANGE) -> list[dict]:
    """Pairs changed together: shared commits, and confidence = shared / commits of the less-changed one."""
    n = Counter()
    pair = Counter()
    for groups in commit_groups:
        g = sorted(set(groups))
        n.update(g)
        pair.update(combinations(g, 2))
    rows = []
    for (a, b), k in pair.items():
        if k >= min_shared:
            rows.append({"pair": [a, b], "shared_commits": k, "commits_a": n[a], "commits_b": n[b],
                         "confidence": round(k / min(n[a], n[b]), 3)})
    rows.sort(key=lambda r: (-r["confidence"], -r["shared_commits"], r["pair"]))
    return rows


# ---------------------------------------------------------------- main

def measure(run_dir: Path, repo: Path) -> dict:
    inv = json.loads((run_dir / "inventory.json").read_text())
    lang = inv["language"]["primary"]
    if lang not in ("java", "python"):
        raise SystemExit(f"archmetrics supports Java and Python repositories, not {lang}.")
    head = git(repo, "rev-parse", "HEAD").strip()
    if head != inv["meta"]["head_commit"]:
        raise SystemExit(f"The clone is at {head[:8]} but the inventory was measured at {inv['meta']['head_short']}.")
    win = inv["meta"]["window"]
    bots = set(inv.get("history", {}).get("authors", {}).get("bots") or [])
    all_files = [f for f in git(repo, "ls-files", "-z").split("\0") if f]
    ext = ".py" if lang == "python" else ".java"
    lang_files = [f for f in all_files if f.endswith(ext)]
    main = sorted(f for f in lang_files if is_main_source(f, lang))
    notes: list[str] = []

    if lang == "java":
        file_unit, build_dirs = java_units(main, all_files)
        module_of = dict(file_unit)
        tops = {}
    else:
        tops = python_packages(lang_files)
        file_unit = python_units(main, tops)
        outside = len(main) - len(file_unit)
        if outside:
            notes.append(f"{outside} non-test .py files are outside any package (scripts, setup files) and are not "
                         f"main source")
        main = sorted(file_unit)
        build_dirs, module_of = {}, dict(file_unit)
    file_unit = split_large(file_unit, notes)

    unit_paths = sorted(set(file_unit.values()))
    uid = {p: f"U{i}" for i, p in enumerate(unit_paths, 1)}
    lines = Counter()
    for f in main:
        lines[file_unit[f]] += read(repo, f).count("\n")
    files_per_unit = Counter(file_unit.values())

    if lang == "java":
        edges, edge_files, external, imp_method = java_imports(repo, main, lang_files, file_unit)
        decl_modules = declared_java(repo, build_dirs, module_of)
        unit_module = {u: module_of[f] for f, u in file_unit.items()}
        declared = {(a, b) for a in unit_paths for b in unit_paths if a != b
                    and (unit_module[a], unit_module[b]) in decl_modules}
        declared_method = ("Maven <dependency> artifactIds (dependencyManagement and test scope ignored) or Gradle project(':x') "
                           "references, matched to the modules' own artifactIds or directory names")
    else:
        edges, edge_files, external, imp_method = python_imports(repo, main, tops, file_unit)
        declared, declared_method = None, "not applicable: one Python distribution has no declared dependencies between its packages"

    kept, cstats = window_commits(repo, win["since"], win["until"], bots, file_unit, len(unit_paths))
    unit_coupling = coupling([units for _, units in kept])

    units = []
    for p in unit_paths:
        modules = {module_of[f] for f in main if file_unit[f] == p}
        units.append({"id": uid[p], "path": p or "(repository root)", "files": files_per_unit[p], "lines": lines[p],
                      "module": sorted(modules)[0] if len(modules) == 1 else None,
                      "build_file": build_dirs.get(p) if lang == "java" else None})
    edge_rows = []
    for (a, b), k in sorted(edges.items(), key=lambda kv: (-kv[1], kv[0])):
        edge_rows.append({"from": uid[a], "to": uid[b], "import_count": k, "importing_files": len(edge_files[(a, b)]),
                          "declared": None if declared is None else (a, b) in declared})
    ext_rows = []
    for lib, per in sorted(external.items(), key=lambda kv: -sum(kv[1].values())):
        ext_rows.append({"name": lib, "import_count": sum(per.values()),
                         "used_by": [{"unit": uid[u], "import_count": c} for u, c in per.most_common()]})
    return {
        "schema_version": SCHEMA_VERSION,
        "repository": inv["meta"]["source"], "head_commit": head, "language": lang,
        "window": {"since": win["since"], "until": win["until"]},
        "settings": {"split_share": SPLIT_SHARE, "split_min_files": SPLIT_MIN_FILES, "split_max_groups": SPLIT_MAX_GROUPS,
                     "sweep_max_files": SWEEP_MAX_FILES, "sweep_max_unit_share": SWEEP_MAX_UNIT_SHARE,
                     "min_cochange": MIN_COCHANGE},
        "main_source": {"files": len(main), "language_files": len(lang_files), "lines": sum(lines.values()),
                        "method": "git-tracked source files that are not tests (metrics.py rules plus conftest.py and "
                                  "testing/ folders) and not under test, demo, example, sample, benchmark or docs "
                                  "folders or modules"},
        "unit_method": ("deepest directory holding pom.xml, build.gradle or build.gradle.kts" if lang == "java" else
                        "top-level package (directory with __init__.py whose parent has none) plus one level of "
                        "subpackage") + f"; a unit with more than {int(SPLIT_SHARE * 100)}% of the main-source files "
                        f"is split one directory level deeper when that gives 2 to {SPLIT_MAX_GROUPS} groups",
        "unit_notes": notes,
        "units": units,
        "dependencies": edge_rows, "dependency_method": imp_method, "declared_method": declared_method,
        "external": ext_rows[:25],
        "change": {"stats": cstats,
                   "method": f"git log --no-merges --since={win['since']} --until={win['until']} --name-only "
                             f"--no-renames; bot authors skipped; commits touching more than {SWEEP_MAX_FILES} "
                             f"main-source files or more than {int(SWEEP_MAX_UNIT_SHARE * 100)}% of units skipped as "
                             f"sweeps; only files that exist at HEAD are mapped",
                   "commits": [{"hash": h, "units": [uid[u] for u in us]} for h, us in kept],
                   "unit_pairs": [dict(r, pair=[uid[r["pair"][0]], uid[r["pair"][1]]]) for r in unit_coupling]},
        "file_unit": {f: uid[u] for f, u in sorted(file_unit.items())},
    }


def to_markdown(am: dict) -> str:
    u = {x["id"]: x for x in am["units"]}
    out = [f"# Architecture facts (Phase 1b, measured without AI)", "",
           f"Repository {am['repository']} at {am['head_commit'][:8]}, language {am['language']}. "
           f"{am['main_source']['files']} main-source files, {am['main_source']['lines']} lines.", "",
           f"Units: {am['unit_method']}.", ""]
    out += [f"- {n}" for n in am["unit_notes"]] + ([""] if am["unit_notes"] else [])
    out += ["## Units", "", "| Unit | Path | Files | Lines |", "|---|---|---|---|"]
    out += [f"| {x['id']} | `{x['path']}` | {x['files']} | {x['lines']} |" for x in am["units"]]
    deps = am["dependencies"]
    out += ["", f"## Import dependencies between units ({len(deps)} pairs)", "",
            f"Method: {am['dependency_method']['method']}.",
            f"Declared in the build: {am['declared_method']}.", "",
            "| From | To | Import count | Importing files | Declared |", "|---|---|---|---|---|"]
    for d in deps[:EDGE_LIST_LIMIT]:
        decl = "n/a" if d["declared"] is None else ("yes" if d["declared"] else "no")
        out.append(f"| {d['from']} | {d['to']} | {d['import_count']} | {d['importing_files']} | {decl} |")
    if len(deps) > EDGE_LIST_LIMIT:
        out.append(f"\n{len(deps) - EDGE_LIST_LIMIT} weaker pairs not listed here; all are in arch-metrics.json.")
    out += ["", "## External libraries (most imported)", "", "| Library | Import count | Used by (unit: count) |", "|---|---|---|"]
    for x in am["external"]:
        out.append(f"| {x['name']} | {x['import_count']} | " + ", ".join(f"{y['unit']}: {y['import_count']}"
                                                                          for y in x["used_by"][:8]) + " |")
    ch = am["change"]
    out += ["", "## Change coupling between units (window)", "", f"Method: {ch['method']}.", f"Counts: {ch['stats']}.", "",
            "| Units | Shared commits | Commits of each | Confidence |", "|---|---|---|---|"]
    for r in ch["unit_pairs"][:40]:
        out.append(f"| {r['pair'][0]} + {r['pair'][1]} | {r['shared_commits']} | {r['commits_a']} / {r['commits_b']} | "
                   f"{r['confidence']} |")
    if not ch["unit_pairs"]:
        out.append(f"| none with at least {am['settings']['min_cochange']} shared commits | | | |")
    return "\n".join(out) + "\n"


def run(run_dir: Path, repo: Path) -> dict:
    am = measure(run_dir, repo)
    (run_dir / "arch-metrics.json").write_text(json.dumps(am, indent=1))
    (run_dir / "arch-units.md").write_text(to_markdown(am))
    return am


def main():
    p = argparse.ArgumentParser(description="Phase 1b: architecture facts, no AI.")
    p.add_argument("run_dir", type=Path, help="folder with inventory.json")
    p.add_argument("--repo", type=Path, help="clone at the inventory commit (default <run_dir>/repo)")
    a = p.parse_args()
    run_dir = a.run_dir.expanduser().resolve()
    am = run(run_dir, (a.repo or run_dir / "repo").expanduser().resolve())
    print(f"Wrote {run_dir / 'arch-metrics.json'} and arch-units.md: {len(am['units'])} units, "
          f"{len(am['dependencies'])} unit dependencies, {am['change']['stats'].get('commits_used', 0)} window commits used",
          file=sys.stderr)


if __name__ == "__main__":
    main()
