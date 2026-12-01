"""A mutant must retain its AST before the runner can score it."""
import ast
import unittest
from unittest.mock import patch

from scripts.mutate_char_compress import mutant_source


class MutantSourceTests(unittest.TestCase):
    def test_literal_brace_fill(self):
        tree = ast.parse(r'f"{value:\x7b>3}"')
        try:
            reparsed = ast.parse(ast.unparse(tree))
        except SyntaxError:
            with self.assertRaisesRegex(ValueError, "invalid mutant source"):
                mutant_source(tree)
        else:
            if ast.dump(reparsed) == ast.dump(tree):
                self.assertEqual(ast.dump(ast.parse(mutant_source(tree))), ast.dump(tree))
            else:
                with self.assertRaisesRegex(ValueError, "changed the mutant"):
                    mutant_source(tree)

    def test_rejects_changed_meaning(self):
        with patch("ast.unparse", return_value="value = 2"):
            with self.assertRaisesRegex(ValueError, "changed the mutant"):
                mutant_source(ast.parse("value = 1"))

    def test_accepts_formatting_changes(self):
        tree = ast.parse("value=1")
        self.assertEqual(ast.dump(ast.parse(mutant_source(tree))), ast.dump(tree))
