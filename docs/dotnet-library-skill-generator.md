# Generate a .NET library consumer skill

## Architecture decision

The optional profile adds a local MSBuild driver, a .NET 10 Roslyn inspector, capability discovery rules and a staged generation plan. The driver uses the library's SDK to evaluate actual projects and build each framework. The inspector runs under its own pinned SDK and reads the resulting metadata using the build's reference assemblies. This approach includes compiler and source-generator output that can differ from the source visible in a design-time workspace. It requires a successful build.

The Python coordinator uses the public CLI of the locally owned [consumer tooling](library-consumer-tooling.md) for staged validation. Library bootstrap uses its existing renderer and single additions preflight. The catalog, consumer skill, marketplace manifests, version authority, portable references, provenance and ZIP formats retain their existing owners. No additional synchronization scope is required. The [maintainer skill](../skills/sb-dotnet-library-skill-generator/SKILL.md) is separate from the integration skill shipped to developers.

## Install and generate

Start with a trusted multi-project C# library in a Git checkout with a commit. Install Python 3.11+, Git, the SDK named by the library's global.json and the inspector SDK 10.0.405. Install applicable target packs and workloads. Inspect project imports, generators, restore sources and release versioning before authorizing execution. Use an isolated checkout for third-party projects, without deployment credentials. Configure private feeds through the library's normal credential provider.

From the standards checkout:

```shell
python bootstrap.py ../example-library --type library --name example-library --display-name "Example Library" --repository https://github.com/example/example-library --dotnet-generator
cd ../example-library
python tools/dotnet-library-skill-generator/generator.py discover --allow-build
python tools/dotnet-library-skill-generator/generator.py extract --allow-build --allow-restore --json
python tools/dotnet-library-skill-generator/generator.py generate --allow-build --dry-run
python tools/dotnet-library-skill-generator/generator.py generate --allow-build --apply
python tools/consumer_tooling.py validate . --inventory tools/consumer-generation/inventory.json
python tools/consumer_tooling.py bundle . --agent all --inventory tools/consumer-generation/inventory.json --output ../consumer-preview --allow-dirty-preview
```

Review the source inputs, catalog, recipes, API evidence and baseline together. Commit reviewed files through the library's normal process. Extract the preview outside the checkout and open the skill in its plugin directory. Bundle preview with `--agent codex`, `claude` or `copilot` for a single host. Installation and native smoke-test instructions are in the [consumer tooling guide](library-consumer-tooling.md).

## CLI and artifacts

| Command | Result |
| --- | --- |
| discover | Evaluated package identities, versions, frameworks, selected and skipped projects, and evidence paths. |
| extract | Schema-1 inventory and detailed framework contracts on stdout. |
| generate | Stage a catalog, package index, recipes and ownership baseline. |
| update | Compare against the accepted baseline, review affected pages and apply changed files. |
| diff | Compare package/framework/symbol contracts with the baseline and list affected routes. |
| validate | Reanalyze and run generic structural validation. Return 1 when accepted output is stale. |
| rebuild | Reconstruct the generated knowledge from source. Compare with the accepted output using --check. |

Select a local root with `--repo`. Use `--solution` for .sln or .slnx, repeatable `--project` for exact repository-relative project paths, `--include` and `--exclude` for glob filters, and `--framework` to limit a development analysis. Default discovery considers all eligible projects. Tests, sample directories, executables and projects with IsPackable=false supply evidence but do not become package entries. Use exclusions for repository-specific internal libraries.

The effective Release configuration can be changed with `--configuration`. Persist release filters and version overrides in `tools/consumer-generation/config.json`. Package IDs and versions come from evaluated MSBuild properties. Supply `--package-version ID=VERSION` for independently calculated release versions. Strict verification also compares the actual packed NuGet identities. A Git ref identifies source and is independent of package and plugin versions.

Use `--allow-build` to authorize trusted evaluation, builds and packing. `--allow-restore` enables target restore using configured feeds. Without it, prepare the target's restore assets first. The inspector references the compiler and NuGet assemblies supplied by its pinned SDK. `--verbose` prints local operation names. `--json` emits compact machine-readable output. Cancel with Ctrl+C. Default generation and `--dry-run` propose changes. `--check` returns 1 for drift. `--apply` writes validated changes for generate, update and rebuild. Invalid input, analysis failure or conflict returns 2.

| Location in library | Content |
| --- | --- |
| docs/consumers/catalog.json | Existing strict capability routing contract. |
| docs/consumers/api/api-details.json | Per-package and framework signatures, relationships, attributes, XML docs and compilation inputs. |
| docs/consumers/recipes/ | Task-oriented routes, typed integration examples and review evidence. |
| tools/consumer-generation/inventory.json | Generic schema-1 union of symbol IDs. The existing bundler injects it at references/api/inventory.json. |
| tools/consumer-generation/capabilities.json | Discovery classification, evidence, fingerprints and route relationships. |
| tools/consumer-generation/baseline.json | Accepted input and ownership hashes, analysis schema, generator identity, toolchain and analyzed source revision. |
| plugins/NAME-consumer/plugin.json | Sole consumer plugin version authority. |

MSBuild can update library bin/obj and its normal restore caches in read-only analysis. Inspector builds, staging, feeds and example projects use temporary directories. Custom MSBuild targets execute under the invoking user's permissions. Keep machine-local paths, private test data and secrets out of public XML documentation or synthesized recipes. Review the portable contents before releasing them.

## Discovery, recipes and curation

The Roslyn inspector walks accessible compiled symbols per target framework, using compiler documentation IDs for overloads, generics and nested types. Source paths identify the project-level evidence. XML documentation preserves elements and references, with local inheritdoc expansion when a matching contract is available. Unresolved references remain visible. Compiled signatures establish availability. A test source path identifies review evidence and does not establish that a test passed.

Rules group APIs by integration topic and fall back to namespaces. Add project-specific rules under `rules` in the generator config, mapping topic names to terms found in signatures, attributes, base types or docs. Review candidates against README files, tests, samples, registration and actual implementation. Capture service lifetime, runtime configuration, external dependencies and error behavior only when supported. Retain existing curated IDs when extending the library.

Structured synthesis is optional. In `tools/consumer-generation/proposals.json`, provide an object with `schema_version` equal to 1 and a `capabilities` array. Each proposal has a complete existing-catalog `route` and a consumer `markdown` string. The route includes id, packages, symbols, search_terms and page. Use a portable recipes/ID.md page. Validate with `generate --check`, review the proposal, then use `--apply`. Keep accepted proposals in Git so CI can reproduce the result without a model.

The [installed maintainer guide](../tools/dotnet-library-skill-generator/README.md) defines the compilation marker. Mark complete C# library compilation units with their actual packages and frameworks. Ordinary C# fences are illustrative. The release path packs local packages into a fresh feed, restores examples into a fresh package folder and compiles them separately. It never runs example entry points or contacts application services. Run the library's own runtime tests separately. Unsupported deployment or runtime prerequisites should be stated explicitly in the recipe.

## Incremental updates and compatibility

An annotated sample or test can supply a complete integration snippet. Place a `// consumer-example` line followed on the same line by JSON containing `package`, `symbol` and `frameworks` before the compilation unit. End the block with `// end-consumer-example`. See the [fixture sample](../tools/dotnet-library-skill-generator/tests/Fixtures/Samples/Program.cs). The generator prefers these scoped examples, then XML examples, then compiler-derived usage. It also records direct, semantically resolved hosting and registration calls. A recorded call can occur conditionally.

Proposals may also supply an `evidence` array. Each item identifies a package, framework and symbol from the route. Add `call` with a compiler documentation ID to verify a registration inside that symbol. Unknown associations fail preflight. Claims about runtime behavior still require maintainer review.

After editing library code or docs, run:

```shell
python tools/dotnet-library-skill-generator/generator.py diff --allow-build --json
python tools/dotnet-library-skill-generator/generator.py update --allow-build --check
python tools/dotnet-library-skill-generator/generator.py update --allow-build --apply
python tools/dotnet-library-skill-generator/generator.py rebuild --allow-build --check
```

Comparisons use package, framework and documentation ID. Changes in modifiers, names, default values, nullability, generic constraints, type relationships, constants, attributes, documented behavior and dependencies appear in the compatibility report. A changed overload may appear as removal plus addition. Treat classifications as review guidance. Successful compilation cannot establish behavioral compatibility. `--baseline ../previous-checkout` compares against an earlier accepted baseline and its detailed API model. The version recommendation is advisory. Select a new plugin version explicitly for changed release content.

Unchanged files retain their bytes and modification times. Hashes distinguish generated recipes, locally owned pages and managed sections in packages.md and the recipe index. Declare a generated page under `curated_pages` to assume full ownership, then review the reported evidence fingerprint on source changes. Record a review under `reviews` keyed by capability ID. Preserve evidence for that approval in Git review. Resolve invalid symbol references by updating their curated routes. Changes to a proposal or its claimed behavior need human review even when all symbols exist.

## CI, release and recovery

Incremental MSBuild handles the project dependency graph. The generator can reuse accepted Roslyn symbols when an untracked stamp under the project's obj directory matches the assembly, XML, SDK, inspector, source, defines and reference hashes. Only symbols matching the stamp's output hash qualify. Removing stamps causes reanalysis. Rebuild and strict validation force MSBuild recompilation and fresh inspection. Strict validation additionally compares the public surface of the packed ref or lib assembly with the approved contract for each framework. Additional compile assemblies in one framework directory require explicit inspection support.

The opted-in workflow covers every push and pull request. It checks freshness, compiles required examples and runs the generic validator. For a pull request it compares the previous base checkout and uploads reports with the combined review archive. Provide repository-specific workload setup, authorized read-only feed access and version-calculation inputs if the library requires them.

In the existing library release job, select the final plugin version and library ref through normal review, commit the baseline, and verify both commands below on the intended clean checkout. Use a new output directory outside it. Reserve and publish an immutable plugin version through the library's existing release process.

```shell
python tools/dotnet-library-skill-generator/generator.py validate --allow-build --allow-restore --strict
python tools/consumer_tooling.py bundle . --agent all --inventory tools/consumer-generation/inventory.json --output ../new-release-output
```

The clean Git/ref/tracked-input and provenance checks belong to the generic bundler. The extension checks inventory freshness separately. A changed digest after source-only commits triggers analysis, while a commit of generated files alone can retain the analyzed source revision. Final bundle provenance always comes from the release checkout.

When a prior release exists, pass its downloaded `provenance.json` with `validate --strict --released-provenance PATH`. Reusing its plugin version requires identical release provenance. Use the registry's immutable-version protection for publication and supply the matching prior release record in your release job. The generator does not query or write registries.

For an existing customized library, render the add-on with `tools/bootstrap_library.py` in a disposable directory using the library's existing identity and `--dotnet-generator`. Copy the pinned generator directory and config, then merge the workflow, consumer skill and starter guide changes into local files. Review with `generate --dry-run`. Use the same procedure when upgrading the generator pin. Standards synchronization owns only the shared snapshot.

If validation fails, inspect diagnostics and restore the target with its declared SDK, configuration and feeds. Verify XML docs, actual package versions and target-specific references. A missing symbol or mismatched package blocks the staged generic validator. For an ownership conflict, compare the current file, Git baseline and proposal. Writes use per-file replacement with rollback on handled failures. After process or machine failure, inspect the reported paths, restore the matched files and baseline together from Git, confirm there is no active writer before removing a stale apply.lock, then rerun check. Keep release signing, service execution, publication and installation in their existing authorized workflows.

## Maintaining the generator

The [acceptance report](dotnet-library-skill-generator-acceptance.md) maps A01–A35 to checks and records the initial platform and native-host results.

Run the generic validator and Python suite from the repository root. From tools/dotnet-library-skill-generator run the following using its global.json:

```shell
dotnet restore DotNetLibrarySkillGenerator.slnx --locked-mode
dotnet build DotNetLibrarySkillGenerator.slnx --no-restore
dotnet test DotNetLibrarySkillGenerator.slnx --no-build
```

The integration test bootstraps the synthetic multi-package fixture in a temporary directory with spaces, applies and compares generated output, compiles against local packages, checks each host archive, changes source and exercises conflict recovery. The optional [effectiveness evaluation](../tools/dotnet-library-skill-generator/tests/evaluation/README.md) measures actual agent task outcomes separately from installation and deterministic tests.

Set `GENERATOR_DEMO_OUTPUT` to a new directory before the integration test to retain the original and updated combined archives, checksums, provenance, validation report and compatibility report. For native fixture verification, set both `ENGINEERING_NATIVE_PLUGIN_TESTS=1` and `ENGINEERING_NATIVE_DOTNET_FIXTURE=1`, then run `python -m unittest discover -s tests -p test_native_plugins.py -v` from the repository root. Hosts use disposable configuration directories. Installation is distinct from agent effectiveness.
