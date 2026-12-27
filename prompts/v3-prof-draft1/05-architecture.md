# Phase 5: architecture

Repository: {repo_name} (primary language: {language}), HEAD {head_short}.
Phase 1 facts, measured by a script without AI: {inventory_path}. Read it first with the Read tool.

Build a component-level map of the system as it is at HEAD. The program draws it as the architecture diagram in the report, and the next phase uses it to place the debt and credit items. Describe the architecture the code actually has, not the one the documentation describes; where they differ, say so.

## Steps

1. **Build units.** List the units the build declares: Maven or Gradle modules (`pom.xml` `<modules>`, `settings.gradle`), or Python packages (directories with `__init__.py` under the package root). Use the inventory where it already lists them.
2. **Components.** Group the units into 6 to 15 components by responsibility. A component is a set of path prefixes. Each tracked main-source file belongs to exactly one component, or to `other`. Test sources, examples, benchmarks and docs are not components; leave them out of `paths`.
3. **Coverage.** Count the main-source files and how many your `paths` cover, with the commands used. Aim for at least 90% coverage; if you get less, say why.
4. **Dependencies.** For every pair of components, count the import lines in A's main sources that refer to B's packages or modules (Java `import` statements; Python `import` and `from … import` statements). Report `import_count` with the exact command. Set `declared` to true when the build also declares the dependency (a Maven or Gradle dependency, or a package requirement), and false otherwise. Leave out pairs with an `import_count` of 0 that are also not declared.
5. **External dependencies.** List up to 10 third-party libraries or frameworks that shape the architecture (for example Netty, Spring, gRPC, PyTorch, NumPy). Give the components that import each one, with import counts.
6. **Structure.**
   - `cycles`: pairs or groups of components that import each other, directly or through other components.
   - `rule_violations`: dependencies that break a rule the repository states itself, for example in ArchUnit or import-linter configuration, a module-info file or architecture docs. Cite the rule. Leave this empty if the repository states no rules; do not invent any.
   - `style`: the architectural style as observed, in one paragraph (for example "core API plus extension modules loaded through an SPI"). Mark it `observed` or `inferred`.
7. **Change coupling.** In the window `--since={window_since} --until={window_until}`, find the 10 component pairs most often changed together in one non-merge, non-bot commit, with the command used. Change coupling between components that have no import dependency is hidden coupling; flag those pairs.

Use component IDs `K1`, `K2`, … so they never clash with debt (`D`) or credit (`C`) IDs.

Return JSON in exactly this shape:

{
  "phase": "architecture",
  "prompt_version": "v3",
  "style": {"summary": "one paragraph", "basis": "observed", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]},
  "components": [
    {
      "id": "K1",
      "name": "short name",
      "responsibility": "one sentence",
      "kind": "core",
      "paths": ["module-a/src/main/"],
      "source_files": 120,
      "lines": 15400,
      "evidence": [{"file": "module-a/pom.xml", "lines": null, "commit": null, "note": "declares the module"}]
    }
  ],
  "coverage": {"main_source_files": 1000, "assigned": 960, "command": "exact command", "note": "what is in other, and why"},
  "dependencies": [
    {"from": "K2", "to": "K1", "import_count": 42, "declared": true, "command": "exact command"}
  ],
  "external": [
    {"id": "X1", "name": "Netty", "used_by": [{"component": "K3", "import_count": 120}], "command": "exact command"}
  ],
  "cycles": [{"components": ["K1", "K4"], "evidence": "the import counts in each direction"}],
  "rule_violations": [{"rule": "the stated rule", "source": "file that states it", "from": "K2", "to": "K5", "import_count": 3}],
  "change_coupling": [{"components": ["K1", "K4"], "window_commits": 17, "has_import_dependency": false, "command": "exact command"}],
  "docs_vs_code": ["any place where the documented architecture differs from the code, or empty"],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

`kind` is one of "core", "api", "extension", "integration", "infrastructure", "tooling" or "other".
