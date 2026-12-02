"""Advisory document inventory tests; no execution permission is conferred."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import ai_reading
from tools.ai_reading import (
    CORE, PROFILE, PROVIDERS, SPECIALIZED, TOOLS, MAX_DOCUMENT, OPERATING_CONTRACT,
    ReadingError, inventory, verify_retrieval_receipt,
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
        self.write("holding/mcp_policy.py", "# fixture")
        self.write("holding/engine.py", "# fixture")
        self.write("ROADMAP.md", "# historical roadmap")
        self.write("docs/roadmap/ACTIVE.md", "# active lot\ncriteria")
        self.write(PROFILE, json.dumps({
            "schema_version": 1,
            "status": "advisory_only",
            "task_profiles": {
                "read_only": {"risk": "LOW"},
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
        self.assertTrue(result["head_matches"])
        self.assertFalse(result["worktree_clean"])
        self.assertFalse(result["mutation_authorized"])
        self.assertIsNone(result["provider_tokens"])

    def test_native_script_and_example_profile_routes_keep_full_contracts(self):
        paths = ("scripts/Run-HoldingLiveAcceptance.ps1", "examples/profiles/python-simple.json")
        for path in (*paths, "foreign/extra.py", "examples/unknown.py"):
            self.write(path, "fixture\n")
        sha = self.commit()
        for path in paths:
            with self.subTest(path=path):
                first = inventory(self.root, sha, "localized_fix", (path,), first_order=True)
                self.assertTrue(first["scope_resolved"])
                self.assertEqual(first["next_action"], {"kind": "READ_EXACT_SOURCE", "path": path})
                self.assertEqual(set(first["required_before_edit"]), set((*CORE, *SPECIALIZED)))
                self.assertEqual(first["selected_contract_texts"], "NOT_RETRIEVED")
                self.assertFalse(first["mutation_authorized"])
                full = inventory(self.root, sha, "localized_fix", (path,), receipt=True)
                self.assertTrue(full["scope_resolved"])
                self.assertEqual({d["path"] for d in full["documents"]}, set((*CORE, *SPECIALIZED)))
                self.assertFalse(full["retrieval_receipt"]["mutation_authorized"])
        for path in ("scripts/missing.ps1", "scripts/*.ps1", "foreign/extra.py", "examples/unknown.py"):
            with self.subTest(path=path):
                first = inventory(self.root, sha, "localized_fix", (path,), first_order=True)
                self.assertFalse(first["scope_resolved"])
                self.assertEqual(first["unresolved_paths"], [path])
                self.assertFalse(first["mutation_authorized"])

    def test_first_patch_rejects_binary_targets_and_non_utf8_patch(self):
        self.git("config", "core.autocrlf", "false")
        sources = {
            "holding/binary.dat": b"old\na\nb\nc\nd\n\x00binary\n",
            "holding/legacy.txt": b"old\na\nb\nc\nd\n\xfflegacy\n",
            "holding/text.txt": b"old\na\nb\nc\nd\n",
        }
        for path, data in sources.items():
            (self.root / path).write_bytes(data)
        sha = self.commit()
        self.git("remote", "add", "origin", "https://github.com/r9327/Atlas-Holding.git")
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "task"
            self.git("worktree", "add", "-b", "fixture-text-guard", str(work), sha)

            def apply(path, replacement=b"new"):
                diff = (f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
                        "@@ -1,4 +1,4 @@\n-old\n+").encode("ascii") + replacement + b"\n a\n b\n c\n"
                receipt = inventory(work, sha, "localized_fix", (path,), receipt=True)["retrieval_receipt"]
                return ai_reading.apply_first_patch(work, sha, "localized_fix", (path,),
                                                    json.dumps(receipt).encode("utf-8"), diff)

            for path, replacement in (("holding/binary.dat", b"new"),
                                      ("holding/legacy.txt", b"new"),
                                      ("holding/text.txt", b"\xff")):
                with self.subTest(path=path):
                    with self.assertRaises(ReadingError):
                        apply(path, replacement)
                    self.assertEqual((work / path).read_bytes(), sources[path])
                    self.assertFalse(subprocess.check_output(
                        ["git", "-C", str(work), "status", "--porcelain"]))
            with patch.object(ai_reading, "MAX_FIRST_PATCH_TARGET_BYTES", 4):
                with self.assertRaises(ReadingError):
                    apply("holding/text.txt")
            self.assertFalse(subprocess.check_output(
                ["git", "-C", str(work), "status", "--porcelain"]))
            result = apply("holding/text.txt", "nouveau é".encode("utf-8"))
            self.assertEqual(result["paths"], ["holding/text.txt"])
            self.assertEqual((work / "holding/text.txt").read_bytes(),
                             "nouveau é\na\nb\nc\nd\n".encode("utf-8"))
            self.assertEqual(subprocess.check_output(
                ["git", "-C", str(work), "status", "--porcelain"]), b"M  holding/text.txt\n")

    def test_receipt_is_bound_to_branch_and_worktree_without_exporting_paths(self):
        path = "holding/engine.py"
        self.git("config", "core.autocrlf", "false")
        self.write(path, "def answer():\n    return 41\n")
        sha = self.commit()
        self.git("remote", "add", "origin", "https://github.com/r9327/Atlas-Holding.git")
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp) / "a", Path(temp) / "b"
            self.git("worktree", "add", "-b", "fixture-a", str(a), sha)
            self.git("worktree", "add", "-b", "fixture-b", str(b), sha)
            def receipt(root):
                return inventory(root, sha, "localized_fix", (path,), receipt=True)["retrieval_receipt"]
            original = receipt(a)
            other = receipt(b)
            self.assertNotEqual(original["receipt_sha256"], other["receipt_sha256"])
            self.assertEqual(original["schema_version"], 2)
            self.assertEqual(original["workspace"]["branch_ref"], "refs/heads/fixture-a")
            self.assertRegex(original["workspace"]["worktree_sha256"], r"^[0-9a-f]{64}$")
            self.assertNotIn(str(a), json.dumps(original))
            diff = (b"diff --git a/holding/engine.py b/holding/engine.py\n"
                    b"--- a/holding/engine.py\n+++ b/holding/engine.py\n"
                    b"@@ -1,2 +1,2 @@\n def answer():\n-    return 41\n+    return 42\n")
            claimed = json.dumps(original).encode("utf-8")
            with self.assertRaises(ReadingError):
                ai_reading.apply_first_patch(b, sha, "localized_fix", (path,), claimed, diff)
            self.assertFalse(subprocess.check_output(["git", "-C", str(b), "status", "--porcelain"]))
            clone, copied = Path(temp) / "clone", Path(temp) / "copied"
            subprocess.run(["git", "clone", "--no-hardlinks", str(self.root), str(clone)],
                           check=True, capture_output=True)
            subprocess.run(["git", "-C", str(clone), "remote", "set-url", "origin",
                            "https://github.com/r9327/Atlas-Holding.git"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(clone), "worktree", "add", "-b", "fixture-a",
                            str(copied), sha], check=True, capture_output=True)
            copied_receipt = receipt(copied)
            self.assertEqual(copied_receipt["workspace"]["branch_ref"], original["workspace"]["branch_ref"])
            self.assertNotEqual(copied_receipt["workspace"]["worktree_sha256"], original["workspace"]["worktree_sha256"])
            with self.assertRaises(ReadingError):
                ai_reading.apply_first_patch(copied, sha, "localized_fix", (path,), claimed, diff)
            self.assertFalse(subprocess.check_output(["git", "-C", str(copied), "status", "--porcelain"]))
            subprocess.run(["git", "-C", str(a), "branch", "-m", "fixture-renamed"],
                           check=True, capture_output=True)
            with self.assertRaises(ReadingError):
                ai_reading.apply_first_patch(a, sha, "localized_fix", (path,), claimed, diff)
            self.assertFalse(subprocess.check_output(["git", "-C", str(a), "status", "--porcelain"]))
            renewed = receipt(a)
            self.assertEqual(renewed["workspace"]["worktree_sha256"], original["workspace"]["worktree_sha256"])
            result = ai_reading.apply_first_patch(a, sha, "localized_fix", (path,),
                                                  json.dumps(renewed).encode("utf-8"), diff)
            self.assertEqual(result["branch"], "fixture-renamed")
            self.assertIn(b"return 42", (a / path).read_bytes())

    def test_unknown_and_glob_expand_not_authorize(self):
        for path in ("../outside", "holding/*.py", "new/unknown.py", "holding/new.py", "holding", "a\\b"):
            with self.subTest(path=path):
                result = inventory(self.root, self.sha, "localized_fix", (path,))
                self.assertFalse(result["scope_resolved"])
                self.assertEqual(result["unresolved_paths"], [path])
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

    def test_read_only_direct_contract_has_narrow_route(self):
        result = inventory(self.root, self.sha, "read_only",
                           ("docs/LOCAL_MCP.md",))
        self.assertTrue(result["scope_resolved"])
        self.assertTrue(result["worktree_clean"])
        self.assertEqual({doc["path"] for doc in result["documents"]},
                         set((*CORE, *TOOLS)))
        changed = inventory(self.root, self.sha, "localized_fix",
                            ("docs/LOCAL_MCP.md",))
        self.assertEqual({doc["path"] for doc in changed["documents"]},
                         set((*CORE, *SPECIALIZED)))

    def test_regular_documentation_is_a_known_scope_without_promoting_it_to_contract(self):
        for path in ("README.md", "docs/tutorial/user-guide.md", "foreign/extra.md"):
            self.write(path, "# source, not a normative contract")
        sha = self.commit()
        for path in ("README.md", "docs/tutorial/user-guide.md"):
            with self.subTest(path=path):
                result = inventory(self.root, sha, "localized_fix", (path,), receipt=True)
                self.assertTrue(result["scope_resolved"])
                self.assertNotIn(path, [d["path"] for d in result["documents"]])
                self.assertTrue(set(SPECIALIZED) <= {d["path"] for d in result["documents"]})
                self.assertFalse(result["mutation_authorized"])
        unknown = inventory(self.root, sha, "localized_fix", ("foreign/extra.md",))
        self.assertFalse(unknown["scope_resolved"])
        self.assertEqual(unknown["unresolved_paths"], ["foreign/extra.md"])

    def test_explicit_provider_contract_is_not_omitted(self):
        result = inventory(self.root, self.sha, "read_only",
                           ("CLAUDE.md",), "copilot")
        self.assertEqual({doc["path"] for doc in result["documents"]},
                         set((*CORE, *PROVIDERS.values())))

    def test_boolean_schema_version_rejected(self):
        profile = json.loads((self.root / PROFILE).read_text(encoding="utf-8"))
        profile["schema_version"] = True
        self.write(PROFILE, json.dumps(profile))
        invalid = self.commit()
        with self.assertRaises(ReadingError):
            inventory(self.root, invalid, "read_only", ("AGENTS.md",))

    def test_replacement_ref_cannot_change_snapshot(self):
        self.write("AGENTS.md", "replacement")
        new = self.commit()
        self.git("replace", self.sha, new)
        result = inventory(self.root, self.sha, "localized_fix",
                           ("holding/engine.py",))
        doc = next(d for d in result["documents"] if d["path"] == "AGENTS.md")
        self.assertEqual(doc["sha256"],
                         hashlib.sha256("règle\n".encode()).hexdigest())

    def test_nonregular_and_oversized_contract_rejected(self):
        self.write("AGENTS.md", "x" * (MAX_DOCUMENT + 1))
        oversized = self.commit()
        with self.assertRaises(ReadingError):
            inventory(self.root, oversized, "localized_fix", ("holding/engine.py",))
        blob = self.git("rev-parse", self.sha + ":AGENTS.md")
        self.git("update-index", "--cacheinfo", "120000," + blob + ",AGENTS.md")
        self.git("commit", "-qm", "symlink fixture")
        with self.assertRaises(ReadingError):
            inventory(self.root, self.git("rev-parse", "HEAD"), "localized_fix",
                      ("holding/engine.py",))

    def test_stale_head_and_missing_contract(self):
        self.write("AGENTS.md", "new")
        self.commit()
        self.assertFalse(inventory(self.root, self.sha, "localized_fix",
                                  ("holding/engine.py",))["head_matches"])
        (self.root / "AGENTS.md").unlink()
        missing = self.commit()
        with self.assertRaises(ReadingError):
            inventory(self.root, missing, "localized_fix", ("holding/engine.py",))

    def test_bootstrap_full_contracts_and_measurements(self):
        result = inventory(self.root, self.sha, "localized_fix",
                           ("holding/engine.py",), "claude",
                           bootstrap=True, include_contracts=True)
        preview = result["bootstrap"]
        self.assertIn(self.sha, preview["text"])
        self.assertEqual(preview["preview_characters"], len(preview["text"]))
        self.assertEqual(preview["preview_utf8_bytes"], len(preview["text"].encode("utf-8")))
        self.assertEqual(preview["declared_provider_entry_characters"], 6)
        self.assertEqual(preview["initial_preview_with_declared_entry_characters"],
                         len(preview["text"]) + 6)
        self.assertEqual(preview["preview_plus_unique_contracts_characters"],
                         len(preview["text"]) + result["selected_document_characters"])
        self.assertEqual(preview["provider_injection"], "NOT_OBSERVED")
        self.assertEqual(preview["contract_coverage"], "NOT_VERIFIED")
        self.assertFalse(preview["mutation_authorized"])
        self.assertEqual(set(result["contract_texts"]),
                         {doc["path"] for doc in result["documents"]})
        for doc in result["documents"]:
            content = result["contract_texts"][doc["path"]]
            self.assertEqual(hashlib.sha256(content.encode("utf-8")).hexdigest(),
                             doc["sha256"])
            self.assertIn(doc["path"], preview["text"])
        self.assertEqual(result["contract_texts"]["AGENTS.md"], "règle\n")

    def test_bootstrap_budget_does_not_truncate_scope_or_rules(self):
        # Unresolved long paths are data, not a way to narrow authority.
        for count, expected in ((3500, "ABOVE_TARGET"), (6000, "ALERT")):
            with self.subTest(count=count):
                path = "unknown/" + "x" * count
                result = inventory(self.root, self.sha, "read_only", (path,),
                                   bootstrap=True, include_contracts=True)
                preview = result["bootstrap"]
                self.assertEqual(preview["budget"], expected)
                self.assertTrue(preview["budget_reason"])
                self.assertIn(path, preview["text"])
                self.assertIn("lecture seule", preview["text"])
                self.assertFalse(result["scope_resolved"])
                self.assertTrue(set(SPECIALIZED) <= result["contract_texts"].keys())

    def test_bootstrap_flags_dirty_or_stale_snapshot(self):
        self.write("AGENTS.md", "modified")
        dirty = inventory(self.root, self.sha, "read_only", ("AGENTS.md",),
                          bootstrap=True, include_contracts=True)
        self.assertIn("diagnostic requis", dirty["bootstrap"]["text"])
        self.assertEqual(dirty["contract_texts"]["AGENTS.md"], "règle\n")
        self.commit()
        stale = inventory(self.root, self.sha, "read_only", ("AGENTS.md",),
                          bootstrap=True)
        self.assertFalse(stale["head_matches"])
        self.assertIn("diagnostic requis", stale["bootstrap"]["text"])

    def test_default_does_not_export_text_or_preview(self):
        result = inventory(self.root, self.sha, "read_only", ("AGENTS.md",))
        self.assertNotIn("contract_texts", result)
        self.assertNotIn("bootstrap", result)
        self.assertNotIn("comparison", result)
        self.assertNotIn("retrieval_receipt", result)

    def test_compare_blob_changes_without_reusing_authority(self):
        previous = self.sha
        self.write("AGENTS.md", "updated")
        current = self.commit()
        result = inventory(self.root, current, "localized_fix", ("holding/engine.py",),
                           previous_sha=previous, include_contracts=True)
        comparison = result["comparison"]
        entries = {item["path"]: item for item in comparison["contracts"]}
        self.assertEqual(comparison["previous_commit"], previous)
        self.assertEqual(entries["AGENTS.md"]["status"], "CHANGED_BLOB")
        self.assertEqual(entries["AI_ENTRYPOINT.md"]["status"], "UNCHANGED_BLOB")
        self.assertEqual(entries["AGENTS.md"]["current_blob_sha"],
                         self.git("rev-parse", current + ":AGENTS.md"))
        self.assertEqual(entries["AGENTS.md"]["previous_blob_sha"],
                         self.git("rev-parse", previous + ":AGENTS.md"))
        self.assertFalse(comparison["previous_scope_verified"])
        self.assertFalse(comparison["previous_reading_verified"])
        self.assertFalse(comparison["reading_reuse_authorized"])
        self.assertFalse(comparison["proof_reuse_authorized"])
        self.assertEqual(result["contract_texts"]["AGENTS.md"], "updated")

    def test_compare_new_contract_and_invalid_previous_commit(self):
        (self.root / "AGENTS.md").unlink()
        previous = self.commit()
        self.write("AGENTS.md", "restored")
        current = self.commit()
        report = inventory(self.root, current, "read_only", ("AGENTS.md",),
                           previous_sha=previous)
        entry = next(item for item in report["comparison"]["contracts"]
                     if item["path"] == "AGENTS.md")
        self.assertEqual(entry["status"], "MISSING_OR_NONREGULAR_BEFORE")
        self.assertIsNone(entry["previous_blob_sha"])
        for invalid in ("HEAD", "0" * 40):
            with self.subTest(invalid=invalid), self.assertRaises(ReadingError):
                inventory(self.root, current, "read_only", ("AGENTS.md",),
                          previous_sha=invalid)

    def test_compare_same_commit_is_not_reading_proof(self):
        report = inventory(self.root, self.sha, "read_only", ("AGENTS.md",),
                           previous_sha=self.sha)
        comparison = report["comparison"]
        self.assertTrue(all(item["status"] == "UNCHANGED_BLOB"
                            for item in comparison["contracts"]))
        self.assertFalse(comparison["reading_reuse_authorized"])
        self.assertFalse(comparison["proof_reuse_authorized"])

    def test_batch_reads_unique_blobs_and_bounds_git_calls(self):
        with patch.object(ai_reading, "_git", wraps=ai_reading._git) as calls:
            result = inventory(self.root, self.sha, "localized_fix",
                               ("holding/engine.py",), previous_sha=self.sha,
                               include_contracts=True)
        self.assertEqual(len(result["documents"]), len(set((*CORE, *SPECIALIZED))))
        batches = [call for call in calls.call_args_list
                   if call.args[1:] == ("cat-file", "--batch")]
        # Profile and all remaining identical fixture blobs require two reads.
        self.assertEqual(len(batches), 2)
        self.assertTrue(all(len(call.kwargs["stdin"].splitlines()) == 1
                            for call in batches))
        self.assertLessEqual(calls.call_count, 13)

    def test_batch_corruption_fails_closed(self):
        original = ai_reading._git

        def corrupted(root, *args, **kwargs):
            result = original(root, *args, **kwargs)
            if args == ("cat-file", "--batch"):
                index = result.index(b"\n") + 1
                return result[:index] + bytes([result[index] ^ 1]) + result[index + 1:]
            return result

        with patch.object(ai_reading, "_git", side_effect=corrupted):
            with self.assertRaisesRegex(ReadingError, "Contract object mismatch"):
                inventory(self.root, self.sha, "read_only", ("AGENTS.md",))

    def test_batch_preserves_distinct_contents_and_order(self):
        self.write("AGENTS.md", "first\nsecond\n")
        self.write("AI_ENTRYPOINT.md", "different é")
        sha = self.commit()
        report = inventory(self.root, sha, "localized_fix", ("holding/engine.py",),
                           include_contracts=True)
        self.assertEqual(report["contract_texts"]["AGENTS.md"], "first\nsecond\n")
        self.assertEqual(report["contract_texts"]["AI_ENTRYPOINT.md"], "different é")
        self.assertEqual(list(report["contract_texts"]),
                         [doc["path"] for doc in report["documents"]])

    def test_explicit_lot_is_included_without_historical_roadmap(self):
        lot = "docs/roadmap/ACTIVE.md"
        report = inventory(self.root, self.sha, "localized_fix", ("holding/engine.py",),
                           lot_paths=(lot, lot), include_contracts=True, bootstrap=True)
        self.assertEqual(report["lot_paths"], [lot])
        self.assertEqual(report["lot_context"], "EXPLICIT_DOCUMENTS")
        self.assertEqual(report["contract_texts"][lot], "# active lot\ncriteria")
        self.assertIn(lot, report["bootstrap"]["text"])
        self.assertNotIn("ROADMAP.md", report["contract_texts"])
        self.assertEqual(report["contract_coverage"], "NOT_VERIFIED")
        self.assertFalse(report["mutation_authorized"])

    def test_explicit_roadmap_scope_and_other_provider_on_mutation(self):
        report = inventory(self.root, self.sha, "localized_fix",
                           ("ROADMAP.md", "CLAUDE.md"), "copilot",
                           include_contracts=True)
        self.assertTrue(report["scope_resolved"])
        self.assertEqual(report["contract_texts"]["ROADMAP.md"], "# historical roadmap")
        self.assertTrue(set(PROVIDERS.values()) <= report["contract_texts"].keys())

    def test_invalid_lot_fails_closed(self):
        for path in ("../ROADMAP.md", "holding/engine.py", "docs/roadmap/*.md",
                     "docs/roadmap/MISSING.md", "docs/roadmap/ACTIVE.md/",
                     "docs/roadmap/ACTIVE.md\x00"):
            with self.subTest(path=path), self.assertRaises(ReadingError):
                inventory(self.root, self.sha, "read_only", ("AGENTS.md",), lot_paths=(path,))
        blob = self.git("rev-parse", self.sha + ":docs/roadmap/ACTIVE.md")
        self.git("update-index", "--cacheinfo", "120000," + blob + ",docs/roadmap/ACTIVE.md")
        self.git("commit", "-qm", "symlink fixture")
        with self.assertRaises(ReadingError):
            inventory(self.root, self.git("rev-parse", "HEAD"), "read_only", ("AGENTS.md",),
                      lot_paths=("docs/roadmap/ACTIVE.md",))

    def test_scope_batch_and_bounds(self):
        paths = ("holding/engine.py", "holding/mcp_policy.py", "holding/new.py")
        with patch.object(ai_reading, "_git", wraps=ai_reading._git) as calls:
            report = inventory(self.root, self.sha, "localized_fix", paths)
        self.assertEqual(report["unresolved_paths"], ["holding/new.py"])
        self.assertEqual(sum(call.args[-3:] == paths for call in calls.call_args_list), 1)
        for invalid in (("holding/engine.py",) * 65, ("x" * 8193,)):
            with self.assertRaises(ReadingError):
                inventory(self.root, self.sha, "read_only", invalid)

    def test_retrieval_receipt_sections_cover_exact_bytes(self):
        content = "préface\r\n# Titre\r\nligne é\r\n```md\n## faux\n```\n## Suite\nfin"
        self.write("AGENTS.md", content)
        sha = self.commit()
        report = inventory(self.root, sha, "read_only", ("AGENTS.md",),
                           receipt=True, include_contracts=True)
        receipt = report["retrieval_receipt"]
        for doc in receipt["documents"]:
            raw = report["contract_texts"][doc["path"]].encode("utf-8")
            chunks = []
            offset = 0
            for section in doc["sections"]:
                self.assertEqual(section["start_byte"], offset)
                chunk = raw[offset:section["end_byte"]]
                self.assertEqual(hashlib.sha256(chunk).hexdigest(), section["sha256"])
                chunks.append(chunk)
                offset = section["end_byte"]
            self.assertEqual(b"".join(chunks), raw)
        agents = next(doc for doc in receipt["documents"] if doc["path"] == "AGENTS.md")
        self.assertEqual([x["heading"] for x in agents["sections"]],
                         [None, "# Titre", "## Suite"])
        self.assertEqual(agents["sections"][-1]["last_line"], 8)
        profile = next(doc for doc in receipt["documents"] if doc["path"] == PROFILE)
        self.assertEqual(len(profile["sections"]), 1)

    def test_retrieval_receipt_digest_binds_scope_and_state(self):
        args = (self.root, self.sha, "read_only", ("AGENTS.md",))
        first = inventory(*args, receipt=True)["retrieval_receipt"]
        second = inventory(*args, receipt=True)["retrieval_receipt"]
        self.assertEqual(first, second)
        digest = first["receipt_sha256"]
        payload = {key: value for key, value in first.items() if key != "receipt_sha256"}
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True).encode("ascii")
        self.assertEqual(digest, hashlib.sha256(encoded).hexdigest())
        different = inventory(self.root, self.sha, "read_only", ("AI_ENTRYPOINT.md",),
                              receipt=True)["retrieval_receipt"]
        self.assertNotEqual(digest, different["receipt_sha256"])
        self.write("AGENTS.md", "dirty")
        dirty = inventory(*args, receipt=True)["retrieval_receipt"]
        self.assertFalse(dirty["worktree_clean"])
        self.assertNotEqual(digest, dirty["receipt_sha256"])
        self.assertEqual(dirty["agent_reading"], "NOT_VERIFIED")
        self.assertEqual(dirty["authorization_context"], "NOT_VERIFIED")
        self.assertEqual(dirty["runtime_preflight"], "NOT_RUN")
        self.assertFalse(dirty["mutation_authorized"])

    def test_retrieval_receipt_keeps_duplicate_headings_and_lot(self):
        lot = "docs/roadmap/ACTIVE.md"
        self.write(lot, "# Lot\n## Critères\na\n## Critères\nb\n")
        sha = self.commit()
        report = inventory(self.root, sha, "localized_fix", ("holding/engine.py",),
                           receipt=True, lot_paths=(lot,))
        receipt = report["retrieval_receipt"]
        self.assertEqual(receipt["lot_paths"], [lot])
        doc = next(doc for doc in receipt["documents"] if doc["path"] == lot)
        self.assertEqual([x["heading"] for x in doc["sections"]],
                         ["# Lot", "## Critères", "## Critères"])
        self.assertNotEqual(doc["sections"][1]["sha256"], doc["sections"][2]["sha256"])
        self.assertNotIn("contract_texts", report)

    def test_bootstrap_distinguishes_active_entry_from_preview(self):
        self.write("AGENTS.md", "règle\n" * 1700)
        sha = self.commit()
        report = inventory(self.root, sha, "read_only", ("AGENTS.md",),
                           bootstrap=True, provider="claude", previous_sha=self.sha)
        preview = report["bootstrap"]
        self.assertEqual(preview["budget"], "WITHIN_TARGET")
        self.assertEqual(preview["active_entry_budget"], "ALERT")
        self.assertEqual(preview["active_agents_characters"], 10200)
        self.assertEqual(preview["active_agents_utf8_bytes"], 11900)
        self.assertEqual(preview["preview_plus_active_agents_and_declared_entry_characters"],
                         preview["preview_characters"] + 10200 + 6)
        self.assertEqual(preview["preview_plus_active_agents_and_declared_entry_utf8_bytes"],
                         preview["preview_utf8_bytes"] + 11900 + 7)
        self.assertIn(self.sha, preview["text"])
        self.assertIn("Aucune lecture, permission ni preuve transférée", preview["text"])
        self.assertEqual(preview["provider_injection"], "NOT_OBSERVED")
        self.assertTrue(preview["active_entry_budget_reason"])

    def test_section_index_limit_preserves_all_bytes(self):
        for content in ("## heading\n" * 140, "## " + "é" * 150 + "\ntext"):
            with self.subTest(length=len(content)):
                self.write("AGENTS.md", content)
                sha = self.commit()
                report = inventory(self.root, sha, "read_only", ("AGENTS.md",), receipt=True)
                doc = next(doc for doc in report["retrieval_receipt"]["documents"]
                           if doc["path"] == "AGENTS.md")
                self.assertEqual(doc["section_index_mode"], "WHOLE_DOCUMENT_INDEX_LIMIT")
                self.assertEqual(len(doc["sections"]), 1)
                section = doc["sections"][0]
                self.assertEqual(section["start_byte"], 0)
                self.assertEqual(section["end_byte"], len(content.encode("utf-8")))
                self.assertEqual(section["sha256"], doc["sha256"])

    def test_retrieval_verification_recomputes_pinned_scope(self):
        args = (self.root, self.sha, "read_only", ("AGENTS.md",))
        report = inventory(*args, receipt=True)["retrieval_receipt"]
        claimed = json.dumps(report).encode("utf-8")
        self.assertIsNone(verify_retrieval_receipt(*args, claimed))
        with self.assertRaises(ReadingError):
            verify_retrieval_receipt(self.root, self.sha, "read_only", ("AI_ENTRYPOINT.md",), claimed)
        report["mutation_authorized"] = True
        payload = {key: value for key, value in report.items() if key != "receipt_sha256"}
        report["receipt_sha256"] = hashlib.sha256(ai_reading._canonical_receipt(payload)).hexdigest()
        with self.assertRaises(ReadingError):
            verify_retrieval_receipt(*args, json.dumps(report).encode("utf-8"))
        self.write("AGENTS.md", "changed worktree")
        with self.assertRaises(ReadingError):
            verify_retrieval_receipt(*args, claimed)

    def test_retrieval_verification_rejects_malformed_input(self):
        args = (self.root, self.sha, "read_only", ("AGENTS.md",))
        for claimed in (b"", b"[]", b'{"a":1,"a":2}', b'{"a":NaN}', b"\xff"):
            with self.subTest(claimed=claimed), self.assertRaises(ReadingError):
                verify_retrieval_receipt(*args, claimed)
        with patch.object(ai_reading, "MAX_RECEIPT_BYTES", 16):
            with self.assertRaises(ReadingError):
                verify_retrieval_receipt(*args, b" " * 17)

    def receipt_cli(self, *args, supplied=b"", sha=None, path="holding/engine.py",
                    root=None, task="localized_fix"):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c",
             "from pathlib import Path; import sys; from tools import ai_reading as cli; "
             "cli.ROOT = Path(sys.argv.pop(1)); raise SystemExit(cli.main())",
             str(root or self.root), "--sha", sha or self.sha, "--task", task,
             "--path", path, "--lot", "docs/roadmap/ACTIVE.md", *args],
            cwd=Path(ai_reading.__file__).resolve().parents[1],
            input=supplied, capture_output=True, timeout=15)

    def test_first_order_routes_a_real_source_without_loading_contract_contents(self):
        scope = ("holding/engine.py",)
        lots = ("docs/roadmap/ACTIVE.md",)
        with patch.object(ai_reading, "_git", wraps=ai_reading._git) as calls:
            plan = inventory(self.root, self.sha, "localized_fix", scope, "claude",
                             lot_paths=lots, first_order=True)
        self.assertEqual(plan["next_action"],
                         {"kind": "READ_EXACT_SOURCE", "path": scope[0]})
        self.assertEqual(plan["kind"], "FIRST_ORDER_READ_ONLY")
        self.assertTrue(plan["scope_resolved"])
        self.assertFalse(plan["mutation_authorized"])
        self.assertNotIn("contract_texts", plan)
        self.assertNotIn("retrieval_receipt", plan)
        full = inventory(self.root, self.sha, "localized_fix", scope, "claude",
                         lot_paths=lots)
        self.assertEqual(plan["required_before_edit"],
                         [doc["path"] for doc in full["documents"]])
        batches = [call for call in calls.call_args_list
                   if call.args[1:] == ("cat-file", "--batch")]
        self.assertEqual(len(batches), 1)
        self.assertEqual(batches[0].kwargs["stdin"].splitlines(),
                         [self.git("rev-parse", self.sha + ":" + PROFILE).encode("ascii")])

    def test_first_order_resume_compares_rules_without_retrieving_texts(self):
        restored = "docs/QUALITY_RELEASE_GATES.md"
        (self.root / restored).unlink()
        previous = self.commit()
        self.write(restored, "restored")
        self.write("AGENTS.md", "updated")
        current = self.commit()
        scope = ("holding/engine.py",)
        lots = ("docs/roadmap/ACTIVE.md",)
        with patch.object(ai_reading, "_git", wraps=ai_reading._git) as calls:
            plan = inventory(self.root, current, "localized_fix", scope,
                             lot_paths=lots, first_order=True, previous_sha=previous)
        self.assertTrue(plan["scope_resolved"])
        self.assertFalse(plan["mutation_authorized"])
        self.assertEqual(plan["selected_contract_texts"], "NOT_RETRIEVED")
        comparison = plan["comparison"]
        self.assertEqual(comparison["previous_commit"], previous)
        self.assertEqual(comparison["changed_paths"], ["AGENTS.md"])
        self.assertEqual(comparison["missing_or_nonregular_before"], [restored])
        self.assertEqual(comparison["unchanged_count"], len(plan["required_before_edit"]) - 2)
        self.assertNotIn("contracts", comparison)
        for field in ("previous_scope_verified", "previous_reading_verified",
                      "reading_reuse_authorized", "proof_reuse_authorized"):
            self.assertFalse(comparison[field])
        batches = [call for call in calls.call_args_list
                   if call.args[1:] == ("cat-file", "--batch")]
        self.assertEqual(len(batches), 1)
        self.assertEqual(batches[0].kwargs["stdin"].splitlines(),
                         [self.git("rev-parse", current + ":" + PROFILE).encode("ascii")])
        cli = self.receipt_cli("--first-order", "--previous-sha", previous, sha=current)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual(json.loads(cli.stdout)["comparison"], comparison)
        self.assertLess(len(cli.stdout), 3000)
        (self.root / OPERATING_CONTRACT).unlink()
        missing = self.commit()
        blocked = self.receipt_cli("--first-order", "--previous-sha", current, sha=missing)
        self.assertEqual(blocked.returncode, 2)
        self.assertIn(OPERATING_CONTRACT, json.loads(blocked.stdout)["missing_contracts"])
        with self.assertRaises(ReadingError):
            inventory(self.root, missing, "localized_fix", scope,
                      first_order=True, previous_sha="HEAD")

    def test_first_order_cli_reports_blockers_and_keep_diagnosis_read_only(self):
        clean = self.receipt_cli("--first-order")
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertLess(len(clean.stdout), 2000)
        self.assertEqual(json.loads(clean.stdout)["next_action"]["kind"], "READ_EXACT_SOURCE")
        conflicting = self.receipt_cli("--first-order", "--include-contracts")
        self.assertEqual(conflicting.returncode, 2)
        self.assertFalse(conflicting.stdout)
        unknown = self.receipt_cli("--first-order", path="missing.py")
        self.assertEqual(unknown.returncode, 2)
        self.assertEqual(json.loads(unknown.stdout)["next_action"]["kind"],
                         "LOCATE_SCOPE_READ_ONLY")
        self.write("untracked.md", "dirty")
        dirty = self.receipt_cli("--first-order")
        self.assertEqual(dirty.returncode, 2)
        self.assertEqual(json.loads(dirty.stdout)["next_action"]["kind"],
                         "INSPECT_WORKTREE_DIFF_READ_ONLY")
        self.commit()
        stale = self.receipt_cli("--first-order")
        self.assertEqual(stale.returncode, 2)
        self.assertEqual(json.loads(stale.stdout)["next_action"]["kind"],
                         "RECHECK_CANDIDATE_SHA")
        (self.root / OPERATING_CONTRACT).unlink()
        sha = self.commit()
        missing = self.receipt_cli("--first-order", sha=sha)
        self.assertEqual(missing.returncode, 2)
        data = json.loads(missing.stdout)
        self.assertEqual(data["missing_contracts"], [OPERATING_CONTRACT])
        self.assertEqual(data["next_action"]["kind"], "RESOLVE_MISSING_CONTRACTS_READ_ONLY")
        self.assertFalse(data["mutation_authorized"])

    def test_cli_verifies_a_standalone_receipt_without_granting_write(self):
        emitted = self.receipt_cli("--receipt-only")
        self.assertEqual(emitted.returncode, 0, emitted.stderr)
        receipt = json.loads(emitted.stdout)
        self.assertNotIn("contract_texts", receipt)
        verified = self.receipt_cli("--verify-receipt", supplied=emitted.stdout)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        result = json.loads(verified.stdout)
        self.assertEqual(result["receipt_sha256"], receipt["receipt_sha256"])
        self.assertEqual(result["retrieval_comparison"], "MATCHED")
        self.assertEqual(result["runtime_preflight"], "NOT_RUN")
        self.assertFalse(result["mutation_authorized"])
        for supplied, path in (
                (emitted.stdout, "holding/mcp_policy.py"),
                (b'{"injected":true}', "holding/engine.py"),
                (b" " * (ai_reading.MAX_RECEIPT_BYTES + 2), "holding/engine.py")):
            with self.subTest(path=path, size=len(supplied)):
                blocked = self.receipt_cli("--verify-receipt", supplied=supplied,
                                           path=path)
                self.assertEqual(blocked.returncode, 2)
                self.assertEqual(blocked.stdout, b"")

    def test_cli_blocks_even_a_matching_dirty_or_unknown_receipt(self):
        for path in ("missing.py", "holding/engine.py"):
            if path == "holding/engine.py":
                self.write("untracked.md", "dirty")
            emitted = self.receipt_cli("--receipt-only", path=path)
            self.assertEqual(emitted.returncode, 2)
            matching = self.receipt_cli("--verify-receipt", path=path,
                                        supplied=emitted.stdout)
            self.assertEqual(matching.returncode, 2)
            self.assertIn(b"clean exact HEAD and resolved scope", matching.stderr)

    def first_patch_fixture(self):
        for name in ("engine", "mcp_policy"):
            self.write(f"holding/{name}.py", "def answer():\n    return 41\n")
        sha = self.commit()
        self.git("remote", "add", "origin", "https://github.com/r9327/Atlas-Holding.git")
        run = tempfile.TemporaryDirectory()
        self.addCleanup(run.cleanup)
        loc = Path(run.name)
        work = loc / "task"
        self.git("worktree", "add", "-b", "fixture-guard", str(work), sha)
        receipt = self.receipt_cli("--receipt-only", sha=sha, root=work)
        self.assertEqual(receipt.returncode, 0, receipt.stderr)
        receipt_file = loc / "receipt.json"
        receipt_file.write_bytes(receipt.stdout)
        return work, sha, receipt_file

    @staticmethod
    def answer_patch(path="holding/engine.py"):
        return (f"diff --git a/{path} b/{path}\n"
                f"--- a/{path}\n+++ b/{path}\n"
                "@@ -1,2 +1,2 @@\n def answer():\n-    return 41\n+    return 42\n"
                ).encode("ascii")

    def test_guarded_first_patch_applies_and_stages_only_the_exact_bugfix(self):
        work, sha, receipt_file = self.first_patch_fixture()
        patch = self.answer_patch()
        # Same tiny fix through raw Git in a distinct fixture worktree (A).
        ref = work.parent / "control"
        self.git("worktree", "add", "-b", "fixture-control", str(ref), sha)
        subprocess.run(["git", "-C", str(ref), "apply", "--index", "-"],
                       input=patch, capture_output=True, check=True)
        # Now through the gated entry point (B), with identical scope.
        result = self.receipt_cli("--guarded-patch", str(receipt_file), supplied=patch,
                                  sha=sha, root=work)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["kind"], "FIRST_PATCH_APPLIED_AND_STAGED")
        self.assertEqual(receipt["commit"], sha)
        self.assertEqual(receipt["paths"], ["holding/engine.py"])
        self.assertEqual(receipt["certification"], "NOT_RUN")
        for root in (work, ref):
            status = subprocess.check_output(
                ["git", "-C", str(root), "status", "--porcelain"],
                text=True).strip("\n")
            self.assertEqual(status, "M  holding/engine.py")
            check = subprocess.run(
                [sys.executable, "-B", "-c",
                 "from holding.engine import answer; assert answer() == 42"],
                cwd=root, capture_output=True)
            self.assertEqual(check.returncode, 0, check.stderr)
        self.assertEqual((work / "holding/engine.py").read_bytes(),
                         (ref / "holding/engine.py").read_bytes())
        replay = self.receipt_cli("--guarded-patch", str(receipt_file), supplied=patch,
                                  sha=sha, root=work)
        self.assertEqual(replay.returncode, 2)

    def test_first_patch_refuses_modified_receipt_out_of_scope_and_tree_changes(self):
        work, sha, receipt_file = self.first_patch_fixture()
        claimed = receipt_file.read_bytes()
        invalid = json.loads(claimed)
        invalid["documents"].pop()
        receipt_file.write_text(json.dumps(invalid), encoding="utf-8")
        blocked = self.receipt_cli("--guarded-patch", str(receipt_file),
                                    supplied=self.answer_patch(), sha=sha, root=work)
        self.assertEqual(blocked.returncode, 2)
        receipt_file.write_bytes(claimed)
        out_of_scope = self.answer_patch() + self.answer_patch("holding/mcp_policy.py")
        added = (b"diff --git a/holding/new.py b/holding/new.py\nnew file mode 100644\n"
                 b"--- /dev/null\n+++ b/holding/new.py\n@@ -0,0 +1 @@\n+x=1\n")
        mode = (b"diff --git a/holding/engine.py b/holding/engine.py\n"
                b"old mode 100644\nnew mode 100755\n")
        for name, patch in (("mixed scope", out_of_scope), ("add", added), ("mode", mode)):
            with self.subTest(name=name):
                blocked = self.receipt_cli("--guarded-patch", str(receipt_file),
                                            supplied=patch, sha=sha, root=work)
                self.assertEqual(blocked.returncode, 2)
                self.assertFalse(blocked.stdout)
        self.assertFalse(subprocess.check_output(
            ["git", "-C", str(work), "status", "--porcelain"]))
        self.assertIn("return 41", (work / "holding/engine.py").read_text())

    def test_first_patch_rejects_stale_sha_and_the_primary_checkout(self):
        work, sha, receipt_file = self.first_patch_fixture()
        for root in (self.root, work):
            if root == work:
                subprocess.run(["git", "-C", str(work), "commit", "--allow-empty",
                                "-m", "fresh HEAD"], check=True, capture_output=True)
            blocked = self.receipt_cli("--guarded-patch", str(receipt_file),
                                        supplied=self.answer_patch(), sha=sha, root=root)
            self.assertEqual(blocked.returncode, 2)
            self.assertFalse(subprocess.check_output(
                ["git", "-C", str(root), "status", "--porcelain"]))

    def test_guarded_patch_cannot_run_a_read_only_task(self):
        work, sha, receipt_file = self.first_patch_fixture()
        blocked = self.receipt_cli("--guarded-patch", str(receipt_file),
                                    supplied=self.answer_patch(), sha=sha, root=work,
                                    task="read_only")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn(b"does not permit", blocked.stderr)

    def test_git_environment_cannot_redirect_snapshot(self):
        other = self.root / "other"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        with patch.dict(os.environ, {
            "GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other),
            "GIT_INDEX_FILE": str(other / "missing-index"),
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.bare",
            "GIT_CONFIG_VALUE_0": "true",
        }):
            result = inventory(self.root, self.sha, "read_only", ("AGENTS.md",))
        self.assertEqual(result["commit"], self.sha)
        self.assertTrue(result["head_matches"])
        self.assertFalse(result["mutation_authorized"])

    def test_worktree_root_must_be_exact(self):
        with self.assertRaisesRegex(ReadingError, "Requested root"):
            inventory(self.root / "holding", self.sha, "read_only", ("AGENTS.md",))

    def test_git_transport_and_fsmonitor_disabled(self):
        with patch.object(ai_reading.subprocess, "run", wraps=ai_reading.subprocess.run) as runs:
            inventory(self.root, self.sha, "read_only", ("AGENTS.md",))
        for call in runs.call_args_list:
            self.assertEqual(call.kwargs["env"]["GIT_NO_LAZY_FETCH"], "1")
            self.assertEqual(call.kwargs["env"]["GIT_ALLOW_PROTOCOL"], "")
            self.assertEqual(call.kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
            self.assertIn("core.fsmonitor=false", call.args[0])

    def test_operating_contract_is_mandatory_even_for_read_only(self):
        for task, scope in (("read_only", ("AGENTS.md",)),
                            ("localized_fix", ("holding/engine.py",)),
                            ("structural", ("holding/engine.py",)),
                            ("read_only", ("unknown",))):
            with self.subTest(task=task, scope=scope):
                report = inventory(self.root, self.sha, task, scope,
                                   bootstrap=True, include_contracts=True)
                self.assertIn(OPERATING_CONTRACT, report["contract_texts"])
                self.assertIn(OPERATING_CONTRACT, report["bootstrap"]["text"])
                self.assertFalse(report["mutation_authorized"])
        (self.root / OPERATING_CONTRACT).unlink()
        missing = self.commit()
        with self.assertRaisesRegex(ReadingError, "Missing regular contract"):
            inventory(self.root, missing, "read_only", ("AGENTS.md",))

    def test_operating_contract_symlink_is_rejected(self):
        blob = self.git("rev-parse", self.sha + ":" + OPERATING_CONTRACT)
        self.git("update-index", "--cacheinfo", "120000," + blob + "," + OPERATING_CONTRACT)
        self.git("commit", "-qm", "symlink fixture")
        with self.assertRaises(ReadingError):
            inventory(self.root, self.git("rev-parse", "HEAD"), "localized_fix",
                      ("holding/engine.py",))

    def test_unknown_task_and_noncommit_rejected(self):
        for sha, task in ((self.sha, "unknown"), ("HEAD", "localized_fix")):
            with self.subTest(sha=sha, task=task), self.assertRaises(ReadingError):
                inventory(self.root, sha, task, ("holding/engine.py",))


if __name__ == "__main__":
    unittest.main()
