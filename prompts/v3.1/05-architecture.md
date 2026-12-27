# Phase 5: architecture

Repository: {repo_name} (primary language: {language}), HEAD {head_short}.

The program has already measured the architecture without AI. Read these with the Read tool first:
- `{arch_units_path}`: the build units (Maven or Gradle modules, or Python subpackages), the import dependencies between units with counts, which of them the build also declares, the external libraries each unit imports, and change coupling between units in the window.
- `{inventory_path}`: the Phase 1 facts.

In this phase the system rules on working environment, evidence, self-check and output apply. The rules on frequencies, statuses, decisions and the 10 to 15 items are for the debt and credit phases and do not apply here.

## Your task: group the units into components and name them

Do not count imports, files, lines or co-changes: the program has counted them and will compute every number in the architecture diagram from your grouping. Your job is the part that needs judgement.

1. **Components.** Group the units into {min_components} to 15 components by responsibility. Every unit ID listed in the units table must appear in exactly one component's `units`. Prefer the grouping the repository itself suggests: the build's own module hierarchy, package names, and what the README or architecture docs describe. Keep units that the import table shows are tightly connected together unless their responsibilities clearly differ.
2. **Name and describe** each component: a short name, its responsibility in one sentence, and its `kind`. Give at least one piece of evidence for the responsibility (a build file, a README or docs section, a package-info file or a central class).
3. **Style.** Describe the architectural style as observed, in one paragraph (for example "core API plus extension modules loaded through an SPI"). Mark it `observed` (stated in docs or visible in code, such as an SPI loader) or `inferred`, with evidence.
4. **Rules the repository states.** List dependencies that break a rule the repository states itself: ArchUnit or import-linter configuration, enforcer or module-info rules, or written architecture docs. Cite the rule and its file, and the two components. Check the import table for the dependency; do not count it yourself. Leave the list empty if the repository states no rules; do not invent any.
5. **Docs versus code.** Where the documented architecture differs from the measured one (for example the docs describe a layer that the import table shows is bypassed), say so with evidence.

Use component IDs `K1`, `K2`, … in order of your choice; they never clash with debt (`D`) or credit (`C`) IDs.

Return JSON in exactly this shape:

{
  "phase": "architecture",
  "prompt_version": "v3.1",
  "components": [
    {
      "id": "K1",
      "name": "short name",
      "responsibility": "one sentence",
      "kind": "core",
      "units": ["U1", "U4"],
      "evidence": [{"file": "module-a/pom.xml", "lines": null, "commit": null, "note": "what this shows"}]
    }
  ],
  "grouping_rationale": "two to four sentences on how you grouped the units",
  "style": {"summary": "one paragraph", "basis": "observed", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]},
  "rule_violations": [{"rule": "the stated rule", "source": "file that states it", "from": "K2", "to": "K5", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "the import that breaks it"}]}],
  "docs_vs_code": [{"description": "one or two sentences", "evidence": [{"file": "path", "lines": null, "commit": null, "note": "what this shows"}]}],
  "suspected_unconfirmed": ["things you suspected but could not confirm"],
  "self_check": [{"claim": "what was checked", "command": "command run", "result": "confirmed or corrected: details"}]
}

`kind` is one of "core", "api", "extension", "integration", "infrastructure", "tooling" or "other". `basis` is "observed" or "inferred". Every `evidence` entry is an object naming at least a file or a commit.
