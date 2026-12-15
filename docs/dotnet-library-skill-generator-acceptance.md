# .NET generator acceptance coverage

## Implementation

The [generator](../tools/dotnet-library-skill-generator/generator.py) orchestrates the [MSBuild driver](../tools/dotnet-library-skill-generator/analysis.py), [Roslyn inspector](../tools/dotnet-library-skill-generator/src/Surface.cs), [capability and compatibility rules](../tools/dotnet-library-skill-generator/knowledge.py), and [staging and example validation](../tools/dotnet-library-skill-generator/authoring.py). The [architecture decision and walkthrough](dotnet-library-skill-generator.md) describe the supported commands and installation paths.

The root bootstrap delegates to [repository bootstrap](../tools/bootstrap_repository.py) and the [library profile](../tools/bootstrap_library.py). Opt-in installation copies an explicit list of compiler sources and toolchain inputs. The .cs.source suffix keeps an SDK project at a library's root from picking up the inspector through its default C# glob. The installed command reconstructs and builds the inspector outside the checkout.

The [profile templates](../templates/dotnet-generator), [source manifest](../standards-manifest.yaml), [starter manifest](../templates/repository-bootstrap/.agent/manifest.yaml), [validator](../tools/validate_repository.py) and [maintainer skill](../skills/sb-dotnet-library-skill-generator/SKILL.md) register the extension. The [existing consumer CLI](../tools/consumer_tooling.py) owns portable validation, distribution adapters, Git provenance and deterministic packaging. The [CI matrix](../.github/workflows/validate.yml) keeps generic and .NET validation independent.

## Acceptance scenarios

| Criteria | Evidence |
| --- | --- |
| A01–A02 | Root and add-on profile tests exercise check/apply, repeated bootstrap and preflight. A plain bootstrap also runs with an empty executable search path. [Bootstrap tests](../tests/test_bootstrap_repository.py), [consumer tooling tests](../tests/test_consumer_tooling.py). |
| A03–A08 | The fixture has independently versioned text and hosting packages, a source generator, application, runtime tests and two text-library frameworks. Checks cover overload IDs, generics, visibility, framework-conditional members, generated constants, registration calls and inherited XML docs. [Fixture](../tools/dotnet-library-skill-generator/tests/Fixtures), [Roslyn unit test](../tools/dotnet-library-skill-generator/tests/Unit/SurfaceTests.cs), [lifecycle test](../tools/dotnet-library-skill-generator/tests/lifecycle.py). |
| A09–A11 | The lifecycle asserts exact schema keys, package identities and sorted unique symbol IDs. Generic validation checks bad symbols and version mismatches, and the inspector parses evaluated NuGet versions. [Lifecycle test](../tools/dotnet-library-skill-generator/tests/lifecycle.py), [inventory tests](../tests/test_consumer_tooling.py). |
| A12–A14 | Generated configuration, service registration and text integration routes cite compiled APIs. Annotated samples and XML examples compile against locally packed packages in isolated projects. Fixture runtime tests separately exercise options configuration and singleton resolution. [Fixture behavior tests](../tools/dotnet-library-skill-generator/tests/Fixtures/Tests/BehaviorTests.cs). |
| A15–A19 | Rename a net10.0-only API, compare the framework-specific removal and affected recipes, then change an implementation without changing its signature. Verify drift, equivalent rebuild output and preserved timestamps for unaffected pages. [Lifecycle test](../tools/dotnet-library-skill-generator/tests/lifecycle.py). |
| A20–A23 | Manual page edits block application, invalid C# blocks analysis, check mode preserves authoring files, and a changed API makes the committed baseline stale. Corrupt baseline and failed-write rollback have separate tests. [Ownership tests](../tests/test_dotnet_generator.py), [lifecycle test](../tools/dotnet-library-skill-generator/tests/lifecycle.py). |
| A24–A27 | Build Codex, Claude, Copilot and combined archives. Compare repeated combined archive bytes, inspect inventory and evidence in provenance, move the source away and open the extracted recipes. Validate immutable plugin identity using the preceding release's provenance. [Lifecycle test](../tools/dotnet-library-skill-generator/tests/lifecycle.py), [generic checksum tests](../tests/test_consumer_tooling.py). |
| A28–A32 | Existing synchronization and packaging suites remain active. Tests cover traversal, case collisions, concurrent edits, rollback, native discovery, spaces in paths and rebuild equivalence. [Coordinator tests](../tests/test_dotnet_generator.py), [native acceptance](../tests/test_native_plugins.py). |
| A33–A35 | The installed skill routes agents to central package versions, resolved target assets, source references and exact version evidence. Deterministic validation has no model dependency. CI declares Windows, Linux and macOS jobs. Agent adherence is a separate [paired evaluation](../tools/dotnet-library-skill-generator/tests/evaluation/README.md). |

## Reproduction

### Verification on 2026-12-14

| Check | Observed result |
| --- | --- |
| Repository validator and Python 3.12 suite on Windows ARM64 | Validator passed. The suite ran 85 tests with five opt-in native cases skipped. The junction and local Git clone fixtures ran outside the Windows sandbox. |
| Pinned .NET 10.0.405 restore, build and tests | Windows ARM64 and Linux ARM64 completed the generator unit and package lifecycle checks. Builds reported zero warnings and errors. Both fixture runtime tests passed. |
| Opt-in native checks on Windows | All five passed on the generated fixture. Codex discovered the local marketplace. Claude Code and Copilot discovered the skill in individual and combined bundles using disposable configurations. |
| Additional checks | The inspector rejected an invalid NuGet version with exit 2. The paired evaluation scorer passed a synthetic control. Actual model effectiveness trials and hosted macOS CI execution were unobserved. |

The release demonstration produced fixture-consumer 0.1.0 for Fixture.Text 1.2.3 and Fixture.Hosting 2.4.1, then fixture-consumer 0.2.0 for Fixture.Text 2.0.0 and Fixture.Hosting 3.0.0. Each combined bundle contained four capability routes and all three native marketplace layouts. Five example/framework combinations compiled. The change report linked removal of `Formatter.Modern(string)` on net10.0 to its text integration recipe. Both archive checksum manifests and all 21 provenance file hashes per archive were verified.

### Commands

From the repository root:

```shell
python tools/validate_repository.py
python -m unittest discover -s tests -v
```

From tools/dotnet-library-skill-generator:

```shell
dotnet restore DotNetLibrarySkillGenerator.slnx --locked-mode
dotnet build DotNetLibrarySkillGenerator.slnx --no-restore
dotnet test DotNetLibrarySkillGenerator.slnx --no-build
dotnet test tests/Fixtures/Tests/Fixture.Tests.csproj -p:RestoreLockedMode=true
```

Set GENERATOR_DEMO_OUTPUT to a new directory to retain both combined archives, their checksum manifests, and the API-change and release-validation reports. Native tests use separate opt-in flags documented in the walkthrough. A successful native installation establishes that the host recognizes the skill. Measuring how an agent uses it requires actual paired trials.

## Boundaries

The inspector requires a successful C# build and accessible target reference assemblies. Strict packaging checks one managed compile assembly per selected package and framework directory. Packages with custom compile-asset mappings or additional assemblies can require adapter work. XML inheritance resolution uses available local member documentation. API diffs and observed registration calls cannot establish all runtime behavior, configuration effects or behavioral compatibility.

The generator makes per-file replacements after staging and preflight. Handled write failures restore the earlier content. Recover from a process kill or disk failure using the committed library baseline. The optional released-provenance check compares with the explicit prior artifact, and the library's publishing process owns registry-wide immutability.
