"""Turn compiler facts into routable candidates. Curated proposals use the same catalog contract."""
from __future__ import annotations

from collections import defaultdict
import json
import re
import textwrap
import xml.etree.ElementTree as ET

from analysis import digest, encoded

# Keys are integration topics; values are vocabulary to match in compiler types, namespaces or summaries.
RULES = {
    "dependency-injection": ["IServiceCollection", "ServiceCollection", "service registration"],
    "configuration": ["IConfiguration", "IOptions", "OptionsBuilder", "Options", "configuration binding"],
    "authorization": ["Authorization", "Authentication", "ClaimsPrincipal"],
    "persistence": ["DbContext", "EntityFrameworkCore", "Repository", "database"],
    "http-clients": ["HttpClient", "HttpRequestMessage", "IHttpClientFactory"],
    "background-services": ["BackgroundService", "IHostedService"],
    "messaging": ["MessageBus", "MessageHandler", "EventBus"],
    "serialization": ["JsonSerializer", "Serializer", "Serialization"],
    "file-processing": ["FileStream", "FileService", "FileProvider", "FileProcessing"],
    "telemetry": ["ILogger", "Telemetry", "ActivitySource"],
    "validation": ["IValidator", "Validation", "ValidationAttribute"],
    "caching": ["IMemoryCache", "IDistributedCache", "Caching"],
    "web-hosting": ["IApplicationBuilder", "IEndpointRouteBuilder", "Middleware"],
    "blazor": ["ComponentBase", "IComponent", "RenderFragment"],
    "abp-modules": ["AbpModule", "DependsOnAttribute"],
    "construction": ["Builder", "Factory"],
}


def slug(value):
    candidate = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "api"
    if len(candidate) > 64:
        candidate = candidate[:51].rstrip("-") + "-" + digest(value.encode())[:12]
    return candidate


def words(name):
    return re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).replace(".", " ").lower()


def xml_parts(symbol, name):
    for raw in symbol["documentation"]["elements"]:
        element = ET.fromstring(raw)
        if element.tag == name:
            yield element


def doc_text(element):
    fragments = []
    for node in element.iter():
        if node.text:
            fragments.append(node.text.strip())
        if node.get("cref"):
            fragments.append(node.get("cref").removeprefix("!:"))
        if node.tail:
            fragments.append(node.tail.strip())
    return " ".join(" ".join(fragments).split())


def classify(symbol, package, rules):
    evidence = " ".join([symbol["signature"], *(symbol.get("bases") or []), *symbol["attributes"],
                         *(call["signature"] for call in symbol["calls"]),
                         *(doc_text(e) for e in xml_parts(symbol, "summary"))]).casefold()
    for topic, terms in rules.items():
        if any(word.casefold() in evidence for word in terms):
            return topic
    return symbol["ns"] or package["id"]


def candidates(root, details, discovery, config):
    groups = {}
    rules = {**config.get("rules", {}), **{k: v for k, v in RULES.items() if k not in config.get("rules", {})}}
    for package in details["packages"]:
        for tfm, target in package["targets"].items():
            for symbol in target["symbols"]:
                topic = classify(symbol, package, rules)
                key = (package["id"], topic)
                bucket = groups.setdefault(key, defaultdict(dict))
                bucket[symbol["id"]][tfm] = symbol
    supporting = {name: (root / name).read_text(encoding="utf-8-sig", errors="replace")
                  for name, kind in discovery["evidence"].items() if kind in {"test source", "sample source", "documentation"}}
    snippets = defaultdict(list)
    marker = re.compile(r"^\s*// consumer-example (\{[^\n]+\})\s*\n(.+?)^\s*// end-consumer-example\s*$", re.M | re.S)
    for path, content in supporting.items():
        if discovery["evidence"][path] not in {"sample source", "test source"}:
            continue
        for match in marker.finditer(content):
            spec = json.loads(match[1])
            if set(spec) != {"package", "symbol", "frameworks"}:
                raise ValueError(f"Invalid consumer-example annotation in {path}")
            snippets[spec["package"], spec["symbol"]].append((spec["frameworks"], match[2].strip(), path))
    result = {}
    packages = {p["id"]: p for p in details["packages"]}
    for (owner, topic), contracts in sorted(groups.items()):
        identifier = slug(owner + "-" + topic)
        if identifier in result:
            raise ValueError(f"Capability slug collision for {owner}, {topic}. Configure distinct rule names.")
        package = packages[owner]
        symbols = [s for versions in contracts.values() for s in versions.values()]
        names = {s["name"] for s in symbols if s["kind"] in {"Class", "Interface", "Struct", "Method"} and len(s["name"]) > 3}
        locations = {p for symbol in symbols for p in symbol["declaredIn"]}
        evidence = {package["project"], *(locations or {p for t in package["targets"].values() for p in t["sources"]})}
        evidence.update(p for p, content in supporting.items() if any(n in content for n in names))
        examples = []
        for symbol_id, versions in contracts.items():
            for frameworks, code, path in snippets[owner, symbol_id]:
                if set(frameworks) - set(package["declared_frameworks"]):
                    raise ValueError(f"Unknown example framework in {path}")
                for tfm in set(frameworks) & set(package["frameworks"]):
                    if tfm not in versions:
                        raise ValueError(f"Example uses unavailable symbol in {path}: {symbol_id} ({tfm})")
                    examples.append((-1, code, tfm, symbol_id))
                    evidence.add(path)
        evidence = sorted(evidence)
        fingerprint = digest(encoded({"inputs": {p: discovery["inputs"].get(p) for p in evidence},
                                      "contracts": contracts, "dependencies": {
                                          t: v["resolved_dependencies"] for t, v in package["targets"].items()}}))
        route = {"id": identifier, "packages": [owner], "search_terms": sorted({
            words(topic).replace("-", " "), words(package["namespace"]), *(words(n) for n in sorted(names)[:5])} - {""}),
                 "symbols": sorted(contracts), "page": f"recipes/{identifier}.md"}
        result[identifier] = {"route": route, "topic": topic, "contracts": contracts, "evidence": evidence,
                              "fingerprint": fingerprint, "package": package, "sample_examples": examples}
    return result


def example_block(code, packages, frameworks):
    spec = json.dumps({"packages": packages, "frameworks": sorted(frameworks)}, separators=(",", ":"))
    return '<!-- dotnet-example ' + spec + ' -->\n' + chr(96)*3 + 'csharp\n' + code.strip() + '\n' + chr(96)*3


def recipe(candidate):
    route, package = candidate["route"], candidate["package"]
    contracts = candidate["contracts"]
    title = candidate["topic"].replace("-", " ")
    lines = [f"# {title[:1].upper() + title[1:]}", "", f"Use these {package['id']} contracts when an application needs {title}.",
             "", f"Verified package: **{package['id']} {package['version']}**.",
             "Check each signature against the application's resolved framework.", "", "## Public contracts", ""]
    documented = []
    registrations = set()
    choices = list(candidate["sample_examples"])
    for identifier, versions in sorted(contracts.items()):
        signatures = defaultdict(list)
        for tfm, symbol in versions.items():
            signatures[symbol["signature"]].append(tfm)
            for call in symbol["calls"]:
                registrations.add("- " + chr(96) + call["signature"] + chr(96) + " in " + chr(96) +
                                  call["file"] + chr(96) + " (" + tfm + ")")
            for tag in ("summary", "remarks", "exception", "returns", "param", "value"):
                for elem in xml_parts(symbol, tag):
                    value = doc_text(elem)
                    if value:
                        label = elem.get("name") or elem.get("cref") or tag
                        documented.append(f"- {symbol['name']} ({tfm}, {label}): {value}")
            for elem in xml_parts(symbol, "example"):
                for code in elem.iter("code"):
                    if code.text and code.text.strip():
                        choices.append((0, textwrap.dedent(code.text).strip(), tfm, identifier))
            if symbol["example"]:
                rank = 1 if symbol["isExtension"] else 2 if symbol["kind"] == "Method" else 3
                choices.append((rank, symbol["example"], tfm, identifier))
        for signature, frameworks in signatures.items():
            lines.append("- " + chr(96) + signature + chr(96) + " (" + ", ".join(sorted(frameworks)) + ")")
    if documented:
        lines.extend(["", "## Documented behavior", "", *sorted(set(documented))])
    if registrations:
        lines.extend(["", "## Registration and hosting calls", "",
                      "The compiler resolved these calls inside the listed integration APIs. Check their control flow "
                      "and options before assuming a registration is unconditional.", "", *sorted(registrations)])
    if choices:
        _, code, _, identifier = min(choices)
        frameworks = {tfm for _, snippet, tfm, key in choices if snippet == code and key == identifier}
        lines.extend(["", "## Integration example", "", example_block(code, route["packages"], frameworks),
                      "", "The release check compiles this example against local NuGet packages. Runtime behavior requires application tests."])
    lines.extend(["", "## Application checks", "",
                  "Confirm registration, configuration, lifetime and error handling against the documented contract. "
                  "The application supplies arguments, owns its authorization policy and tests runtime prerequisites. "
                  "Thread safety, service lifetimes and behavior on cancellation require explicit library evidence.",
                  "", "## Evidence", "", "The integration topic is a search classification. Signatures come from compiled metadata. "
                  "Documentation describes author intent. Sample and test paths identify material for review.",
                  "", *["- " + chr(96) + p + chr(96) for p in candidate["evidence"]],
                  "", "Evidence fingerprint: " + chr(96) + candidate["fingerprint"] + chr(96), ""])
    return "\n".join(lines).encode()


def compatibility(previous, current, routes):
    def surfaces(details):
        return {(p["id"], tfm, s["id"]): s for p in details.get("packages", []) for tfm, target in p["targets"].items()
                for s in target["symbols"]}
    before, after = surfaces(previous), surfaces(current)
    changes = []
    def change(key, impact, fields):
        owner, framework, symbol = key
        affected = [r for r in routes if owner in r["packages"] and (not symbol or symbol in r["symbols"])]
        changes.append({"package": owner, "framework": framework, "symbol": symbol, "impact": impact, "changes": fields,
                        "capabilities": sorted(r["id"] for r in affected), "recipes": sorted({r["page"] for r in affected})})
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if old is None:
            impact = "source-breaking risk" if new["isAbstract"] and new["container"] else "addition"
            change(key, impact, ["added"])
        elif new is None:
            change(key, "likely binary-breaking", ["removed"])
        else:
            fields = sorted(f for f in old.keys() | new.keys() if f != "example" and old.get(f) != new.get(f))
            if fields:
                impact = "behavioral review"
                if set(fields) & {"accessibility", "returnTypeId", "bases", "kind", "isAbstract", "isStatic", "isSealed", "enumType"}:
                    impact = "likely binary-breaking"
                elif "constantValue" not in fields and set(fields) & {"parameters", "constraints", "signature", "returnType"}:
                    impact = "source-breaking risk"
                change(key, impact, fields)
    def dependencies(model):
        return {(p["id"], tfm): (t["project_references"], t["resolved_dependencies"], t["framework_references"],
                                  t["minimum_platform"], t["package_references"])
                for p in model.get("packages", []) for tfm, t in p["targets"].items()}
    old, new = dependencies(previous), dependencies(current)
    for key in sorted(old.keys() | new.keys()):
        if key not in old or key not in new:
            change((*key, ""), "addition" if key in new else "likely binary-breaking", ["framework availability"])
        elif old[key] != new[key]:
            change((*key, ""), "behavioral review", ["dependencies or platform requirements"])
    return changes
