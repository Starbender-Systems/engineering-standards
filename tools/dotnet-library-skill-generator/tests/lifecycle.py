"""End-to-end acceptance against the copied profile, including independently versioned packed dependencies."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURES = HERE / "Fixtures"


def command(cwd, *command, code=0):
    result = subprocess.run(command, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True,
                            timeout=300)
    if result.returncode != code:
        raise AssertionError(f"{command[:3]}: expected {code}, got {result.returncode}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def prepare(repo, name="fixture"):
    shutil.copytree(FIXTURES, repo, dirs_exist_ok=True, ignore=shutil.ignore_patterns("bin", "obj", "TestResults"))
    command(repo, sys.executable, str(ROOT / "tools/bootstrap_library.py"), ".", "--dotnet-generator",
            "--name", name, "--display-name", "Consumer Fixture", "--repository", "https://example.com/fixture",
            "--library-ref", "HEAD")


def commit(repo):
    command(repo, "git", "add", ".")
    command(repo, "git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Record fixture", "-m", "Save the accepted test inputs.")


def generator(repo, operation, *args, code=0):
    return json.loads(command(repo, sys.executable, "tools/dotnet-library-skill-generator/generator.py",
                              operation, "--allow-build", "--json", *args, code=code))


def snapshot(repo):
    return {p.relative_to(repo): (p.read_bytes(), p.stat().st_mtime_ns) for top in ("docs", "tools/consumer-generation")
            for p in (repo / top).rglob("*") if p.is_file()}


class Lifecycle(unittest.TestCase):
    def test_accepted_library(self):
        with tempfile.TemporaryDirectory(prefix="consumer lifecycle ") as temp:
            directory = Path(temp).resolve()
            repo = directory / "source with spaces"
            prepare(repo)
            command(repo, "git", "init", "-q")
            commit(repo)
            before = snapshot(repo)
            dry = generator(repo, "generate", "--allow-restore", "--check", code=1)
            self.assertEqual(before, snapshot(repo))
            self.assertTrue(dry["changes"])
            report = generator(repo, "generate", "--apply")
            self.assertEqual(report["examples"]["status"], "compilation succeeded")
            self.assertGreater(report["examples"]["framework_examples"], 1)
            accepted = snapshot(repo)
            commit(repo)
            self.assertFalse(generator(repo, "validate", "--strict")["changes"])
            self.assertFalse(generator(repo, "rebuild", "--check")["changes"])
            self.assertEqual(accepted, snapshot(repo))
            work = repo / "tools/consumer-generation"
            inv = json.loads((work / "inventory.json").read_bytes())
            self.assertEqual(set(inv), {"schema_version", "packages"})
            self.assertEqual({(p["id"], p["version"]) for p in inv["packages"]},
                             {("Fixture.Text", "1.2.3"), ("Fixture.Hosting", "2.4.1")})
            for package in inv["packages"]:
                self.assertEqual(set(package), {"id", "version", "symbols"})
                self.assertEqual(package["symbols"], sorted(set(package["symbols"])))
            details = json.loads((repo / "docs/consumers/api/api-details.json").read_bytes())
            targets = next(p["targets"] for p in details["packages"] if p["id"] == "Fixture.Text")
            symbols = {tfm: {s["id"]: s for s in t["symbols"]} for tfm, t in targets.items()}
            modern = "M:Example.Text.Formatter.Modern(System.String)"
            generated = "F:Example.Text.Generated.FormatVersion"
            self.assertIn(modern, symbols["net10.0"])
            self.assertNotIn(modern, symbols["netstandard2.1"])
            self.assertIn(generated, symbols["netstandard2.1"])
            self.assertIn("M:Example.Text.Formatter.Echo" + chr(96)*2 + "1(" + chr(96)*2 + "0)", symbols["net10.0"])
            self.assertFalse(any("Hidden" in s for s in symbols["net10.0"]))
            inherited = symbols["net10.0"]["M:Example.Text.Formatter.Format(System.String)"]["documentation"]
            self.assertIn("Trim whitespace", str(inherited))
            catalog = json.loads((repo / "docs/consumers/catalog.json").read_bytes())
            routes = {r["id"]: r for r in catalog["capabilities"]}
            self.assertIn("fixture-hosting-dependency-injection", routes)
            self.assertIn("fixture-hosting-configuration", routes)
            registrations = next(p["targets"]["net10.0"]["symbols"] for p in details["packages"] if p["id"] == "Fixture.Hosting")
            register = next(s for s in registrations if s["name"] == "AddFormatter")
            self.assertTrue(any("AddSingleton" in c["target"] for c in register["calls"]))
            reference = "plugins/fixture-consumer/skills/fixture-consumer/references/"
            for agent in ("codex", "claude", "copilot", "all", "all"):
                output = directory / agent
                if output.exists():
                    output = directory / "repeat"
                command(repo, sys.executable, "tools/consumer_tooling.py", "bundle", ".", "--agent", agent,
                        "--output", str(output), "--inventory", str(work / "inventory.json"))
                archive, = output.glob("*.zip")
                with zipfile.ZipFile(archive) as z:
                    self.assertIn(reference + "api/api-details.json", z.namelist())
                    self.assertEqual(json.loads(z.read(reference + "api/inventory.json")), inv)
                    self.assertIn("api-details.json", z.read(reference + "provenance.json").decode())
                    if agent == "all":
                        z.extractall(directory / "relocated")
            self.assertEqual(next((directory / "all").glob("*.zip")).read_bytes(),
                             next((directory / "repeat").glob("*.zip")).read_bytes())
            override = generator(repo, "generate", "--package-version", "Fixture.Hosting=2.4.2", "--compile-examples")
            self.assertEqual(override["examples"]["status"], "compilation succeeded")
            api = repo / "Core/Text.cs"
            api.write_text(api.read_text().replace("public string Modern(", "public string ModernReplacement("))
            changes = generator(repo, "diff", "--check", code=1)
            self.assertTrue(any(c["symbol"] == modern and c["framework"] == "net10.0" and c["recipes"]
                                and c["impact"] == "likely binary-breaking" for c in changes["compatibility"]))
            self.assertTrue(generator(repo, "validate", "--strict", code=1)["changes"])
            generator(repo, "update", "--apply")
            self.assertFalse(generator(repo, "rebuild", "--check")["changes"])
            stable = repo / "docs/consumers/recipes/fixture-hosting-configuration.md"
            self.assertEqual(accepted[stable.relative_to(repo)], (stable.read_bytes(), stable.stat().st_mtime_ns))
            commit(repo)
            prior_release = directory / "all/provenance.json"
            immutable = generator(repo, "validate", "--strict", "--released-provenance", str(prior_release), code=2)
            self.assertIn("Published plugin version", immutable["error"])
            # Simulate a maintainer explicitly choosing the new fixture release after reviewing the diff.
            manifest_path = repo / "plugins/fixture-consumer/plugin.json"
            manifest = json.loads(manifest_path.read_bytes())
            manifest["version"] = "0.2.0"
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            for project, old_version, new_version in (("Core/Core.csproj", "1.2.3", "2.0.0"),
                                                      ("Hosting/Hosting.csproj", "2.4.1", "3.0.0")):
                path = repo / project
                path.write_text(path.read_text().replace(old_version, new_version), encoding="utf-8")
            generator(repo, "update", "--allow-restore", "--apply")
            commit(repo)
            release_check = generator(repo, "validate", "--strict", "--released-provenance", str(prior_release))
            command(repo, sys.executable, "tools/consumer_tooling.py", "bundle", ".", "--agent", "all",
                    "--inventory", str(work / "inventory.json"), "--output", str(directory / "updated"))
            api.write_text(api.read_text().replace("input.Trim()", "input.TrimStart()"))
            self.assertTrue(generator(repo, "update", "--check", code=1)["affected_capabilities"])
            stable.write_text(stable.read_text() + "\nLocal review.\n")
            local = snapshot(repo)
            self.assertTrue(generator(repo, "update", "--apply", code=2)["conflicts"])
            self.assertEqual(local, snapshot(repo))
            api.write_text(api.read_text() + "\ninvalid C#\n")
            self.assertIn("error", generator(repo, "validate", "--strict", code=2))
            self.assertEqual(local, snapshot(repo))
            moved = directory / "unavailable"
            repo.rename(moved)
            refs = directory / "relocated" / reference
            for route in routes.values():
                self.assertTrue((refs / route["page"]).is_file())
            if destination := os.environ.get("GENERATOR_DEMO_OUTPUT"):
                output = Path(destination)
                output.mkdir(parents=True, exist_ok=False)
                shutil.copytree(directory / "updated", output / "updated")
                shutil.copytree(directory / "all", output / "original")
                (output / "compatibility.json").write_text(json.dumps(changes, indent=2), encoding="utf-8")
                (output / "validation.json").write_text(json.dumps(release_check, indent=2), encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
