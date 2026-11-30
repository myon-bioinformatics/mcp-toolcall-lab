"""Exercise the Python selector and dispatcher described in formal/NliRouting.lean."""

from itertools import permutations, product
import unittest

from mcp_toolcall_lab.jev_backend import KeywordBackend
from mcp_toolcall_lab.jev_router import apply_nli
from mcp_toolcall_lab.mcp_inprocess import Session


PROMPTS = {
    "wikipedia": "The question asks for an article.",
    "test_results": "The question asks for test results.",
    "none": "The question needs no tool.",
}
GROUPS = {"wikipedia": ("article", "unregistered"), "test_results": ("test_list", "test_detail")}
CATALOG = ["test_detail", "article", "test_list", "other"]
EXPECTED_TOOLS = {"wikipedia": ["article"], "test_results": ["test_detail", "test_list"]}


class NliRoutingBridge(unittest.TestCase):
    def test_score_selection_across_thresholds_ties_and_input_orders(self):
        empty = {"offered": [], "prob_source": "keyword"}
        prior = {"offered": ["other"], "prob_source": "keyword"}
        for values in product((0.0, 0.25, 0.49, 0.5, 0.75, 1.0), repeat=3):
            original = dict(zip(PROMPTS, values))
            first, second, _ = sorted(original, key=original.__getitem__, reverse=True)
            eligible = first != "none" and original[first] >= 0.5 and original[first] > original[second]
            for keys in permutations(PROMPTS):
                scores = {label: original[label] for label in keys}
                with self.subTest(values=values, order=keys):
                    self.assertIs(apply_nli(prior, scores, GROUPS, CATALOG, PROMPTS), prior)
                    result = apply_nli(empty, scores, GROUPS, CATALOG, PROMPTS)
                    if eligible:
                        self.assertEqual(result["tool_family"], first)
                        self.assertEqual(result["offered"], EXPECTED_TOOLS[first])
                        self.assertEqual(result["prob_source"], "nli")
                    else:
                        self.assertIs(result, empty)

    def test_invalid_score_maps_keep_original_route(self):
        empty = {"offered": [], "prob_source": "keyword"}
        scores = {"wikipedia": 0.8, "test_results": 0.2, "none": 0.1}
        cases = [
            None, [], {}, {"wikipedia": 0.8}, scores | {"unexpected": 0.0},
            *(scores | {"none": value}
              for value in (False, "0.2", -0.1, 1.1, float("nan"), float("inf"), -float("inf"))),
        ]
        for candidate in cases:
            with self.subTest(scores=candidate):
                self.assertIs(apply_nli(empty, candidate, GROUPS, CATALOG, PROMPTS), empty)

    def test_model_calls_use_the_catalog_schema_and_turn_budget(self):
        schema = {"type": "object", "properties": {"name": {"type": "string"}},
                  "required": ["name"], "additionalProperties": False}
        catalog = {name: {"name": name, "description": name, "inputSchema": schema} for name in CATALOG}
        called = []

        def run(name, arguments):
            called.append((name, arguments))
            return "ok", None

        session = Session(catalog, run, families=GROUPS, backend=KeywordBackend({}), calls=1, nli_prompts=PROMPTS)
        question = "Show me what happened."
        self.assertEqual(session.nli_hypotheses(question), PROMPTS)
        scores = {"wikipedia": 0.2, "test_results": 0.8, "none": 0.1}

        for name, args in (("article", '{"name":"result"}'), ("test_detail", "{bad json"),
                           ("test_detail", "{}"), ("test_detail", '{"name":7}')):
            with self.subTest(name=name, args=args):
                session.ask(question, nli_scores=scores)
                self.assertFalse(session.call(name, args)["ok"])
        self.assertEqual(called, [])

        session.ask(question, nli_scores=scores)
        self.assertEqual([tool["function"]["name"] for tool in session.openai_tools()], EXPECTED_TOOLS["test_results"])
        self.assertTrue(session.call("test_detail", '{"name":"result"}')["ok"])
        self.assertFalse(session.call("test_list", '{"name":"result"}')["ok"])
        self.assertEqual(called, [("test_detail", {"name": "result"})])

        session.ask(question, nli_scores=scores)
        del catalog["test_detail"]
        self.assertFalse(session.call("test_detail", '{"name":"result"}')["ok"])
        self.assertEqual(len(called), 1)
