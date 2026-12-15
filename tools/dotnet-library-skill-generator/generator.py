#!/usr/bin/env python3
"""Generate and verify consumer guidance from a trusted local C# library."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

sys.dont_write_bytecode = True
from analysis import (BASELINE, CATALOG, DETAILS, HERE, INVENTORY, STATE, VERSION, check_output_path, checked, digest, discover,
                      encoded, engine_files, extract, inventory, read_json, run)
from authoring import apply, authoring_files, check_examples, contents, portable_hash, safe_output, section, stage_files
from knowledge import candidates, compatibility, recipe


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices="discover extract generate update diff validate rebuild".split())
    parser.add_argument("--repo", default=".", type=Path)
    parser.add_argument("--solution")
    for key in ("project", "include", "exclude", "framework", "package-version"):
        parser.add_argument("--" + key, action="append", default=[])
    parser.add_argument("--configuration")
    parser.add_argument("--library-ref")
    parser.add_argument("--baseline", type=Path, help="Previous approved repository or its baseline.json")
    parser.add_argument("--released-provenance", type=Path, help="Check immutable plugin content against a published bundle")
    parser.add_argument("--allow-build", action="store_true", required=True, help="Authorize trusted local MSBuild execution")
    parser.add_argument("--allow-restore", action="store_true", help="Allow target restore using its configured feeds")
    parser.add_argument("--compile-examples", action="store_true")
    parser.add_argument("--strict", action="store_true", help="Re-extract, compile packed examples and verify approved baseline")
    mode = parser.add_mutually_exclusive_group()
    for flag in ("check", "apply", "dry-run"):
        mode.add_argument("--" + flag, action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def baseline(root):
    path = checked(root, BASELINE)
    if not path.exists():
        return {}
    state = read_json(path)
    if state.get("schema_version") != 1 or state.get("integrity") != digest(encoded(
            {k: v for k, v in state.items() if k != "integrity"})):
        raise ValueError("Invalid generation baseline. Restore its reviewed version from Git.")
    return state


def compare_root(path):
    if path.is_file():
        if path.name != "baseline.json" or path.parent.name != "consumer-generation" or path.parent.parent.name != "tools":
            raise ValueError("--baseline must identify an accepted library checkout or its tools/consumer-generation/baseline.json")
        return path.parents[2]
    return path


def previous_details(root, state):
    if not state:
        return {}
    data = contents(root, DETAILS)
    if portable_hash(data) != state["files"][DETAILS]:
        raise ValueError("Detailed API evidence differs from the approved baseline")
    return json.loads(data)


def load_config(root, args):
    path = checked(root, STATE + "/config.json")
    config = read_json(path) if path.exists() else {}
    unknown = config.keys() - {"schema_version", "include", "exclude", "versions", "frameworks", "configuration", "solution",
                               "rules", "curated_pages", "reviews"}
    if unknown or config.get("schema_version", 1) != 1:
        raise ValueError(f"Unsupported generator configuration: {sorted(unknown)}")
    for key in ("include", "exclude", "frameworks", "curated_pages"):
        if not isinstance(config.get(key, []), list) or not all(isinstance(v, str) and v for v in config.get(key, [])):
            raise ValueError(f"config.{key} requires an array of nonempty strings")
    for key in ("versions", "reviews"):
        if not isinstance(config.get(key, {}), dict) or not all(isinstance(v, str) for v in config.get(key, {}).values()):
            raise ValueError(f"config.{key} requires a string mapping")
    rules = config.get("rules", {})
    if not isinstance(rules, dict) or any(not isinstance(v, list) or not v or
                                           not all(isinstance(term, str) and term for term in v) for v in rules.values()):
        raise ValueError("config.rules maps integration topics to arrays of nonempty search phrases")
    for name in config.get("curated_pages", []):
        if not name.startswith("docs/consumers/") or not name.endswith(".md"):
            raise ValueError(f"Invalid curated page: {name}")
        checked(root, name)
    for key in ("include", "exclude"):
        setattr(args, key, getattr(args, key) or config.get(key, []))
    args.framework = args.framework or config.get("frameworks", [])
    args.solution = args.solution or config.get("solution")
    args.configuration = args.configuration or config.get("configuration", "Release")
    args.versions = dict(config.get("versions", {}))
    for override in args.package_version:
        owner, sep, version = override.partition("=")
        if not sep or not owner or not version:
            raise ValueError("Expected --package-version ID=VERSION")
        args.versions[owner] = version
    for value in [args.configuration, *args.framework, *args.versions.values()]:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+ -]*", value):
            raise ValueError(f"Invalid MSBuild property value: {value!r}")
    return config


def plan(root, args, config, discovery, details, state, originals):
    catalog = json.loads(originals[CATALOG])
    original_catalog = json.loads(originals[CATALOG])
    if args.library_ref:
        catalog["library"]["ref"] = args.library_ref
    if state and catalog["library"]["repository"] != state["repository"]:
        raise ValueError("Approved baseline belongs to a different library")
    generic = inventory(details)
    catalog["packages"] = [{k: p[k] for k in ("id", "version")} for p in generic["packages"]]
    groups = candidates(root, details, discovery, config)
    prior_routes = state.get("generated_routes", {})
    routes = {}
    for route in catalog["capabilities"]:
        key = route["id"]
        if key in routes:
            raise ValueError(f"Duplicate catalog capability {key}")
        routes[key] = route
    missing_routes = prior_routes.keys() - routes.keys()
    # Explicit removal of a generated route is a conflict until ownership is surrendered.
    if missing_routes & groups.keys():
        raise ValueError("Locally removed generated routes: " + ", ".join(sorted(missing_routes & groups.keys())))
    curated = {key for key in routes if key not in prior_routes or routes[key] != prior_routes[key]}
    proposed = {}
    proposal_file = checked(root, STATE + "/proposals.json")
    if proposal_file.exists():
        proposal = read_json(proposal_file)
        if set(proposal) != {"schema_version", "capabilities"} or proposal["schema_version"] != 1:
            raise ValueError("Unsupported proposal schema")
        for update in proposal["capabilities"]:
            if set(update) not in ({"route", "markdown"}, {"route", "markdown", "evidence"}) or not isinstance(update["markdown"], str):
                raise ValueError("Proposals require a complete route and recipe Markdown")
            route = update["route"]
            key = route["id"]
            if route["page"] != f"recipes/{key}.md":
                raise ValueError(f"Proposal {key} requires its own recipes/ID.md page")
            if key in proposed:
                raise ValueError(f"Duplicate proposal {key}")
            for claim in update.get("evidence", []):
                if set(claim) not in ({"package", "framework", "symbol"}, {"package", "framework", "symbol", "call"}):
                    raise ValueError(f"Malformed evidence in proposal {key}")
                if claim["package"] not in route["packages"] or claim["symbol"] not in route["symbols"]:
                    raise ValueError(f"Evidence outside route {key}: {claim}")
                matches = [s for p in details["packages"] if p["id"] == claim["package"]
                           for s in p["targets"].get(claim["framework"], {}).get("symbols", [])
                           if s["id"] == claim["symbol"]]
                if not matches or ("call" in claim and not any(call["target"] == claim["call"] for call in matches[0]["calls"])):
                    raise ValueError(f"Unverified framework or registration claim in {key}: {claim}")
            proposed[key] = update
    desired = {INVENTORY: encoded(generic), DETAILS: encoded(details)}
    sections = {}
    existing_sections = state.get("sections", {})
    conflicts = []
    generated_routes = {}
    metadata = {}
    curated_pages = set(config.get("curated_pages", []))
    previous_files = state.get("files", {})
    for key, candidate in groups.items():
        if key in curated:
            continue
        if key not in routes and any(set(candidate["route"]["symbols"]) <= set(routes[k]["symbols"]) and
                                     set(candidate["route"]["packages"]) <= set(routes[k]["packages"]) for k in curated):
            continue
        routes[key] = generated_routes[key] = candidate["route"]
        page = "docs/consumers/" + routes[key]["page"]
        if page not in curated_pages:
            desired[page] = recipe(candidate)
    for key in prior_routes.keys() - groups.keys() - curated - proposed.keys():
        routes.pop(key, None)
    for key, update in proposed.items():
        if key in curated and routes[key] != update["route"]:
            conflicts.append("Proposal overlaps curated route " + key)
        routes[key] = generated_routes[key] = update["route"]
        page = "docs/consumers/" + routes[key]["page"]
        safe_output(page)
        if page not in curated_pages:
            desired[page] = (update["markdown"].rstrip() + "\n").encode()
    for key, route in routes.items():
        page = "docs/consumers/" + route["page"]
        related = [c for c in groups.values() if c["package"]["id"] in route["packages"] and
                   set(route["symbols"]) & c["contracts"].keys()]
        fingerprint = digest(encoded(sorted(c["fingerprint"] for c in related)))
        evidence = sorted({p for c in related for p in c["evidence"]})
        old = state.get("relationships", {}).get(key)
        owned = page in desired
        approved = config.get("reviews", {}).get(key) == fingerprint
        if (not owned or key in proposed) and old and old["fingerprint"] != fingerprint and not approved:
            conflicts.append(f"Review {page} after evidence change and set reviews.{key} to {fingerprint}")
        metadata[key] = {"fingerprint": fingerprint, "page": route["page"], "packages": route["packages"],
                         "symbols": route["symbols"], "evidence": evidence,
                         "status": "agent proposal reviewed on application" if key in proposed else
                                   "compiler-backed search classification" if owned else "curated"}
    catalog["capabilities"] = [routes[key] for key in sorted(routes)]
    desired[CATALOG] = encoded(catalog)
    desired[STATE + "/capabilities.json"] = encoded(metadata)
    desired["docs/consumers/api/overview.md"] = (
        "# API availability\n\n[Framework-specific signatures and XML documentation](api-details.json) identify "
        "the contracts compiled for each package version and target framework. The portable inventory is their union.\n").encode()
    package_text = "\n".join(f"- {p['id']} {p['version']} ({', '.join(p['frameworks'])})" for p in details["packages"])
    package_text += ("\n\nResolve PackageReference and Directory.Packages.props for each application project. Inspect "
                     "packages.lock.json and obj/project.assets.json for direct and transitive versions under the actual TFM. "
                     "For a ProjectReference, inspect the checked-out contract. Compare with NuGet.Versioning semantics. "
                     "The listed versions are exact. Tested ranges and known incompatibilities require explicit evidence. "
                     "Treat other versions as unverified and inspect the installed contract before integrating.")
    recipe_text = "\n".join(f"- [{r['id']}]({os.path.relpath(r['page'], 'recipes').replace(os.sep, '/')})"
                            for r in catalog["capabilities"])
    for topic, title in (("dependency-injection", "Service registration"), ("configuration", "Configuration and options")):
        relevant = [c for key, c in groups.items() if c["topic"] == topic and key in routes]
        if not relevant:
            continue
        guide = f"docs/consumers/guides/{topic}.md"
        if guide not in curated_pages:
            lines = [f"# {title}", ""]
            for c in relevant:
                route = routes[c["route"]["id"]]
                package = c["package"]
                lines.append(f"- [{package['id']} {package['version']}](../{route['page']})")
                entrypoints = sorted({s["name"] for versions in c["contracts"].values() for s in versions.values()
                                      if s["isExtension"] or s["kind"] in {"Class", "Interface"}})
                if entrypoints:
                    lines.append("  " + ", ".join(chr(96) + name + chr(96) for name in entrypoints))
            desired[guide] = ("\n".join(lines) + "\n").encode()
        package_text += f"\n\n[{title}](guides/{topic}.md)"
    for page, body in [("packages.md", package_text), ("recipes/README.md", recipe_text)]:
        name = "docs/consumers/" + page
        if name in curated_pages:
            continue
        data, sections[name], prior = section(originals.get(name) or b"", body, name)
        if prior != existing_sections.get(name):
            conflicts.append(f"Modified managed section in {name}")
        desired[name] = data
    for name in previous_files.keys() - desired.keys() - curated_pages:
        safe_output(name)
        if name not in {"docs/consumers/" + r["page"] for r in routes.values()}:
            desired[name] = None
    for name, data in desired.items():
        safe_output(name)
        check_output_path(root, name)
        originals.setdefault(name, contents(root, name))
        actual = portable_hash(originals[name])
        if name == CATALOG or name in sections:
            continue
        if actual != previous_files.get(name) and (actual is not None or name in previous_files):
            conflicts.append(f"Locally modified or unowned file: {name}")
    changed_inputs = state.get("inputs") != discovery["inputs"]
    revision = state.get("source_revision")
    if changed_inputs or not revision:
        revision = discovery["git"].get("commit")
    engine_hashes = {name: portable_hash(data) for name, data in engine_files()}
    engine_hashes.update({p.name: portable_hash(p.read_bytes()) for p in HERE.glob("*.py")})
    new = {"schema_version": 1, "generator_version": VERSION, "repository": catalog["library"]["repository"],
           "library_ref": catalog["library"]["ref"], "source_revision": revision, "inputs": discovery["inputs"],
           "generator_hash": digest(encoded(engine_hashes)),
           "config_hash": digest(encoded(config)), "proposal_hash": portable_hash(contents(root, STATE + "/proposals.json")),
           "acceptance": "staged catalog and packed example validation required before application",
           "configuration": args.configuration, "packages": discovery["packages"], "relationships": metadata,
           "generated_routes": generated_routes, "sections": sections,
           "files": {n: portable_hash(data) for n, data in desired.items() if n != CATALOG and n not in sections and data is not None}}
    new["integrity"] = digest(encoded(new))
    desired[BASELINE] = encoded(new)
    check_output_path(root, BASELINE)
    originals.setdefault(BASELINE, contents(root, BASELINE))
    changes = {n: data for n, data in desired.items() if portable_hash(originals[n]) != portable_hash(data)}
    return changes, conflicts, catalog, metadata, original_catalog


def execute(args):
    root = Path(os.path.abspath(args.repo))
    if root.resolve() != root or not root.is_dir():
        raise ValueError("Repository must be an existing directory without linked ancestors")
    if args.apply and args.command not in {"generate", "update", "rebuild"}:
        raise ValueError("Only generate, update and rebuild accept --apply")
    if args.strict and args.command != "validate" or args.released_provenance and not args.strict:
        raise ValueError("Use --strict and --released-provenance with validate")
    controls = {name: contents(root, name) for name in (BASELINE, STATE + "/config.json", STATE + "/proposals.json")}
    config = load_config(root, args)
    with tempfile.TemporaryDirectory(prefix="dotnet-consumer-") as tmp:
        temp = Path(tmp).resolve()
        discovery = discover(root, args, temp)
        if args.command == "discover":
            return 0, discovery
        state = baseline(root) if args.command != "extract" else {}
        accepted = previous_details(root, state)
        details = extract(root, args, temp, discovery, accepted)
        if args.command == "extract":
            return 0, {"inventory": inventory(details), "details": details}
        originals = authoring_files(root)
        if any(contents(root, name) != data for name, data in controls.items()):
            raise ValueError("Baseline or generation configuration changed during analysis")
        originals.update(controls)
        comparison = compare_root(args.baseline.resolve()) if args.baseline else root
        previous = baseline(comparison) if args.baseline else state
        if args.baseline and not previous:
            raise ValueError("Explicit comparison baseline is missing")
        if args.strict and (not state or any(p["frameworks"] != p["declared_frameworks"] for p in discovery["packages"])):
            raise ValueError("Strict validation requires an approved baseline covering every declared framework")
        changes, conflicts, catalog, relationships, original_catalog = plan(root, args, config, discovery, details, state, originals)
        routes = list({r["id"]: r for r in catalog["capabilities"] + original_catalog["capabilities"]}.values())
        if args.baseline:
            previous_catalog = read_json(checked(comparison, CATALOG))
            if previous_catalog["library"]["repository"] != catalog["library"]["repository"]:
                raise ValueError("Comparison baseline belongs to a different repository")
            routes += [r for r in previous_catalog["capabilities"] if r not in routes]
        diff = compatibility(previous_details(comparison, previous), details, routes) if previous else []
        affected = sorted(k for k in relationships.keys() | previous.get("relationships", {}).keys()
                          if relationships.get(k) != previous.get("relationships", {}).get(k))
        report = {"changes": {n: "removed" if d is None else "added" if originals[n] is None else "updated"
                              for n, d in changes.items()}, "conflicts": conflicts, "compatibility": diff,
                  "affected_capabilities": affected, "catalog_changed": CATALOG in changes,
                  "plugin_version_recommendation": "major" if any("breaking" in c["impact"] for c in diff) else
                        "minor" if any(c["impact"] == "addition" for c in diff) or not state else
                        "patch" if changes else "none"}
        if conflicts:
            return 2, report
        stage = temp / "staged"
        staged = {**originals, **changes}
        staged[INVENTORY] = encoded(inventory(details))
        stage_files(stage, staged)
        try:
            run([sys.executable, str(checked(root, "tools/consumer_tooling.py")), "validate", str(stage),
                 "--inventory", str(stage / INVENTORY)], root)
            if args.apply:
                args.compile_examples = True
            report["examples"] = check_examples(stage, details, root, args, temp)
        except ValueError as error:
            report["error"] = str(error)
            return 2, report
        if args.apply:
            verify_inputs(root, discovery)
            apply(root, changes, originals)
            return 0, report
        if args.strict and not changes:
            verify_inputs(root, discovery)
            tracked = [BASELINE, INVENTORY, DETAILS, STATE + "/config.json", *discovery["inputs"]]
            if (root / STATE / "proposals.json").is_file():
                tracked.append(STATE + "/proposals.json")
            # Untracked authoring and dirty release state are also checked by the existing bundle command.
            listing = set(run(["git", "-c", "core.quotepath=false", "ls-files", "-z"], root).split("\0"))
            missing = set(tracked) - listing
            if missing:
                raise ValueError("Untracked analysis inputs: " + ", ".join(sorted(missing)))
            if args.released_provenance:
                published = read_json(args.released_provenance)
                plugin = read_json(checked(root, "plugins/" + catalog["plugin"] + "/plugin.json"))
                if published["preview"] or published["plugin"]["name"] != plugin["name"]:
                    raise ValueError("Expected release provenance for this consumer plugin")
                if published["plugin"]["version"] == plugin["version"]:
                    agents = published["agents"]
                    agent = agents[0] if len(agents) == 1 else "all"
                    output = temp / "release-comparison"
                    run([sys.executable, str(root / "tools/consumer_tooling.py"), "bundle", str(root), "--agent", agent,
                         "--inventory", str(root / INVENTORY), "--output", str(output)], root)
                    if read_json(output / "provenance.json") != published:
                        raise ValueError("Published plugin version has different content. Select a new plugin version.")
        stale = changes or (args.command == "diff" and diff)
        return int(bool(stale) and (args.check or args.strict or args.command == "validate")), report


def verify_inputs(root, discovery):
    for name, expected in discovery["inputs"].items():
        if portable_hash(contents(root, name)) != expected:
            raise ValueError(f"Source changed during analysis: {name}")


def main():
    args = arguments()
    try:
        code, report = execute(args)
    except KeyboardInterrupt:
        code, report = 130, {"error": "Analysis cancelled"}
    except (OSError, ValueError, KeyError, TypeError, UnicodeError) as error:
        code, report = 2, {"error": str(error)}
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, indent=None if args.json else 2))
    return code


if __name__ == "__main__":
    sys.exit(main())
