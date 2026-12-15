# Changelog

Guidance releases follow the [versioning policy](README.md#versioning): patches clarify without intended behavior changes, minor releases add compatible guidance or requirements, and major releases change or remove requirements that can require consumer updates.

## Unreleased

- Add the opt-in .NET library generator profile, maintainer skill, per-framework compiled API evidence, recipe validation and incremental consumer baseline. This is a backward-compatible minor addition. Existing library catalogs, packaging commands, synchronization scopes and plugin versions retain their contracts.

- Require GitHub-hosted applications with .NET and controller code to build and run distinct .NET and controller test checks on every push and pull request, protect `main` with pull-request and passing-check requirements, and configure Dependabot pull requests for NuGet, npm, and GitHub Actions updates.

## 0.3.0 - 2026-10-22

- Add the standalone `tools/update_standards.py` consumer command and root `update.py` entry point. Resolve the latest published stable GitHub release by default, or choose a specific release with `--version` or a clean offline checkout with `--source`. Online updates require Git and an authenticated GitHub CLI; the Python implementation uses only the standard library and supports Python 3.11+.
- Validate the source and synchronize twice plus a drift check in a staging directory before changing consumer files. Update the manifest release and managed snapshot while preserving selections and scopes, report the source commit, and reject locally edited/missing snapshot files, unknown shared files, unsafe paths, incompatible inputs, and automatic downgrades.
- Support `--check` without changing consumer files or modification times: exit `1` when an update is available, `0` when current, and `2` on errors. Restore files already changed on handled write failures; process termination or machine failure still requires restoring the prior committed snapshot before retrying.
- Install the helper through the common bootstrap for both repository and library types, extend bootstrap/validator coverage, and document initial adoption and updates. Add disposable-release tests for latest-release discovery, selection/ownership preservation, standalone execution, read-only checks, repeat runs, rollback, and failure/path boundaries.
- Set source and bootstrap release metadata to 0.3.0. The manifest schema remains `1` and synchronized scopes are unchanged. Existing consumers keep their pins until explicitly updated and can copy the helper once or run the root command from a 0.3.0 checkout. Adapters, tools, and plugin versions remain locally owned; synchronization does not install or refresh the helper or plugins, and the updater does not commit, push, or publish. See the [upgrade notes](README.md#upgrading-from-020-to-030).

## 0.2.0 - 2026-10-21

- Expand Python guidance with practical style, typing, API/data contracts, mutable-state isolation, errors/cleanup, I/O, packaging, concurrency, and validation. Add a portable engineering skill and thin path adapter to the catalog, bootstrap, and validator inventory. Existing Python selections receive the expanded standard and linked skill through dependency closure on reviewed synchronization. Existing consumers can review/merge the locally owned path adapter separately. Runtime versions, tools, and frameworks remain local choices.
- Add a C++ standard, portable engineering skill, and thin path adapter covering ownership/lifetimes, RAII, type/interface design, copy/move behavior, headers, errors, concurrency, and validation. Include them in new bootstrap selections and route C++ firmware from the embedded standard. Reviewed synchronization can include the new content through direct selection or embedded dependency closure. Existing consumers can review/merge the locally owned path adapter separately. Toolchain/language, build system, formatting, exception/RTTI, allocation, and ABI choices remain local.
- Add a C# conventions standard with practical naming/style defaults, API and nullable contracts, dependency boundaries, async/concurrency guidance, error handling, collections, and value semantics. Route the .NET standard, skill, and path adapter to it and include it in new bootstrap selections. Existing .NET selections receive it through dependency closure on a reviewed synchronization update. Formatting details, analyzer packages, and architecture remain local choices.
- Add a generic GitHub repository setup workflow covering branch/review rules, merge defaults, Actions, security reporting, and release environments. Include the workflow in new bootstrap selections and repository-maintenance routing; document configuration choices and verification steps. Dependency closure can add the linked workflow to existing repository-maintenance selections on a reviewed synchronization update.
- Require every commit message to include a concise title and a nonempty summary body explaining what changed and why, with relevant validation or compatibility details; route feature development through the Git standard.
- Add Claude Code and GitHub Copilot plugin build targets plus a combined bundle, deriving native manifests and marketplaces from one shared skill/metadata source; retain the default Codex command and archive name, record target agents in provenance, and generate combined CI previews. Existing library owners can review/copy the standalone runtime and template updates without changing snapshot manifests or release pins.
- Add opt-in native CLI acceptance tests for individual and combined plugins using disposable configuration/cache directories; verify strict Claude validation, marketplace registration, installation, enabled status, skill discovery, and uninstall. Include native attribution and marketplace descriptions to pass Claude's strict checks without warnings; verify with Claude Code 2.1.302 and Copilot CLI 1.0.102 on Windows.
- Add root `bootstrap.py` with a common repository setup and a library type that composes the common setup with consumer tooling; preflight the complete plan before writing and support read-only checks and identical reruns.
- Share snapshot rendering with synchronization and preserve snapshot bytes through a locally owned bootstrap `.agent/.gitattributes` file.
- Add an optional library-consumer bootstrap profile with locally owned discovery catalogs, integration recipe guidance, portable plugin/skill metadata, and a preview CI workflow.
- Add Python standard-library tooling for conflict-safe bootstrap, catalog and bundled-link validation, optional API inventory checks, and deterministic ZIPs with Git provenance and checksums.
- Cover bootstrap ownership, idempotence, malformed input, unsafe paths, bundle relocation, inventory compatibility, and release/preview boundaries with disposable-library tests.
- Set source and bootstrap release metadata to 0.2.0. Snapshot scopes and schema version `1` remain unchanged. Existing consumers retain their pins until a reviewed update changes the manifest release and synchronizes against the matching source checkout. Review expanded dependency closure and merge locally owned adapters/tooling separately; plugin versions are independent and no plugin rebuild or publication is automatic. See the [upgrade notes](README.md#upgrading-from-010-to-020).

This entry prepares release metadata; it does not assert that a release tag has been published.

## 0.1.0 - 2026-09-21

- Initialize shared standards, repeatable workflows, and portable skills.
- Add thin Codex/vendor-neutral, Claude Code, and GitHub Copilot templates.
- Add pinned local snapshot synchronization with drift checks and ownership boundaries.
- Add repository validation, behavioral tests, and cross-platform CI.
- Leave organization and product policy choices as explicit TODOs.
- Preserve the existing MIT license.

This entry initializes release metadata; it does not assert that a release tag has been published.
