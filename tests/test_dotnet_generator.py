"""Safety and comparison contracts of the optional coordinator, exercised without an SDK."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/dotnet-library-skill-generator"))
import analysis
import authoring
import generator
import knowledge


class GeneratorTests(unittest.TestCase):
    def test_output_roots_and_portable_spelling(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "Recipes").mkdir()
            for name in ("../escape", "docs/../other", "C:/outside", "bad\\file", "a/NUL.md", "/absolute"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    analysis.checked(root, name)
            with self.assertRaisesRegex(ValueError, "collision"):
                analysis.check_output_path(root, "recipes/file.md")
            with self.assertRaisesRegex(ValueError, "ownership"):
                authoring.safe_output("tools/consumer_tooling.py")

    def test_managed_sections_preserve_local_prose_and_detect_edits(self):
        data, accepted, prior = authoring.section(b"Curated introduction.\n", "- Package", "guide")
        self.assertIsNone(prior)
        local = data + b"\nLocal appendix.\n"
        updated, _, before = authoring.section(local, "- New package", "guide")
        self.assertEqual(accepted, before)
        self.assertTrue(updated.startswith(b"Curated introduction."))
        self.assertTrue(updated.endswith(b"Local appendix.\n"))
        _, _, changed = authoring.section(local.replace(b"- Package", b"manual edit"), "- New", "guide")
        self.assertNotEqual(accepted, changed)

    def test_failed_write_restores_existing_files_and_removes_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first, second = "docs/consumers/recipes/first.md", "docs/consumers/recipes/second.md"
            authoring.stage_files(root, {first: b"local"})
            actual = authoring.replace

            def fail(path, data):
                if path.name == "second.md":
                    raise OSError("injected failure")
                actual(path, data)

            with patch.object(authoring, "replace", side_effect=fail), self.assertRaises(OSError):
                authoring.apply(root, {first: b"changed", second: b"new"}, {first: b"local", second: None})
            self.assertEqual((root / first).read_bytes(), b"local")
            self.assertFalse((root / second).exists())
            self.assertFalse((root / analysis.STATE / "apply.lock").exists())

    def test_recheck_rejects_a_concurrent_edit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = "docs/consumers/recipes/one.md"
            authoring.stage_files(root, {path: b"new local version"})
            with self.assertRaisesRegex(ValueError, "Concurrent edit"):
                authoring.apply(root, {path: b"candidate"}, {path: b"old local version"})
            self.assertEqual(b"new local version", (root / path).read_bytes())

    def test_unsigned_or_modified_baseline_is_invalid(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = {"schema_version": 1, "files": {}}
            state["integrity"] = analysis.digest(analysis.encoded(state))
            authoring.stage_files(root, {analysis.BASELINE: analysis.encoded(state)})
            self.assertEqual(generator.baseline(root), state)
            state["files"]["other"] = "modified"
            (root / analysis.BASELINE).write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "Invalid generation baseline"):
                generator.baseline(root)

    def test_frameworks_and_compatibility_classifications(self):
        def model(**changes):
            symbol = dict(id="M:Demo.Run", isAbstract=False, container="T:Demo", parameters=[], signature="public void Run()")
            symbol.update(changes)
            target = dict(symbols=[symbol], project_references=[], resolved_dependencies={}, framework_references=[],
                          minimum_platform="", package_references={})
            return {"packages": [dict(id="Demo", version="1.0.0", targets={"net10.0": target})]}
        route = {"id": "demo", "page": "recipes/demo.md", "packages": ["Demo"], "symbols": ["M:Demo.Run"]}
        for field, value, impact in (("parameters", [{"name": "renamed"}], "source-breaking risk"),
                                     ("accessibility", "Protected", "likely binary-breaking"),
                                     ("attributes", ["Obsolete"], "behavioral review")):
            with self.subTest(field=field):
                change, = knowledge.compatibility(model(), model(**{field: value}), [route])
                self.assertEqual(change["impact"], impact)
                self.assertEqual(change["recipes"], [route["page"]])
                self.assertEqual(change["framework"], "net10.0")

    def test_framework_removal_is_visible_even_when_the_union_is_identical(self):
        contract = {"id": "M:Demo.Read", "isAbstract": False, "container": "T:Demo"}
        target = {"symbols": [contract], "project_references": [], "resolved_dependencies": {},
                  "framework_references": [], "minimum_platform": "", "package_references": {}}
        old = {"packages": [{"id": "Demo", "version": "1.0.0", "targets": {"net8.0": target, "net10.0": target}}]}
        new = json.loads(json.dumps(old))
        new["packages"][0]["targets"]["net10.0"]["symbols"].clear()
        self.assertEqual(analysis.inventory(old), analysis.inventory(new))
        change, = knowledge.compatibility(old, new, [])
        self.assertEqual(("net10.0", "M:Demo.Read", "likely binary-breaking"),
                         (change["framework"], change["symbol"], change["impact"]))


if __name__ == "__main__":
    unittest.main()
