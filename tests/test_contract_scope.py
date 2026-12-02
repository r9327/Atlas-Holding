"""Contract routing is approved configuration, not roadmap or model authority."""
import unittest

from holding.contract_scope import parse_contract_routes, select_contract_paths
from holding.git_worktree import GitSafetyError


BASE = ("AGENTS.md",)


class ContractScopeTests(unittest.TestCase):
    def test_exact_route_and_case_sensitive_fallback(self):
        routes = parse_contract_routes({
            "something-else": {"patch_paths": ["data/"], "contracts": ["data.md"]},
            "Task1": {"patch_paths": ["src/", "DOC.md"], "contracts": ["ui.md"]},
        }, BASE)
        selected, route = select_contract_paths(BASE, routes, "Task1")
        self.assertEqual(selected, ("AGENTS.md", "ui.md"))
        self.assertTrue(route.covers("src/widgets/window.py"))
        self.assertTrue(route.covers("DOC.md"))
        self.assertFalse(route.covers("src2/code.py"))
        self.assertFalse(route.covers("doc.md"))
        self.assertFalse(route.covers("src/window.py."))
        self.assertFalse(route.covers("src/nul.py"))
        self.assertEqual(select_contract_paths(BASE, routes, "task1"),
                         (("AGENTS.md", "ui.md", "data.md"), None))

    def test_malformed_paths_and_duplicate_aliases_fail_closed(self):
        for raw in (
            {}, {"task": {"patch_paths": ["../path.py"], "contracts": ["docs.md"]}},
            {"task": {"patch_paths": ["src/*"], "contracts": ["docs.md"]}},
            {"task": {"patch_paths": ["src/aux.py"], "contracts": ["docs.md"]}},
            {"task": {"patch_paths": ["src/path.py."], "contracts": ["docs.md"]}},
            {"task": {"patch_paths": ["src/"], "contracts": ["agents.md"]}},
            {"task": {"patch_paths": ["src/"], "contracts": ["docs.md"]},
             "Task": {"patch_paths": ["src/"], "contracts": ["docs.md"]}},
        ):
            with self.subTest(raw=raw), self.assertRaises(GitSafetyError):
                parse_contract_routes(raw, BASE)
