"""The scroll defines source selection, not HTML rendering or package resolution."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RenderSourceDefinitionTests(unittest.TestCase):
    def test_rich_markdown_definition_is_complete_and_explicit(self):
        definition = json.loads((ROOT / "makimonolib/render_sources.json").read_text(encoding="utf-8"))
        self.assertEqual(definition["schema"], "makimono-render-sources/1")
        providers = definition["providers"]
        recipe = definition["recipes"]["rich-markdown"]
        selected = recipe["required"] + recipe["optional"]
        self.assertEqual(len(selected), len(set(selected)))
        self.assertEqual(set(selected), set(providers))
        self.assertEqual(set(recipe["required"]), {"markdown", "mathml", "pswb-blocks"})
        for name, provider in providers.items():
            with self.subTest(provider=name):
                self.assertRegex(provider["repository"], r"^[\w.-]+/[\w.-]+$")
                self.assertTrue(all(part.isidentifier() for part in provider["module"].split(".")))
                self.assertTrue(provider["exports"])
                self.assertEqual(len(provider["exports"]), len(set(provider["exports"])))
                self.assertTrue(all(export.isidentifier() for export in provider["exports"]))
                if provider["placement"] == "host":
                    self.assertNotIn("commit", provider)
                    self.assertNotIn("files", provider)
                    self.assertEqual(provider["repository"], "myon-bioinformatics/PySaiyanWeBoo")
                    self.assertTrue(provider["source"].endswith(".py"))
                else:
                    self.assertEqual(provider["placement"], "source")
                    self.assertRegex(provider["commit"], r"^[0-9a-f]{40}$")
                    files = provider["files"]
                    self.assertTrue(files)
                    paths = [item["path"] for item in files]
                    self.assertEqual(len(paths), len(set(paths)))
                    for item in files:
                        self.assertRegex(item["blob_sha"], r"^[0-9a-f]{40}$")
                        self.assertTrue(all(part not in ("", ".", "..") for part in item["path"].split("/")))
        self.assertIn("toon_fence_renderer", providers["markdown"]["exports"])
        self.assertTrue({"section", "table", "details"}.issubset(providers["markdown"]["exports"]))
        self.assertEqual(providers["mathml"]["module"], "pswlib.mathml")
        self.assertIn("formula", providers["mathml"]["exports"])
        self.assertIn("loads", providers["toon"]["exports"])
        self.assertIn("LICENSE", [item["path"] for item in providers["toon"]["files"]])
        self.assertFalse((ROOT / "makimonolib/rich_markdown.py").exists())

    def test_adopted_source_receipts_match_and_retired_api_is_absent(self):
        import ast
        import hashlib

        manifest = json.loads((ROOT / "makimonolib/render_sources.json").read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
        for name in ("ascii_artist", "markdown"):
            with self.subTest(provider=name):
                provider = manifest["providers"][name]
                rows = [row for row in lock["files"] if row["repository"] == provider["repository"]
                        and row["source"] == name + ".py"]
                row, = rows
                self.assertEqual(provider["commit"], row["commit"])
                self.assertEqual(provider["files"], [{"path": row["source"], "blob_sha": row["blob_sha"]}])
                source = (ROOT / row["destination"]).read_bytes()
                self.assertEqual(hashlib.sha256(source).hexdigest(), row["sha256"])
                tree = ast.parse(source)
                definitions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
                definitions.update(target.id for node in tree.body if isinstance(node, ast.Assign)
                                   for target in node.targets if isinstance(target, ast.Name))
                self.assertTrue(set(provider["exports"]) <= definitions)
                if name == "ascii_artist":
                    self.assertNotIn("inventory", definitions)
