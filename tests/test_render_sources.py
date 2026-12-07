"""The scroll defines source selection, not HTML rendering or package resolution."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RenderSourceDefinitionTests(unittest.TestCase):
    def test_rich_markdown_definition_is_complete_and_explicit(self):
        definition = json.loads((ROOT / "src/makimono/render_sources.json").read_text(encoding="utf-8"))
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
        self.assertFalse((ROOT / "src/makimono/rich_markdown.py").exists())
