"""Documentalist folder intake: real filesystem, replay and failure tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from holding.document_folder import DocumentFolderError, import_document_folder
from holding.control import ControlPlane
from holding.project_registry import ProjectRegistry
from holding.state_store import StoreError

STAMP1 = "2026-10-23T18:00:00Z"
STAMP2 = "2026-10-23T19:00:00Z"


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inputs = self.root / "inputs"
        self.outputs = self.root / "exports"
        self.inputs.mkdir()

    def write(self, name: str, content: str):
        path = self.inputs / name
        path.write_text(content, encoding="utf-8")
        return path

    def run_batch(self, **kwargs):
        return import_document_folder(
            self.inputs, self.outputs, collected_at=STAMP1, **kwargs,
        )

    def test_four_local_formats_sequentially_and_immutable_exports(self):
        self.write("01.json", '[{"id":42,"kind":"quest"}]')
        self.write("02.csv", "id,kind\n002,success\n")
        self.write("03.md", "| id | kind |\n| --- | --- |\n| 003 | guide |\n")
        self.write("04.html", "<table><tr><th>id</th><th>kind</th></tr>"
                              "<tr><td>004</td><td>npc</td></tr></table>")
        self.write("05.pdf", "this is not a PDF parser")
        summary = self.run_batch()
        self.assertEqual((summary.eligible, summary.created, summary.reused), (4, 4, 0))
        self.assertEqual(summary.scanned, 5)
        self.assertEqual(len(list(self.outputs.glob("*.batch.json"))), 4)
        self.assertEqual(
            json.loads((self.outputs / "03.md.batch.json").read_text())["records"][0]["id"],
            "003",
        )
        self.assertEqual(
            json.loads((self.outputs / "01.json.batch.json").read_text())["source_sha256"],
            __import__("hashlib").sha256((self.inputs / "01.json").read_bytes()).hexdigest(),
        )

    def test_resume_is_idempotent_and_preserves_original_timestamp(self):
        self.write("quest.json", '[{"id":1,"label":"same"}]')
        self.run_batch()
        path = self.outputs / "quest.json.batch.json"
        first = path.read_bytes()
        result = import_document_folder(self.inputs, self.outputs, collected_at=STAMP2)
        self.assertEqual((result.created, result.reused), (0, 1))
        self.assertEqual(first, path.read_bytes())
        self.assertEqual(json.loads(first)["collected_at"], STAMP1)

    def test_changed_source_is_conflict_not_overwrite(self):
        src = self.write("quest.json", '[{"id":1,"label":"first"}]')
        self.run_batch()
        output = self.outputs / "quest.json.batch.json"
        original = output.read_bytes()
        src.write_text('[{"id":1,"label":"changed"}]', encoding="utf-8")
        with self.assertRaisesRegex(DocumentFolderError, "conflicts"):
            self.run_batch()
        self.assertEqual(output.read_bytes(), original)

    def test_tampered_exchange_fails_closed(self):
        self.write("quest.json", '[{"id":1}]')
        self.run_batch()
        saved = self.outputs / "quest.json.batch.json"
        saved.write_text('{"status":"fake"}', encoding="utf-8")
        with self.assertRaises(DocumentFolderError):
            self.run_batch()
        self.assertEqual(saved.read_text(), '{"status":"fake"}')

    def test_quotas_refused_before_processing(self):
        self.write("one.json", '[{"id":1}]')
        self.write("two.json", '[{"id":2}]')
        with self.assertRaisesRegex(DocumentFolderError, "count exceeds"):
            self.run_batch(max_files=1)
        self.assertFalse(self.outputs.exists())
        with self.assertRaisesRegex(DocumentFolderError, "total byte budget"):
            self.run_batch(max_total_bytes=10)
        self.assertEqual(list(self.outputs.glob("*.json")), [])

    def test_invalid_source_leaves_no_output_for_that_document(self):
        self.write("bad.json", '[{"id":1},{"id":1}]')
        with self.assertRaisesRegex(DocumentFolderError, "invalid source"):
            self.run_batch()
        self.assertEqual(list(self.outputs.glob("*.batch.json")), [])

    def test_symlinks_are_refused_without_reading_external_files(self):
        self.write("good.json", '[{"id":1}]')
        link = self.inputs / "escape.json"
        try:
            link.symlink_to(self.root / "outside", target_is_directory=False)
        except (OSError, NotImplementedError):
            self.skipTest("filesystem symlinks unavailable")
        with self.assertRaisesRegex(DocumentFolderError, "symlinks"):
            self.run_batch()
        self.assertFalse(self.outputs.exists())

    def test_case_collision_rejected_for_windows_compatibility(self):
        self.write("GUIDE.json", '[{"id":1}]')
        try:
            self.write("guide.json", '[{"id":2}]')
        except OSError:
            self.skipTest("case-insensitive filesystem")
        if len(list(self.inputs.iterdir())) != 2:
            self.skipTest("case-insensitive filesystem")
        with self.assertRaisesRegex(DocumentFolderError, "case-colliding"):
            self.run_batch()

    def test_more_than_thousand_documents_imported(self):
        for number in range(1001):
            self.write("quest-" + str(number).zfill(4) + ".json", '[{"id":1}]')
        result = self.run_batch()
        self.assertEqual(result.eligible, 1001)
        self.assertEqual(result.created, 1001)
        self.assertEqual(len(list(self.outputs.glob("*.batch.json"))), 1001)

    def test_real_cli_emits_machine_readable_progress_summary(self):
        self.write("data.json", '[{"id":77,"name":"Atlas"}]')
        p = subprocess.run([
            sys.executable, "-m", "holding.document_folder",
            "--input-dir", str(self.inputs),
            "--out-dir", str(self.outputs),
        ], capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual((report["created"], report["reused"]), (1, 0))
        p2 = subprocess.run([
            sys.executable, "-m", "holding.document_folder",
            "--input-dir", str(self.inputs),
            "--out-dir", str(self.outputs),
        ], capture_output=True, text=True, check=False)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertEqual(json.loads(p2.stdout)["reused"], 1)

    def test_custom_identifier_field_supported(self):
        self.write("quests.json", '[{"quest_id":"q-123","kind":"quest"}]')
        self.run_batch(id_field="quest_id")
        doc = json.loads((self.outputs / "quests.json.batch.json").read_text())
        self.assertEqual(doc["records"][0]["id"], "q-123")

    def test_same_input_output_root_and_invalid_config_rejected(self):
        self.write("quests.json", '[{"id":1}]')
        with self.assertRaisesRegex(DocumentFolderError, "must differ"):
            import_document_folder(self.inputs, self.inputs)
        with self.assertRaises(DocumentFolderError):
            self.run_batch(max_total_bytes=True)

class ScopedDocumentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = ProjectRegistry(self.root / "registry")
        self.a, self.b = [
            self.registry.register(json.dumps({
                "schema": "project-profile/v2", "kind": "local",
                "name": name, "workspace_dir": name + "-data"}))
            for name in ("local-one", "local-two")]
        self.sa, self.sb = [
            self.registry.open_scope(e.profile.name, expected_digest=e.digest)
            for e in (self.a, self.b)]

    def control(self, entry):
        return ControlPlane.for_project(self.registry, entry.profile.name, expected_digest=entry.digest)

    def test_real_local_service_isolated_and_replayable(self):
        (self.sa.workspace / "data.csv").write_text("id,value\n001,alpha\n", encoding="utf-8")
        (self.sb.workspace / "data.csv").write_text("id,value\n001,beta\n", encoding="utf-8")
        self.registry.select(self.b.profile.name, expected_digest=self.b.digest)
        with self.control(self.a) as first, self.control(self.b) as second:
            self.assertEqual(first.import_project_documents().created, 1)
            self.assertEqual(list(self.sb.artifacts.iterdir()), [])
            self.assertEqual(second.import_project_documents().created, 1)
            one = self.sa.artifacts / "data.csv.batch.json"
            two = self.sb.artifacts / "data.csv.batch.json"
            self.assertNotEqual(one.read_bytes(), two.read_bytes())
            self.assertEqual(first.import_project_documents().reused, 1)
            self.assertEqual(first.store.missions(), ())
            self.assertEqual(first.store._grants(), ())
            self.assertEqual(second.store.db.execute(
                "SELECT COUNT(*) FROM events WHERE event='DOCUMENT_BATCH_EXPORTED'").fetchone()[0], 1)
        self.assertEqual(self.registry.selected().digest, self.b.digest)

    def test_pause_blocks_local_service(self):
        (self.sa.workspace / "data.json").write_text('[{"id":1}]')
        with self.control(self.a) as control:
            control.pause()
            with self.assertRaisesRegex(StoreError, "paused or stopped"):
                control.import_project_documents()
            self.assertEqual(list(self.sa.artifacts.iterdir()), [])

    def test_cross_project_hard_link_is_refused(self):
        foreign = self.sb.workspace / "secret.json"
        foreign.write_text('[{"id":1}]')
        try:
            os.link(foreign, self.sa.workspace / "alias.json")
        except (OSError, NotImplementedError):
            self.skipTest("hard links unavailable")
        with self.control(self.a) as control:
            with self.assertRaisesRegex(DocumentFolderError, "hard links"):
                control.import_project_documents()
        self.assertEqual(list(self.sa.artifacts.iterdir()), [])

    def test_cancellation_keeps_completed_exports_and_retry_is_idempotent(self):
        for name in ("one", "two"):
            (self.sa.workspace / (name + ".json")).write_text('[{"id":1}]')
        with self.assertRaisesRegex(DocumentFolderError, "stopped at safe boundary"):
            import_document_folder(
                self.sa.workspace, self.sa.artifacts,
                should_stop=lambda: bool(list(self.sa.artifacts.glob("*.batch.json"))))
        self.assertEqual(len(list(self.sa.artifacts.glob("*.batch.json"))), 1)
        with self.control(self.a) as control:
            report = control.import_project_documents()
            self.assertEqual((report.created, report.reused), (1, 1))

class LocalServiceMissionTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = ProjectRegistry(self.root / "registry")
        self.entry = self.registry.register(json.dumps({
            "schema": "project-profile/v2", "kind": "local",
            "name": "local-lab", "workspace_dir": "lab-data"}))
        self.scope = self.registry.open_scope("local-lab", expected_digest=self.entry.digest)
        self.sources = {}
        for name, value in (("one.json", '[{"id":1,"value":"alpha"}]'),
                            ("two.json", '[{"id":2,"value":"beta"}]')):
            raw = value.encode()
            (self.scope.workspace / name).write_bytes(raw)
            self.sources[name] = hashlib.sha256(raw).hexdigest()

    def control(self):
        return ControlPlane.for_project(self.registry, "local-lab", expected_digest=self.entry.digest)

    def plan(self, *, sources=None):
        from holding.local_service import DOCUMENT_ACCEPTANCE
        def job(name, files, deps=()):
            return {"id": name, "operation": "document_import",
                    "acceptance": [DOCUMENT_ACCEPTANCE], "depends_on": list(deps),
                    "parameters": {"id_field": "id", "sources": files}}
        return json.dumps({"schema": "local-service-roadmap/v1",
                           "project_digest": self.entry.digest,
                           "missions": [job("first", sources or {"one.json": self.sources["one.json"]}),
                                        job("second", {"two.json": self.sources["two.json"]}, ["first"])]})

    def service(self):
        from holding.service import HoldingService, ServiceSettings
        return HoldingService.from_local_services(
            ServiceSettings(self.scope.database, project_scope=self.scope))

    def authorize(self):
        import time
        with self.control() as control:
            control.store.grant_local_service(frozenset({"document_import"}),
                                              expires_epoch=int(time.time()) + 600)

    def test_autonomous_dag_grant_and_verified_receipts(self):
        with self.control() as control:
            result = control.import_roadmap(self.plan(), source="test")
            self.assertEqual(result.added, ("first", "second"))
            self.assertEqual(control.store._grants(), ())
            self.assertEqual(control.import_roadmap(self.plan(), source="test").preserved,
                             ("first", "second"))
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "REQUIRES_DECISION")
            self.assertEqual(list(self.scope.artifacts.iterdir()), [])
            self.authorize()
            self.assertEqual(service.engine.tick().action, "DONE")
            self.assertEqual(service.engine.tick().action, "DONE")
            self.assertEqual(service.engine.tick().action, "COMPLETE")
            for name in ("first", "second"):
                receipt = service.engine.store.local_service_receipt(name)
                self.assertEqual(receipt["project_digest"], self.entry.digest)
                self.assertEqual(len(receipt["receipt_sha256"]), 64)
                self.assertEqual(service.engine.store.mission(name).state, "DONE")
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "COMPLETE")
        with self.control() as control:
            self.assertTrue(control.requirement_coverage().ready_to_close)
            report = control.closure_status()
            self.assertTrue(report.ready)
            self.assertEqual(report.reason, "ALL_LOCAL_ARTIFACTS_VERIFIED")
            self.assertEqual(len(report.mission_proofs), 2)
            self.assertNotIn("candidate_sha", report.mission_proofs[0])
            self.assertTrue(all(row.proof_contract == "LOCAL_ARTIFACT_RECEIPT_SHA256"
                                for row in control.requirement_page()))
            (self.scope.artifacts / "m-second" / "two.json.batch.json").write_bytes(b"tampered")
            self.assertFalse(control.closure_status().ready)
            self.assertEqual(control.requirement_coverage().proven, 1)

    def test_changed_source_blocks_without_fake_success(self):
        with self.control() as control:
            control.import_roadmap(self.plan(), source="test")
        self.authorize()
        (self.scope.workspace / "one.json").write_text('[{"id":999}]')
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "BLOCKED")
            self.assertEqual(service.engine.store.mission("first").state, "BLOCKED")
            self.assertEqual(service.engine.store.mission("second").state, "READY")
            with self.assertRaises(StoreError):
                service.engine.store.local_service_receipt("first")

    def test_crash_replay_uses_existing_export(self):
        with self.control() as control:
            control.import_roadmap(self.plan(), source="test")
        self.authorize()
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.store.claim_next(
                online=False, lease_owner=service.engine.lease.owner).mission_id, "first")
            import_document_folder(self.scope.workspace, self.scope.artifacts / "m-first",
                                   expected_sources={"one.json": self.sources["one.json"]})
            path = self.scope.artifacts / "m-first" / "one.json.batch.json"
            original = path.read_bytes()
        with self.service() as service:
            self.assertEqual(service.start(), ("first",))
            self.assertEqual(service.engine.tick().action, "DONE")
            self.assertEqual(path.read_bytes(), original)

    def test_tampered_dependency_blocks_dependent_mission(self):
        with self.control() as control:
            control.import_roadmap(self.plan(), source="test")
        self.authorize()
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "DONE")
            path = self.scope.artifacts / "m-first" / "one.json.batch.json"
            path.write_bytes(b"tampered")
            self.assertEqual(service.engine.tick().action, "BLOCKED")
            self.assertEqual(service.engine.store.mission("second").state, "BLOCKED")

    def test_unsafe_roadmap_and_cross_project_grants_refused(self):
        with self.control() as control:
            with self.assertRaises(StoreError):
                control.import_roadmap(self.plan(sources={"../one.json": "a" * 64}), source="test")
            foreign = json.loads(self.plan())
            foreign["project_digest"] = "0" * 64
            with self.assertRaises(StoreError):
                control.import_roadmap(json.dumps(foreign), source="test")
            with self.assertRaises(StoreError):
                control.store.grant_local_service(frozenset({"code"}), expires_epoch=1000)
            self.assertEqual(control.store.missions(), ())
            self.assertEqual(control.store._grants(), ())

    def test_forged_export_with_valid_hash_is_not_completion(self):
        from holding.local_service import LocalServiceResult, digest_text, LocalServiceError
        import hashlib
        with self.control() as control:
            control.import_roadmap(self.plan(), source="test")
        self.authorize()
        with self.service() as service:
            service.start()
            store = service.engine.store
            owner = service.engine.lease.owner
            store.claim_next(online=False, lease_owner=owner)
            folder = self.scope.artifacts / "m-first"
            folder.mkdir()
            path = folder / "one.json.batch.json"
            fake = json.dumps({"schema": "documentalist-batch/v1", "source": "local:one.json",
                "source_sha256": self.sources["one.json"], "collected_at": STAMP1, "records": []}).encode()
            path.write_bytes(fake)
            result = LocalServiceResult("first", digest_text(store.local_service_spec("first")),
                                        (("one.json", hashlib.sha256(fake).hexdigest()),))
            with self.assertRaisesRegex(LocalServiceError, "deterministic pinned source"):
                store.complete_local_service(result, lease_owner=owner)
            self.assertEqual(store.mission("first").state, "RUNNING")

    def test_cli_import_grant_and_run(self):
        from holding.project_registry_cli import main
        from contextlib import redirect_stdout
        from io import StringIO
        import time

        def invoke(action, *args):
            output = StringIO()
            with redirect_stdout(output):
                status = main(["--root", str(self.registry.directory), action, self.entry.profile.name,
                               "--expected-digest", self.entry.digest, *args])
            self.assertEqual(status, 0)
            return json.loads(output.getvalue())

        roadmap = self.root / "plan.json"
        roadmap.write_text(self.plan(), encoding="utf-8")
        self.assertEqual(invoke("import-local-roadmap", str(roadmap))["added"], ["first", "second"])
        self.assertEqual(invoke("authorize-local-documents", "--expires-epoch",
                                str(int(time.time()) + 600))["status"], "AUTHORIZED")
        self.assertEqual(invoke("run-local", "--once")["action"], "DONE")
        self.assertEqual(invoke("local-receipt", "first")["mission_id"], "first")
        self.assertEqual(invoke("run-local", "--once")["action"], "DONE")
        self.assertTrue(invoke("control-local", "closure")["ready"])

    def test_amend_local_direction_preserves_completed_proof_and_grant(self):
        from holding.roadmap_replan import SafeRoadmapReplanner
        with self.control() as control:
            control.import_roadmap(self.plan(), source="initial")
        self.authorize()
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "DONE")
            receipt = service.engine.store.local_service_receipt("first")
        with self.control() as control:
            prior_grants = control.store._grants()
            doc = json.loads(self.plan())
            doc["missions"][1]["priority"] = 10
            third = {**doc["missions"][1], "id": "third", "depends_on": ["second"]}
            delta = {**doc, "missions": [doc["missions"][1], third]}
            preview = control.preview_roadmap_direction(json.dumps(delta))
            self.assertEqual(preview.revised, ("second",))
            self.assertEqual(preview.added, ("third",))
            self.assertFalse(preview.applied)
            self.assertEqual(len(control.store.missions()), 2)
            result = control.append_roadmap_direction(json.dumps(delta), source="new-direction")
            self.assertTrue(result.applied)
            self.assertEqual(control.store._grants(), prior_grants)
            self.assertEqual(control.store.local_service_receipt("first"), receipt)
            self.assertEqual(len(SafeRoadmapReplanner(control.store).history("second")), 1)
            self.assertFalse(control.append_roadmap_direction(json.dumps(delta), source="replay").applied)
            with self.assertRaises(StoreError):
                control.amend_roadmap(self.plan(), source="omitted-third")
            delta["project_digest"] = "0" * 64
            with self.assertRaises(StoreError):
                control.preview_roadmap_direction(json.dumps(delta))
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "DONE")
            self.assertEqual(service.engine.tick().action, "DONE")
            self.assertEqual(service.engine.tick().action, "COMPLETE")

    def test_local_recovered_ready_contract_cannot_be_rewritten(self):
        with self.control() as control:
            control.import_roadmap(self.plan(), source="initial")
        self.authorize()
        with self.service() as service:
            service.start()
            store = service.engine.store
            owner = service.engine.lease.owner
            self.assertEqual(store.claim_next(online=False, lease_owner=owner).mission_id, "first")
            with store._transaction():
                store._transition("first", "RUNNING", "RECOVERY_REQUIRED", "test interruption")
            self.assertEqual(store.recover_local_services(lease_owner=owner), ("first",))
            self.assertEqual(store.mission("first").state, "READY")
            revised = json.loads(self.plan())
            revised["missions"][0]["priority"] = 10
            with self.control() as control:
                with self.assertRaisesRegex(StoreError, "ALREADY_STARTED"):
                    control.amend_roadmap(json.dumps(revised), source="unsafe")
            self.assertEqual(service.engine.tick().action, "DONE")

    def test_pause_and_revoke_do_not_start_documents(self):
        with self.control() as control:
            control.import_roadmap(self.plan(), source="test")
            control.pause()
        self.authorize()
        with self.service() as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "WAIT")
            self.assertEqual(list(self.scope.artifacts.iterdir()), [])
            with self.control() as control:
                control.resume()
                control.store.grant_local_service(frozenset({"document_import"}),
                                                  expires_epoch=0, enabled=False)
            self.assertEqual(service.engine.tick().action, "REQUIRES_DECISION")
            self.assertEqual(list(self.scope.artifacts.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
