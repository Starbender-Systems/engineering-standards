"""Stage the library's portable inputs, compile opted-in snippets, preflight and apply reviewed changes."""
from __future__ import annotations

from collections import defaultdict
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from analysis import (BASELINE, CATALOG, DETAILS, ENV, INVENTORY, STATE, check_output_path, checked, digest, encoded,
                      read_json, relative, run)


def contents(root, name):
    path = checked(root, name)
    return path.read_bytes() if path.exists() else None


def portable_hash(data):
    return digest(data.replace(b"\r\n", b"\n")) if data is not None else None


def safe_output(name):
    if name in (CATALOG, DETAILS, INVENTORY, BASELINE, "docs/consumers/api/overview.md",
                "docs/consumers/recipes/README.md", "docs/consumers/packages.md",
                "docs/consumers/guides/dependency-injection.md", "docs/consumers/guides/configuration.md",
                STATE + "/capabilities.json"):
        return
    if not re.fullmatch(r"docs/consumers/recipes/[a-z0-9]+(?:-[a-z0-9]+)*\.md", name):
        raise ValueError(f"Outside generator ownership: {name}")


def section(data, body, label):
    start, end = "<!-- dotnet-generator begin -->", "<!-- dotnet-generator end -->"
    text = data.decode("utf-8").replace("\r\n", "\n")
    if text.count(start) != text.count(end) or text.count(start) > 1 or (start in text and text.index(end) < text.index(start)):
        raise ValueError(f"Invalid managed section in {label}")
    prior = None
    if start in text:
        head, tail = text.split(start)
        prior, tail = tail.split(end)
    else:
        head, tail = text.rstrip() + "\n\n", "\n"
    inner = "\n" + body.rstrip() + "\n"
    return (head + start + inner + end + tail).encode(), portable_hash(inner.encode()), (
        portable_hash(prior.encode()) if prior is not None else None)


def authoring_files(root):
    names = {".agents/plugins/marketplace.json", CATALOG}
    plugin = read_json(checked(root, CATALOG))["plugin"]
    for name in ("docs/consumers", "plugins/" + plugin):
        base = checked(root, name)
        for directory, dirs, files in os.walk(base):
            for child in [*dirs, *files]:
                relative(root, Path(directory) / child)
            names.update(relative(root, Path(directory) / f) for f in files)
    return {name: contents(root, name) for name in names}


def stage_files(stage, files):
    folded = set()
    for name, data in sorted(files.items()):
        if data is None:
            continue
        if name.casefold() in folded:
            raise ValueError(f"Case-insensitive staging collision: {name}")
        folded.add(name.casefold())
        path = checked(stage, name)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)


def compare_package_contract(archive, package, root, temp):
    engine = temp / "engine/src/bin/Release/net10.0/Contracts.dll"
    def surface(symbols):
        return [{k: v for k, v in symbol.items() if k not in {"documentation", "example", "calls", "declaredIn"}}
                for symbol in symbols]
    for framework, target in package["targets"].items():
        folder = f"ref/{framework}/"
        if not any(p.startswith(folder) for p in archive.namelist()):
            folder = f"lib/{framework}/"
        expected = folder + package["assembly"] + ".dll"
        assemblies = [p for p in archive.namelist() if p.endswith(".dll") and p.rpartition("/")[0] + "/" == folder]
        if assemblies != [expected]:
            raise ValueError(f"Unverified package compile assets for {package['id']} ({framework}): {assemblies}")
        binary = temp / "package-contract.dll"
        binary.write_bytes(archive.read(expected))
        request = read_json(temp / (digest(encoded([package["project"], framework])) + ".json"))
        request.update(assembly=str(binary), xml=None, sources=None)
        path = temp / "package-request.json"
        path.write_bytes(encoded(request))
        symbols = json.loads(run(["dotnet", str(engine), str(path)], root))
        if surface(symbols) != surface(target["symbols"]):
            raise ValueError(f"Packed API differs from the evaluated project for {package['id']} ({framework})")


def check_examples(stage, details, root, args, temp):
    groups = defaultdict(list)
    fence = chr(96) * 3
    pattern = re.compile(r"^<!-- dotnet-example ([^\n]+) -->\n" + fence + r"csharp\n(.*?)^" + fence + r"[ \t]*$", re.M | re.S)
    packages = {p["id"]: p for p in details["packages"]}
    count = 0
    illustrative = 0
    for page in sorted((stage / "docs/consumers").rglob("*.md")):
        text = page.read_text(encoding="utf-8")
        matches = list(pattern.finditer(text))
        illustrative += len(re.findall("^" + fence + "csharp$", text, re.M)) - len(matches)
        if text.count("<!-- dotnet-example") != len(matches):
            raise ValueError(f"Malformed required example in {page.name}")
        for match in matches:
            spec = json.loads(match[1])
            if set(spec) != {"packages", "frameworks"} or not spec["packages"] or not spec["frameworks"]:
                raise ValueError(f"Invalid example metadata in {page.name}")
            for tfm in spec["frameworks"]:
                for owner in spec["packages"]:
                    if owner not in packages or tfm not in packages[owner]["targets"]:
                        raise ValueError(f"Unknown example package/framework in {page.name}: {owner} / {tfm}")
                groups[(tfm, tuple(sorted(spec["packages"])))].append((page.name, match[2]))
                count += 1
    if not args.strict and not args.compile_examples:
        return {"status": "available for compilation", "framework_examples": count, "illustrative": illustrative}
    feed = temp / "feed"
    feed.mkdir()
    for package in packages.values():
        run(["dotnet", "pack", package["project"], "--no-restore", "-m:1", "-c", args.configuration,
             "-o", str(feed), *args.version_options], root, verbose=args.verbose)
    packed = {}
    for artifact in feed.glob("*.nupkg"):
        with zipfile.ZipFile(artifact) as archive:
            nuspec, = [p for p in archive.namelist() if p.endswith(".nuspec")]
            metadata = ET.fromstring(archive.read(nuspec)).find("{*}metadata")
            packed[metadata.findtext("{*}id")] = metadata.findtext("{*}version")
            package = packages.get(metadata.findtext("{*}id"))
            if package:
                compare_package_contract(archive, package, root, temp)
    for package in packages.values():
        if packed.get(package["id"]) != package["version"]:
            raise ValueError(f"Packed identity differs from evaluated identity for {package['id']}: {packed}")
    # A fresh global package folder prevents a previously cached version from shadowing the local artifact.
    # Expose dependency nupkgs already restored by the target as an additional offline feed.
    cache = run(["dotnet", "nuget", "locals", "global-packages", "--list"], root).partition(": ")[2]
    env = dict(ENV, NUGET_PACKAGES=str(temp / "isolated-packages"))
    config = ET.Element("configuration")
    sources = ET.SubElement(config, "packageSources")
    ET.SubElement(sources, "clear")
    ET.SubElement(sources, "add", key="fixture", value=str(feed))
    ET.SubElement(sources, "add", key="restored", value=cache)
    mapping = ET.SubElement(config, "packageSourceMapping")
    local = ET.SubElement(mapping, "packageSource", key="fixture")
    for owner in packages:
        ET.SubElement(local, "package", pattern=owner)
    ET.SubElement(ET.SubElement(mapping, "packageSource", key="restored"), "package", pattern="*")
    config_file = temp / "NuGet.Config"
    ET.ElementTree(config).write(config_file, encoding="utf-8")
    for number, ((tfm, owners), snippets) in enumerate(groups.items()):
        directory = temp / f"example-{number}"
        directory.mkdir()
        project = ET.Element("Project", Sdk="Microsoft.NET.Sdk")
        props = ET.SubElement(project, "PropertyGroup")
        for name, value in dict(TargetFramework=tfm, Nullable="enable", LangVersion="latest", NuGetAudit="false",
                                EnableDefaultCompileItems="false").items():
            ET.SubElement(props, name).text = value
        items = ET.SubElement(project, "ItemGroup")
        for owner in owners:
            ET.SubElement(items, "PackageReference", Include=owner, Version="[" + packages[owner]["version"] + "]")
        # Each snippet is a complete, independent compilation unit. Build independently so top-level
        # declarations, namespaces, usings, and identical names cannot collide between examples.
        ET.SubElement(items, "Compile", Include="Example.cs")
        path = directory / "Example.csproj"
        ET.ElementTree(project).write(path, encoding="utf-8")
        run(["dotnet", "restore", str(path), "--configfile", str(config_file)], root, env=env, verbose=args.verbose)
        for page, code in snippets:
            (directory / "Example.cs").write_text(code, encoding="utf-8")
            try:
                run(["dotnet", "build", str(path), "--no-restore", "-v:q"], root, env=env, verbose=args.verbose)
            except ValueError as exc:
                raise ValueError(f"Example compilation failed in {page} ({tfm}): {exc}") from exc
    return {"status": "compilation succeeded" if count else "no required examples", "framework_examples": count,
            "illustrative": illustrative, "runtime": "not executed", "verified_packages": sorted(packed)}


def replace(path, data):
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def apply(root, planned, originals):
    lock = checked(root, STATE + "/apply.lock")
    lock.parent.mkdir(exist_ok=True, parents=True)
    with lock.open("xb"):
        pass
    written = []
    try:
        # Check even inputs that need no replacement (including curated documents).
        for name, data in originals.items():
            if contents(root, name) != data:
                raise ValueError(f"Concurrent edit: {name}")
        for name, data in sorted(planned.items(), key=lambda item: (item[0] == BASELINE, item[0])):
            safe_output(name)
            check_output_path(root, name)
            target = checked(root, name)
            if contents(root, name) != originals[name]:
                raise ValueError(f"Concurrent edit: {name}")
            replace(target, data)
            written.append(name)
    except BaseException:
        for name in reversed(written):
            replace(checked(root, name), originals[name])
        raise
    finally:
        lock.unlink()
