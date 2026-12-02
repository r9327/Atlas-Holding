"""Advisory document inventory tests; no execution permission is conferred."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.ai_reading import (
    CORE, PROFILE, PROVIDERS, SPECIALIZED, TOOLS, ReadingError, inventory,
)


class ReadingInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        for path in (*CORE, *SPECIALIZED, *PROVIDERS.values()):
            self.write(path, "règle\n")
        self.write(PROFILE, json.dumps({
            "status": "advisory_only",
            "task_profiles": {
                "localized_fix": {"risk": "MEDIUM"},
                "structural": {"risk": "HIGH"},
            },
        }))
        self.sha = self.commit()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args], stderr=subprocess.PIPE,
        ).decode().strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def test_exact_snapshot_provider_and_no_authorization(self):
        self.write("AGENTS.md", "uncommitted")
        result = inventory(self.root, self.sha, "localized_fix",
                           ("holding/mcp_policy.py",), "claude")
        docs = {doc["path"]: doc for doc in result["documents"]}
        self.assertTrue(set((*CORE, *TOOLS, "CLAUDE.md")) <= docs.keys())
        self.assertNotIn(".github/copilot-instructions.md", docs)
        self.assertEqual(docs["AGENTS.md"]["sha256"],
                         hashlib.sha256("règle\n".encode()).hexdigest())
        self.assertEqual(docs["AGENTS.md"]["characters"], 6)
        self.assertEqual(docs["AGENTS.md"]["utf8_bytes"], 7)
        self.assertEqual(len(result["documents"]), len(docs))
        self.assertFalse(result["mutation_authorized"])
        self.assertIsNone(result["provider_tokens"])

    def test_unknown_and_glob_expand_not_authorize(self):
        for path in ("../outside", "holding/*.py", "new/unknown.py", "a\\b"):
            with self.subTest(path=path):
                result = inventory(self.root, self.sha, "localized_fix", (path,))
                self.assertFalse(result["scope_resolved"])
                self.assertTrue(set(SPECIALIZED) <= {
                    doc["path"] for doc in result["documents"]
                })

    def test_high_risk_and_multiscope(self):
        result = inventory(self.root, self.sha, "structural",
                           ("holding/engine.py", "config/tool_registry.json"))
        self.assertTrue(result["scope_resolved"])
        self.assertTrue(set(SPECIALIZED) <= {
            doc["path"] for doc in result["documents"]
        })

    def test_stale_head_and_missing_contract(self):
        self.write("AGENTS.md", "new")
        self.commit()
        self.assertFalse(inventory(self.root, self.sha, "localized_fix",
                                  ("holding/engine.py",))["head_matches"])
        (self.root / "AGENTS.md").unlink()
        missing = self.commit()
        with self.assertRaises(ReadingError):
            inventory(self.root, missing, "localized_fix", ("holding/engine.py",))

    def test_unknown_task_and_noncommit_rejected(self):
        for sha, task in ((self.sha, "unknown"), ("HEAD", "localized_fix")):
            with self.subTest(sha=sha, task=task), self.assertRaises(ReadingError):
                inventory(self.root, sha, task, ("holding/engine.py",))


if __name__ == "__main__":
    unittest.main()
