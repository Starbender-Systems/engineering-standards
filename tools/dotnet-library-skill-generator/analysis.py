"""Trusted MSBuild driver and compiled-assembly analysis. All paths in exported evidence are relative."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from functools import lru_cache

HERE = Path(__file__).resolve().parent
STATE = "tools/consumer-generation"
DETAILS = "docs/consumers/api/api-details.json"
INVENTORY = STATE + "/inventory.json"
CATALOG = "docs/consumers/catalog.json"
BASELINE = STATE + "/baseline.json"
VERSION = "1.0.0"
IGNORED = {".git", ".vs", ".idea", "bin", "obj", "artifacts", "testresults", "node_modules",
           "__pycache__", ".agent", ".venv", "packages", ".nuget"}
ENV = dict(os.environ, DOTNET_NOLOGO="1", DOTNET_CLI_TELEMETRY_OPTOUT="1",
           DOTNET_CLI_UI_LANGUAGE="en-US", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
           DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="true", PYTHONDONTWRITEBYTECODE="1")


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(root, name):
    path = Path(name)
    if (not name or "\\" in name or path.is_absolute() or ":" in name or
            any(part in ("", ".", "..") or part.endswith((".", " ")) or
                re.fullmatch(r"(?i:con|aux|prn|nul|com[1-9]|lpt[1-9])(?:\..*)?", part)
                for part in name.split("/"))):
        raise ValueError(f"Unsafe repository path {name!r}")
    current = root
    for part in path.parts:
        current = current / part
        try:
            mode = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode.st_mode) or getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Linked path refused: {current}")
    return current


def relative(root, path):
    name = Path(os.path.abspath(path)).relative_to(root).as_posix()
    checked(root, name)
    return name


def check_output_path(root, name):
    checked(root, name)
    directory = root
    for part in name.split("/"):
        if directory.exists():
            if not directory.is_dir():
                raise ValueError(f"Expected a directory at {directory}")
            if any(p.name != part and p.name.casefold() == part.casefold() for p in directory.iterdir()):
                raise ValueError(f"Case-insensitive output collision: {name}")
        directory = directory / part


def run(command, cwd, *, verbose=False, env=None):
    if verbose:
        print(f"Running {Path(command[0]).name} {command[1]} in {cwd.name}", file=sys.stderr)
    process = subprocess.run(command, cwd=cwd, env=ENV if env is None else env, capture_output=True,
                             encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    if process.returncode:
        # Never dump complete command lines, environment, restore sources or binary logs.
        lines = (process.stdout + "\n" + process.stderr).splitlines()
        details = [s for s in lines if "error" in s.lower() or "failed" in s.lower() or "SDK" in s]
        brief = "\n".join((details or lines)[-8:])
        brief = re.sub(r"https?://\S+", "[feed or URL]", brief)
        raise ValueError(f"{Path(command[0]).name} {command[1]} failed ({process.returncode}).\n{brief}")
    return process.stdout.strip()


def walk(root):
    files = []
    def fail(error):
        raise error
    for directory, dirs, names in os.walk(root, onerror=fail):
        parent = Path(directory)
        dirs[:] = sorted(d for d in dirs if d.lower() not in IGNORED and
                         (parent / d).relative_to(root).as_posix() not in {
                             STATE, "tools/dotnet-library-skill-generator", "docs/consumers", "plugins", ".agents"})
        for d in dirs:
            relative(root, parent / d)
        for name in sorted(names):
            files.append(relative(root, parent / name))
    folded = [p.casefold() for p in files]
    if len(folded) != len(set(folded)):
        raise ValueError("Case-insensitive repository path collision")
    return sorted(files)


def evidence_kind(name):
    path = Path(name)
    if name.startswith(".github/workflows/"):
        return "ci"
    if path.name.lower() in {"nuget.config", "global.json", "packages.lock.json"} or path.suffix.lower() in {
            ".sln", ".slnx", ".props", ".targets", ".csproj"}:
        return "build"
    if path.suffix.lower() in {".md", ".rst"}:
        return "documentation"
    if path.suffix.lower() == ".cs":
        for part in path.parts:
            if "test" in part.lower(): return "test source"
            if "sample" in part.lower() or "example" in part.lower(): return "sample source"
        return "source"
    return None


def read_json(path):
    def pairs(items):
        result = dict(items)
        if len(items) != len(result):
            raise ValueError(f"Duplicate JSON key in {path.name}")
        return result
    value = json.loads(path.read_bytes(), object_pairs_hook=pairs)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def evaluate(project, root, args, temp, framework=None, build=False):
    props = ("PackageId,PackageVersion,AssemblyName,RootNamespace,TargetFramework,TargetFrameworks,"
             "IsPackable,IsTestProject,OutputType,TargetPath,DocumentationFile,ProjectAssetsFile,"
             "TargetPlatformIdentifier,TargetPlatformMinVersion,SupportedOSPlatformVersion,NETCoreSdkVersion,DefineConstants,"
             "CustomAfterMicrosoftCommonTargets")
    items = "ProjectReference,PackageReference,PackageVersion,FrameworkReference,Compile"
    output = temp / "evaluation.json"
    command = ["dotnet", "msbuild", project, "-nologo", "-m:1", "-v:q", "-getProperty:" + props,
               "-getItem:" + items + (",ReferencePath" if build else ""), "-getResultOutputFile:" + str(output),
               "-p:Configuration=" + args.configuration]
    if framework:
        command.append("-p:TargetFramework=" + framework)
    if build:
        target = "Rebuild" if args.strict or args.command == "rebuild" else "Build"
        command.extend(["-t:" + target, "-p:GenerateDocumentationFile=true",
                        "-warnAsError:CS8032;CS8033;CS8034;CS8784;CS8785;CS9057"])
        command.extend(args.version_options)
    run(command, root, verbose=args.verbose)
    return read_json(output)


def selected_projects(root, files, args):
    projects = [p for p in files if p.lower().endswith(".csproj")]
    if args.solution:
        solution = checked(root, args.solution)
        listing = run(["dotnet", "sln", str(solution), "list"], root).splitlines()
        members = {relative(root, solution.parent / line.strip().replace("\\", "/")) for line in listing
                   if line.lower().endswith(".csproj")}
        projects = [p for p in projects if p in members]
    if args.project:
        for name in args.project:
            if name not in projects:
                raise ValueError(f"Project outside selection: {name}")
        projects = sorted(set(args.project))
    return [p for p in projects if (not args.include or any(fnmatch.fnmatchcase(p, g) for g in args.include))
            and not any(fnmatch.fnmatchcase(p, g) for g in args.exclude)]


def discover(root, args, temp):
    files = walk(root)
    evidence = {p: evidence_kind(p) for p in files if evidence_kind(p)}
    hashes = {p: digest((root / p).read_bytes().replace(b"\r\n", b"\n")) for p in evidence}
    packages = []
    skipped = {}
    imports = {}
    dependencies = {}
    for path in selected_projects(root, files, args):
        props = evaluate(path, root, args, temp)["Properties"]
        imports[path] = props["CustomAfterMicrosoftCommonTargets"]
        parts = [s.lower() for s in Path(path).parts[:-1]]
        reason = None
        if props["IsTestProject"].lower() == "true" or any(s in {"test", "tests", "samples", "examples", "build"}
                                                          for s in parts) and path not in args.project:
            reason = "test, sample or build infrastructure"
        elif props["IsPackable"].lower() != "true" or props["OutputType"].lower() != "library":
            reason = "non-packable project or executable"
        if reason:
            skipped[path] = reason
            continue
        frameworks = (props["TargetFrameworks"] or props["TargetFramework"]).split(";")
        selected = [f for f in frameworks if not args.framework or f in args.framework]
        if not selected:
            continue
        package = {"project": path, "id": props["PackageId"], "version": args.versions.get(props["PackageId"],
                   props["PackageVersion"]), "frameworks": sorted(selected), "declared_frameworks": sorted(frameworks),
                   "assembly": props["AssemblyName"], "namespace": props["RootNamespace"], "sdk": props["NETCoreSdkVersion"]}
        if not all((package["id"], package["version"], *selected)):
            raise ValueError(f"Missing evaluated package identity, version or frameworks: {path}")
        packages.append(package)
        if args.command == "discover":
            for tfm in selected:
                inner = evaluate(path, root, args, temp, tfm)
                evaluated, items = inner["Properties"], inner["Items"]
                central = {i["Identity"]: i.get("Version") for i in items["PackageVersion"]}
                assets = (root / path).parent / evaluated["ProjectAssetsFile"].replace("\\", "/")
                dependencies.setdefault(package["id"], {})[tfm] = {
                    "publishable": True, "platform": evaluated["TargetPlatformIdentifier"],
                    "minimum_platform": evaluated["SupportedOSPlatformVersion"] or evaluated["TargetPlatformMinVersion"],
                    "project_references": sorted(relative(root, i["FullPath"]) for i in items["ProjectReference"]),
                    "package_references": {i["Identity"]: i.get("VersionOverride") or i.get("Version") or
                                           central.get(i["Identity"]) for i in items["PackageReference"]},
                    "framework_references": sorted(i["Identity"] for i in items["FrameworkReference"]),
                    "restore_assets": {k: sorted(v) for k, v in read_json(assets)["targets"].items()
                                       if k.split("/")[0] == tfm} if assets.is_file() else None}
    if not packages:
        raise ValueError("No eligible C# package projects in the selection")
    missing_frameworks = set(args.framework) - {tfm for p in packages for tfm in p["frameworks"]}
    if missing_frameworks:
        raise ValueError("Unknown target framework selection: " + ", ".join(sorted(missing_frameworks)))
    ids = [p["id"].casefold() for p in packages]
    if len(ids) != len(set(ids)):
        raise ValueError("Multiple selected projects produce the same NuGet ID")
    unknown = args.versions.keys() - {p["id"] for p in packages}
    if unknown:
        raise ValueError("Version override for unknown package: " + ", ".join(sorted(unknown)))
    args.version_options = []
    if args.versions:
        # A global PackageVersion would propagate to every ProjectReference. Set it only inside
        # the evaluation of the project owning that package, including pack's dependency queries.
        wrapper = ET.Element("Project")
        group = ET.SubElement(wrapper, "PropertyGroup")
        ET.SubElement(group, "OriginalConsumerAfterTargets").text = (
            "$(MSBuildExtensionsPath)/v$(MSBuildToolsVersion)/Custom.After.Microsoft.Common.targets")
        def project_condition(project):
            return "'$(MSBuildProjectFullPath)' == '" + str(root / project).replace("'", "%27") + "'"
        for project, original in imports.items():
            ET.SubElement(group, "OriginalConsumerAfterTargets", Condition=project_condition(project)).text = original
        ET.SubElement(wrapper, "Import", Project="$(OriginalConsumerAfterTargets)",
                      Condition="Exists('$(OriginalConsumerAfterTargets)')")
        group = ET.SubElement(wrapper, "PropertyGroup")
        for package in packages:
            if package["id"] in args.versions:
                ET.SubElement(group, "PackageVersion", Condition=project_condition(package["project"])).text = package["version"]
        override = temp / "package-versions.targets"
        ET.ElementTree(wrapper).write(override, encoding="utf-8")
        args.version_options = ["-p:CustomAfterMicrosoftCommonTargets=" + str(override)]
    git = {}
    if (root / ".git").exists():
        revisions = run(["git", "rev-list", "--max-count=1", "--all"], root)
        if revisions:
            git["commit"] = run(["git", "rev-parse", "--verify", "HEAD"], root)
            git["tags"] = sorted(run(["git", "tag", "--points-at", "HEAD"], root).splitlines())
    return {"packages": sorted(packages, key=lambda p: p["id"]), "evidence": evidence, "inputs": hashes,
            "git": git, "dependencies": dependencies, "excluded": skipped,
            "solutions": [p for p in files if p.endswith((".sln", ".slnx"))]}


def engine_files():
    for name in ("global.json", "Directory.Build.props", "Directory.Build.targets", "src/Contracts.csproj",
                 "src/Surface.cs", "src/Program.cs"):
        path = HERE / name
        yield name, (path if path.exists() else path.with_suffix(".cs.source")).read_bytes()


def build_engine(args, temp):
    directory = temp / "engine"
    for name, data in engine_files():
        path = directory / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    (directory / "NuGet.Config").write_text("<configuration><packageSources><clear/></packageSources></configuration>",
                                           encoding="utf-8")
    project = directory / "src/Contracts.csproj"
    run(["dotnet", "build", str(project), "-c", "Release", "--nologo", "-v:q",
         "-p:NuGetAudit=false"], directory, verbose=args.verbose)
    return directory / "src/bin/Release/net10.0/Contracts.dll"


def extract(root, args, temp, discovery, accepted=None):
    engine = build_engine(args, temp)
    behavior = digest(encoded({name: digest(data) for name, data in [*engine_files(), ("analysis.py", Path(__file__).read_bytes())]}))
    prior = {(p["id"], tfm): t["symbols"] for p in (accepted or {}).get("packages", [])
             for tfm, t in p["targets"].items()}

    @lru_cache(maxsize=None)
    def reference_hash(name, size, modified):
        with open(name, "rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    result = []
    for package in discovery["packages"]:
        project = package["project"]
        if args.allow_restore:
            run(["dotnet", "restore", project, "-p:Configuration=" + args.configuration, *args.version_options],
                root, verbose=args.verbose)
        slices = {}
        for tfm in package["frameworks"]:
            evaluated = evaluate(project, root, args, temp, tfm, build=True)
            props, items = evaluated["Properties"], evaluated["Items"]
            if props["PackageId"] != package["id"] or (package["id"] not in args.versions and
                                                       props["PackageVersion"] != package["version"]):
                raise ValueError(f"Inconsistent framework-specific package metadata: {project} ({tfm})")
            directory = (root / project).parent
            assembly = directory / props["TargetPath"].replace("\\", "/")
            xml = directory / props["DocumentationFile"].replace("\\", "/")
            if not xml.is_file():
                raise ValueError(f"MSBuild did not produce its declared documentation file for {project} ({tfm})")
            sources = sorted({relative(root, x["FullPath"]) for x in items["Compile"]
                              if "obj" not in Path(x["FullPath"]).relative_to(root).parts})
            references = sorted({x["FullPath"] for x in items["ReferencePath"]})
            compilation_sources = [{"path": x["FullPath"], "evidence": relative(root, x["FullPath"])
                                    if "obj" not in Path(x["FullPath"]).relative_to(root).parts else None}
                                   for x in items["Compile"]]
            request = {"assembly": str(assembly), "xml": str(xml) if xml.is_file() else None,
                       "references": references, "version": package["version"], "sources": compilation_sources,
                       "defines": re.findall(r"\w+", props["DefineConstants"])}
            request_path = temp / (digest(encoded([project, tfm])) + ".json")
            request_path.write_bytes(encoded(request))
            key = digest(encoded([behavior, props["NETCoreSdkVersion"], digest(assembly.read_bytes()),
                                  digest(xml.read_bytes()) if xml.is_file() else None, package["version"],
                                  request["defines"], {p: discovery["inputs"].get(p) for p in sources},
                                  [reference_hash(p, os.stat(p).st_size, os.stat(p).st_mtime_ns) for p in references]]))
            cache = checked(root, (Path(project).parent / "obj" / ("consumer-" + digest(tfm.encode())[:16] + ".json")).as_posix())
            symbols = prior.get((package["id"], tfm))
            stamp = {"inputs": key, "output": digest(encoded(symbols))}
            reuse = args.command in {"generate", "update", "diff"} and not args.strict and symbols is not None
            try:
                reusable = reuse and cache.is_file() and read_json(cache) == stamp
            except ValueError:
                reusable = False
            if not reusable:
                symbols = json.loads(run(["dotnet", str(engine), str(request_path)], root, verbose=args.verbose))
                stamp["output"] = digest(encoded(symbols))
                cache.parent.mkdir(exist_ok=True, parents=True)
                with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as stream:
                    stream.write(encoded(stamp))
                    temporary = stream.name
                os.replace(temporary, cache)
            assets = read_json(directory / props["ProjectAssetsFile"].replace("\\", "/"))
            targets = {name: sorted(values) for name, values in assets["targets"].items()
                       if name.split("/")[0] == tfm or name.split("/")[0] == assets.get("project", {}).get(
                           "frameworks", {}).get(tfm, {}).get("targetAlias")}
            central = {i["Identity"]: i.get("Version") for i in items["PackageVersion"]}
            slices[tfm] = {"symbols": symbols, "sources": sources,
                           "project_references": sorted(relative(root, x["FullPath"]) for x in items["ProjectReference"]),
                           "package_references": {x["Identity"]: x.get("VersionOverride") or x.get("Version") or
                                                  central.get(x["Identity"]) for x in items["PackageReference"]},
                           "framework_references": sorted(x["Identity"] for x in items["FrameworkReference"]),
                           "resolved_dependencies": targets, "platform": props["TargetPlatformIdentifier"],
                           "minimum_platform": props["SupportedOSPlatformVersion"] or props["TargetPlatformMinVersion"],
                           "extraction": "compiled assembly metadata", "complete": True, "diagnostics": []}
        result.append(dict(package, targets=slices))
    return {"schema_version": 1, "packages": result}


def inventory(details):
    return {"schema_version": 1, "packages": [
        {"id": p["id"], "version": p["version"], "symbols": sorted({s["id"] for t in p["targets"].values()
                                                               for s in t["symbols"]})} for p in details["packages"]]}
