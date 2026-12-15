# .NET library consumer generator

Run `python tools/dotnet-library-skill-generator/generator.py --help` from an opted-in library. Python 3.11+ coordinates the SDK 10.0.405 compiler inspector and the library's existing consumer tooling. The source pin builds in a temporary directory. Install any additional SDK and targeting packs required by the library.

```shell
python tools/dotnet-library-skill-generator/generator.py discover --allow-build
python tools/dotnet-library-skill-generator/generator.py generate --allow-build --allow-restore --dry-run
python tools/dotnet-library-skill-generator/generator.py generate --allow-build --apply
python tools/dotnet-library-skill-generator/generator.py validate --allow-build --strict
python tools/consumer_tooling.py bundle . --inventory tools/consumer-generation/inventory.json --agent all --output ../consumer-preview --allow-dirty-preview
```

Run in a trusted checkout. MSBuild, restore, packing and source generators can execute project code. Restore may contact configured feeds. Inputs are local and the generator never invokes an LLM. Builds use normal library bin/obj directories. The temporary package feed, inspector and example projects are removed after each invocation. Exit 0 signals success, 1 signals drift in a check, 2 signals invalid analysis or an ownership conflict, and 130 signals cancellation.

Use `update --dry-run` to review changes, then `update --apply` to accept a baseline. `diff --baseline ../previous-checkout` compares framework-specific contracts and lists affected recipes. `rebuild` reconstructs the analysis. Run `validate --strict` on the committed release candidate before passing the inventory to the generic release bundler. The library owns its plugin version in its existing plugin.json.

Configure `tools/consumer-generation/config.json` using project-path include/exclude globs, configuration, optional solution, frameworks, package ID to version overrides, rules (topic to search phrases), curated_pages (repository-relative paths) and reviews (capability ID to reviewed evidence fingerprint). Use `--project`, `--framework` and `--package-version ID=VERSION` for explicit selection. Make persistent release choices in the config.

A reviewed synthesis proposal lives in `tools/consumer-generation/proposals.json`. Provide `schema_version: 1` and a `capabilities` array. Each element contains a complete generic catalog `route` and `markdown` string. Use real symbol IDs, a unique ID, and a page at recipes/ID.md. Keep the proposal as a reproducible input. A required example starts with an HTML comment such as `<!-- dotnet-example {"packages":["Example.Core"],"frameworks":["net10.0"]} -->` followed immediately by a fenced csharp block containing one complete C# library compilation unit. Use ordinary fences for illustrative fragments. Pack and compile checks execute no example code.

Generated recipes and evidence are checked against baseline hashes. Add a full recipe path to curated_pages to assume ownership. Review the reported fingerprint before accepting new evidence for a curated recipe. Keep local notes outside the generator markers in packages.md and recipes/README.md. Fix or restore conflicts before applying. Interruption during a multi-file replacement can require restoring affected files and the baseline together from Git. Remove a stale apply.lock only after confirming no writer is active.

The target SDK must support MSBuild property/item queries and getResultOutputFile. The inspector uses its own pinned SDK. Incremental commands reuse approved extraction results using input/output stamps under the library project's obj directory. Rebuild and strict validation bypass the stamps. Strict validation compares packed compile assets with the project contract and verifies tracked inputs. Pass the previous published provenance file with `validate --strict --released-provenance PATH` to check immutable plugin versions before release.
