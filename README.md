# engineering-standards

A versioned, vendor-neutral source of engineering guidance for application repositories and AI development agents. Current release metadata: **0.3.0**.

## Shared core and thin adapters

[Standards](standards/) are the authoritative standing rules. [Workflows](workflows/) are repeatable procedures that link to those rules. [Skills](skills/) package task routing, context, procedures, and completion expectations. [Prompts](templates/.github/prompts/) are small task entry points into workflows.

Application repositories consume a pinned snapshot in `.agent/`. They own their adapters, architecture, commands, path constraints, and product decisions. This repository owns reusable guidance, portable skills, starter templates, and synchronization/validation tools. It does not prescribe application architecture, branching rules, compliance regimes, or release permissions that have not been decided.

## Instructions and adapters

The primary entry point is [templates/AGENTS.md](templates/AGENTS.md), which defines the [instruction precedence](templates/AGENTS.md#instruction-precedence): explicit user task instructions, repository-specific instructions, path-specific instructions, shared engineering standards, then general agent defaults.

Workflow and skill instructions apply when selected for a task and derive their authority from shared standards. They do not create a separate override layer. Adapters may add native behavior but must make conflicts visible rather than silently override the core. Platform-enforced instructions and permissions remain in force; this repository cannot change a host's instruction-loading algorithm.

- Codex: use the repository's `AGENTS.md`, including its manual routing to shared skills.
- Claude Code: the thin [CLAUDE.md](templates/CLAUDE.md) adapter routes to the same entry point.
- GitHub Copilot: [copilot-instructions.md](templates/.github/copilot-instructions.md), path instructions, and prompts route to shared content.
- Other agents: explicitly read `AGENTS.md` and the applicable shared files.

Native automatic discovery varies by agent and interface. `.agent/skills/` is a portable content location, not a promise of native skill discovery. Read the selected `SKILL.md` explicitly, or add a locally owned native wrapper that references it. Do not duplicate its rules.

For C# work, the [.NET standard](standards/dotnet.md) routes to [C# conventions](standards/csharp.md) covering readable style, naming, API design, nullability, dependencies, async code, exceptions, collections, and diagnostics. Repository configuration and established style take precedence over suggested defaults.

For Python work, use the [Python standard](standards/python.md) and [Python engineering skill](skills/sb-python-engineering/SKILL.md) for style, typing, interfaces, mutable state, errors, resources, packaging, concurrency, and validation. Supported runtimes, environment/package tools, formatter, type checker, and test framework remain repository-owned choices.

For C++ work, use the [C++ standard](standards/cpp.md) and [C++ engineering skill](skills/sb-cpp-engineering/SKILL.md) for ownership/lifetimes, interfaces, copy/move behavior, headers, error handling, concurrency, and validation. Compiler/language, naming/style, exception/RTTI, and target-resource policies remain repository-owned; the embedded standard also routes C++ firmware to this guidance.

Adapter syntax references, checked during initialization: [Codex instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [VS Code instructions](https://code.visualstudio.com/docs/agent-customization/custom-instructions), and [VS Code prompts](https://code.visualstudio.com/docs/agent-customization/prompt-files). These are maintainer references; agents need no remote fetch to use this repository.

## Versioning

<!-- authority: repository.versioning -->

[VERSION](VERSION), the [catalog](standards-manifest.yaml), bootstrap pin, and [changelog](CHANGELOG.md) describe the same release. Use semantic versioning:

- **Patch:** clarification with no intended behavior change.
- **Minor:** new guidance or a backward-compatible requirement.
- **Major:** changed or removed requirements that may require consumer updates.

Use this policy even before 1.0. Schema version is separate from the guidance release. Publish immutable version tags only as an authorized release action; an initialized VERSION file does not mean a tag has been published. Update release metadata together. Record migrations for incompatible changes.

A consumer commits its request manifest, exact VERSION, copied content, and generated `sync-state.json` hashes. Keep the source release immutable and record its commit in the update PR. This preserves the exact instruction inputs needed to reproduce previous agent behavior; model versions, tools, and nondeterminism can still affect outputs.

### Upgrading from 0.2.0 to 0.3.0

This minor release adds the [consumer update command](#update-through-a-pull-request). New bootstraps include `tools/update_standards.py`. Existing consumers can copy that standalone helper from the 0.3.0 checkout once and run it from the consumer root, or run `python update.py /path/to/consumer` from the standards checkout. Online updates require Git and an authenticated GitHub CLI; `--source` accepts a clean local checkout for offline updates. Review the diff, run application checks, and commit the update through the consumer's review process.

The manifest schema remains `1`, synchronized scopes and selections are preserved, and existing consumers keep their current pins until explicitly updated. The updater changes the manifest release and managed snapshot only; local adapters, the helper itself, application files, plugin versions, and plugin installations remain locally owned. The manual update process remains supported. See the [0.3.0 changelog](CHANGELOG.md#030---2026-10-22) for validation and recovery behavior.

### Upgrading from 0.1.0 to 0.2.0

This minor release adds guidance, repository bootstrap tooling, and optional library consumer plugins; see the [changelog](CHANGELOG.md#020---2026-10-21) for the full scope. The manifest schema remains `1` and synchronized scopes are unchanged. Existing consumers opt in through a reviewed update: obtain the matching 0.2.0 checkout, change `.agent/manifest.yaml`'s `release` to `0.2.0`, then run synchronization, repeat it, and run `--check` as documented below. Synchronization updates `.agent/VERSION` and hashes; existing pins are not changed automatically. Review expanded guidance and linked dependencies, including the new requirement for commit messages to have a title and a nonempty summary body.

Adapters, bootstrap files, and library consumer tooling remain locally owned. Merge relevant template/runtime updates explicitly; standards synchronization does not install or rebuild plugins. Plugin versions remain independent of the standards release. Roll back by restoring the previous committed manifest, snapshot, and any changed local adapters together, then check against the previous source checkout.

## Adopt a snapshot

For GitHub hosting configuration, follow the [repository setup workflow](workflows/github-repository-setup.md). It covers server-side settings, protections, Actions, and environments in addition to the local files installed below; project-specific branch/release choices remain locally owned.

Use the root [bootstrap command](bootstrap.py) from this checkout to install the common setup into an existing target repository:

```text
python bootstrap.py ../application-repo
python bootstrap.py ../application-repo --check
```

Every repository type receives the same agent adapters, development guide, manifest/pin, and complete shared snapshot. The default type is `repository`; libraries add the consumer tooling in the same command:

```text
python bootstrap.py ../example-library --type library --name example-library --display-name "Example Library" --repository https://github.com/example/example-library
```

Library metadata accepts `--library-ref` (default `HEAD`) and `--plugin-version` (default `0.1.0`). All planned common and type-specific files are checked before writing. Identical files remain untouched; conflicting files require a manual merge. `--check` is read-only and returns 1 for missing files, 2 for conflicts or invalid input. After customizing local instructions, use standards synchronization and the consumer validator for ongoing checks.

See the [bootstrap guide](templates/repository-bootstrap/README.md) for the full layout, customization steps, and manual adoption when existing local instructions need merging. The equivalent manual process is:

1. Obtain a reviewed local checkout of the intended standards release. Bootstrap and synchronization use local files without network downloads.
2. In the consumer, copy the bootstrap `.agent/manifest.yaml`, `.agent/VERSION`, and `.agent/.gitattributes`. Copy or merge the adapter templates and `DEVELOPING.md` without replacing existing local work.
3. Fill in application commands and constraints. Select content identifiers in the manifest; the example selects all available content.
4. Run from the standards checkout (replace the example consumer path):

```text
python tools/validate_repository.py
python tools/sync_standards.py ../application-repo
python tools/sync_standards.py ../application-repo --check
```

Use a Python 3.11+ executable; on Windows, `py -3.12` is an example if `python` points to an older installation. These are examples, not required application commands.

The consumer manifest's release must exactly match the local checkout. Selection includes transitive dependencies expressed by relative Markdown links in shared content, so linked standards and workflows remain usable offline. Select only needed adapter/path templates and adjust their links if narrowing the snapshot.

### Optional library consumer tooling

Use `bootstrap.py --type library` as above for the common setup plus a consumer catalog, integration skill/plugin, validation workflow, and standalone packaging tool. Build plugins for Codex, Claude Code, or GitHub Copilot with `consumer_tooling.py bundle --agent codex|claude|copilot`; `--agent all` builds one combined archive from the same skill and references. Omitting `--agent` retains the Codex default. For a library that already has customized baseline instructions, [the library tooling guide](docs/library-consumer-tooling.md) also documents the add-on-only `tools/bootstrap_library.py` command. Generated files are locally owned; standards sync does not install, overwrite, or publish a plugin. Existing consumers need no manifest changes. The starter catalog is empty until maintainers document actual library capabilities.

For C# libraries, the [optional .NET generator](docs/dotnet-library-skill-generator.md) discovers packages and compiles consumer integration examples. Add `--dotnet-generator` to a library bootstrap to install it.

## Manifest contract and ownership

Both `.yaml` manifests use **JSON-form YAML (the JSON subset of YAML 1.2)**: quoted keys and strings, arrays and objects, no comments, anchors, custom tags, or block-style YAML. This deliberate subset allows unambiguous parsing with Python's standard library. Unsupported syntax, duplicate keys, unknown keys/identifiers, and version mismatches fail with an error.

The source catalog lists schema/release versions, available identifiers and paths, templates, synchronized scopes, and consumer-owned paths. The consumer request includes `schema_version`, `release`, `standards`, `workflows`, `skills`, and `synchronized`. All three selection arrays are required; empty arrays are valid. Unknown content is an error.

Synchronized paths are relative to `.agent/`: `standards/`, `workflows/`, `skills/`, `VERSION`, and `sync-state.json`. The consumer must explicitly declare every scope needed by its selection and dependency closure, including both metadata files. The tool refuses any other write scope. It never copies adapters or changes `.agent/manifest.yaml`.

Locally owned files include `AGENTS.md`, `CLAUDE.md`, `DEVELOPING.md`, `.github/`, `.agent/manifest.yaml`, `.agent/.gitattributes`, and application architecture and constraints. All files outside the declared shared paths remain untouched. Do not edit shared snapshot files; propose changes upstream or document local constraints in local instructions.

Synchronization compares bytes, writes only differences, and emits sorted changes without timestamps. It records file hashes in `sync-state.json`. Previously tracked files no longer selected are removed only if their hashes are unchanged. Modified stale files and unknown files in shared directories produce errors and are preserved. Existing selected shared files can be restored from the source by synchronization; inspect or commit local changes first. Symlinks/reparse points and traversal paths are rejected.

Exit codes: **0** success/no drift, **1** drift in `--check`, **2** invalid input or filesystem error. `--check` never writes. Each replacement is atomic, but a whole update is not transactional: do not run concurrent writers. After interruption, restore the consumer's committed snapshot or rerun against the same checkout after resolving reported conflicts. Review the diff before committing.

## Update through a pull request

Newly bootstrapped consumers include a standalone update command. Run from the consumer root with Python 3.11+, Git, and an authenticated [GitHub CLI](https://cli.github.com/):

```text
python tools/update_standards.py
python tools/update_standards.py --check
python tools/update_standards.py --version v0.3.0
```

The default resolves the latest published stable GitHub release, fetches its tagged checkout into a temporary directory, validates the source, updates only the manifest's release field, and synchronizes twice plus a drift check in a staging directory. It preserves existing selections and scopes, then applies the verified snapshot and reports the source commit. It refuses locally modified or missing snapshot files, unknown shared files, unsafe paths, incompatible selections/schemas, and automatic downgrades. Preserve and restore local snapshot edits before updating. `--check` leaves consumer files and modification times unchanged and returns **1** if an update is available, **0** if current; failures return **2**. It still downloads and validates the candidate release.

Existing consumers can copy [tools/update_standards.py](tools/update_standards.py) once into their own `tools/` directory; it has no imports from this repository. Alternatively, run from this standards checkout:

```text
python update.py ../application-repo
python update.py ../application-repo --source ../engineering-standards-release
```

`--source` uses a clean local Git checkout without network access or GitHub CLI. `--repository OWNER/REPO` selects another GitHub source explicitly. The updater is locally owned and does not update itself, adapters, plugins, or application files. It does not commit, push, or open a PR. Review the diff and run application checks before committing. Handled write errors restore files already changed; a process kill or machine failure is not transactional. Restore the prior committed `.agent/` snapshot before retrying an interrupted update, and do not run concurrent writers.

Prepare and review shared changes here first. A consumer update uses a matching reviewed checkout, changes its manifest release/selections, runs sync and `--check`, and updates locally owned adapters only if needed. Open a reviewable PR containing snapshot, manifest, hashes, compatibility notes, and local validation evidence. Do not silently update all consumers.

Rollback restores the prior committed manifest, snapshot, and adapters together, then checks against the prior source checkout. Never retag an existing release.

## Validate and contribute

```text
python tools/validate_repository.py
python -m unittest discover -s tests -v
python tools/sync_standards.py --help
```

The validator checks required structure, release metadata, manifest inventory, standard/workflow/skill sections, explicit authority markers, local Markdown links/anchors, and templates in a virtual consumer layout. It validates inline and reference-definition links outside fenced code; raw URLs, arbitrary HTML, and full Markdown parsing are outside its scope. It also checks backtick references into shared template paths. External URLs are not fetched.

GitHub Actions runs validation and behavioral tests across Windows, Linux, and macOS. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to propose changes and avoid competing sources of authority.

## Undecided policies

TODO entries are decisions to resolve, not requirements to invent. See the individual standards for details.

- TODO: Assign standards owners, CODEOWNERS entries, review expectations, and exception escalation contacts.
- TODO: Select repository branching, merge, and release/signoff policies.
- TODO: Select supported toolchains, dependency update policy, testing thresholds, and documentation review rules.
- TODO: Establish security triage, secret-storage ownership, and applicable compliance requirements.
- TODO: Define product-specific hardware constraints, manufacturing libraries, and fabrication signoff.
