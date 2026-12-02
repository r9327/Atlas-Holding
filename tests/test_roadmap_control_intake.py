"""End-to-end local roadmap intake through the operator CLI and control plane."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from holding.autonomy import Mission, StandingGrant
from holding.control import ControlPlane
from holding.daemon_cli import main
from holding.state_store import StateStore, StoreError
from holding.project_registry import ProjectRegistry

REPO = "r9327/Dof-Atlas"


def payload(missions):
    return json.dumps({"repo": REPO, "missions": missions})


def mission(name, dependencies=()):
    return {"id": name, "operation": "code", "acceptance": ["Test passes"],
            "depends_on": list(dependencies)}


class RoadmapControlIntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "holding.sqlite"
        self.file = self.root / "roadmap.json"

    def invoke(self, *, source=None):
        argv = ["--db", str(self.db), "import", "--roadmap-file", str(self.file)]
        if source is not None:
            argv.extend(["--source", source])
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(argv), 0)
        return json.loads(output.getvalue())

    def test_cli_import_persists_dag_and_provenance_without_grants(self):
        self.file.write_text(payload([mission("first"), mission("second", ["first"]),
                                      mission("other")]), encoding="utf-8")
        result = self.invoke(source="user:roadmap-v1")
        self.assertEqual(result["added"], ["first", "second", "other"])
        self.assertEqual(len(result["digest"]), 64)
        with StateStore(self.db) as db:
            self.assertEqual({m.id for m in db.missions()}, {"first", "second", "other"})
            self.assertEqual(db.db.execute("SELECT count(*) FROM grants").fetchone()[0], 0)
            stored = db.db.execute("SELECT source FROM roadmap_versions").fetchone()[0]
            self.assertEqual(stored, "user:roadmap-v1")

    def test_optional_global_goal_is_stored_but_never_grants_permissions(self):
        goal='Permettre une expérience fiable et accessible sans perdre les données.'
        document=json.loads(payload([mission('a'),mission('b', ['a'])]))
        document['project_goal']=goal
        self.file.write_text(json.dumps(document),encoding='utf-8')
        self.assertEqual(self.invoke()['added'],['a','b'])
        with StateStore(self.db) as db:
            specs=[json.loads(row[0]) for row in db.db.execute(
                'SELECT spec_json FROM mission_specs ORDER BY id')]
            self.assertTrue(all(item['project_goal']==goal for item in specs))
            self.assertEqual(db.db.execute('SELECT count(*) FROM grants').fetchone()[0],0)

    def test_invalid_project_goal_never_partially_imports(self):
        for goal in ('', ' ', 'a'*4097, [], None):
            data=json.loads(payload([mission('a')]))
            data['project_goal']=goal
            self.file.write_text(json.dumps(data),encoding='utf-8')
            with self.subTest(goal=str(goal)[:12]):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    self.invoke()
                with StateStore(self.db) as db:
                    self.assertEqual(db.missions(), ())

    def test_idempotent_reimport_and_new_dependent_work(self):
        self.file.write_text(payload([mission("a")]), encoding="utf-8")
        first = self.invoke()
        second = self.invoke()
        self.assertEqual(first["version"], second["version"])
        self.assertEqual(second["added"], [])
        self.assertEqual(second["preserved"], ["a"])
        self.file.write_text(payload([mission("a"), mission("b", ["a"])]), encoding="utf-8")
        third = self.invoke()
        self.assertEqual(third["added"], ["b"])
        self.assertEqual(third["preserved"], ["a"])

    def test_conflicting_revision_is_atomic(self):
        self.file.write_text(payload([mission("a")]), encoding="utf-8")
        self.invoke()
        bad = mission("a")
        bad["acceptance"] = ["Different acceptance"]
        self.file.write_text(payload([bad, mission("b")]), encoding="utf-8")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
            self.invoke()
        self.assertEqual(failure.exception.code, 2)
        with StateStore(self.db) as db:
            self.assertEqual([m.id for m in db.missions()], ["a"])
            self.assertEqual(db.db.execute("SELECT COUNT(*) FROM roadmap_versions").fetchone()[0], 1)

    def test_malformed_operation_fails_closed_without_partial_import(self):
        for invalid_operation in ([], {"operation": "code"}):
            task = mission("x")
            task["operation"] = invalid_operation
            self.file.write_text(payload([task]), encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
                self.invoke()
            self.assertEqual(failure.exception.code, 2)
        with StateStore(self.db) as db:
            self.assertEqual(db.missions(), ())

    def test_file_bounds_and_invalid_utf8_refused(self):
        self.file.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke()
        self.file.write_bytes(b"\xff")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke()

    def test_control_plane_import_does_not_override_pause(self):
        with ControlPlane(self.db) as control:
            control.pause()
            imported = control.import_roadmap(payload([mission("a")]), source="ui:roadmap-1")
            self.assertEqual(imported.added, ("a",))
            self.assertTrue(control.snapshot().paused)
            with self.assertRaises(StoreError):
                control.import_roadmap(payload([mission("b", ["nonexistent"])]),
                                       source="ui:invalid")
            self.assertEqual(control.snapshot().mission_counts, {"READY": 1})


def git_profile(name, branch, repository="example/shared"):
    return {"schema": "project-profile/v1", "name": name,
            "repository": repository, "branch": branch, "checkout_dir": name + "-work",
            "commands": {"test": ["python", "-m", "unittest"]}, "adapters": []}


def roadmap(repository="example/shared", goal="goal"):
    return json.dumps({"repo": repository, "project_goal": goal, "missions": [
        {"id": "same-id", "operation": "code", "acceptance": [goal]}]})


class ScopedStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.registry = ProjectRegistry(self.root / "registry")
        self.a = self.registry.register(json.dumps(git_profile("project-one", "feat/one")))
        self.b = self.registry.register(json.dumps(git_profile("project-two", "feat/two")))
        self.local = self.registry.register(json.dumps({
            "schema": "project-profile/v2", "kind": "local",
            "name": "local-lab", "workspace_dir": "lab-data"}))

    def control(self, entry):
        return ControlPlane.for_project(self.registry, entry.profile.name,
                                        expected_digest=entry.digest)

    def test_same_repository_has_independent_missions_grants_and_controls(self):
        with self.control(self.a) as first, self.control(self.b) as second:
            first.import_roadmap(roadmap(goal="first"), source="operator")
            second.import_roadmap(roadmap(goal="second"), source="operator")
            first.store.grant_for_onboarding(StandingGrant("example/shared", frozenset({"code"}), 100))
            first.pause()
            self.assertEqual([m.id for m in first.store.missions()], ["same-id"])
            self.assertEqual([m.id for m in second.store.missions()], ["same-id"])
            self.assertTrue(first.snapshot().paused)
            self.assertFalse(second.snapshot().paused)
            self.assertEqual(len(first.store._grants()), 1)
            self.assertEqual(second.store._grants(), ())
            for control, goal in ((first, "first"), (second, "second")):
                record = control.store.db.execute("SELECT spec_json FROM mission_specs").fetchone()
                self.assertEqual(json.loads(record[0])["project_goal"], goal)
        with self.control(self.b) as second:
            self.assertEqual(len(second.store.missions()), 1)
            self.assertFalse(second.snapshot().paused)
        self.assertIsNone(self.registry.selected())

    def test_foreign_repository_is_denied_on_all_roadmap_entrypoints(self):
        with self.control(self.a) as control:
            control.import_roadmap(roadmap(), source="operator")
            before = control.snapshot()
            foreign = roadmap(repository="example/foreign")
            actions = (
                lambda: control.import_roadmap(foreign, source="operator"),
                lambda: control.preview_roadmap_change(foreign),
                lambda: control.preview_roadmap_direction(foreign),
                lambda: control.amend_roadmap(foreign, source="operator"),
                lambda: control.append_roadmap_direction(foreign, source="operator"),
                lambda: control.store.add_missions([Mission("foreign", "example/foreign")]),
                lambda: control.store.grant_for_onboarding(
                    StandingGrant("example/foreign", frozenset({"code"}), 100)),
                lambda: control.store.replace_grant_for_onboarding(
                    StandingGrant("example/foreign", frozenset({"code"}), 100)),
            )
            for action in actions:
                with self.assertRaisesRegex(StoreError, "differs from project"):
                    action()
            self.assertEqual(control.snapshot(), before)
            self.assertEqual(control.store._grants(), ())

    def test_local_scope_has_no_git_missions_or_grants(self):
        with self.control(self.local) as control:
            with self.assertRaisesRegex(StoreError, "non-Git service"):
                control.import_roadmap(roadmap(), source="operator")
            with self.assertRaisesRegex(StoreError, "non-Git service"):
                control.store.add_missions([Mission("bad", "example/shared")])
            with self.assertRaisesRegex(StoreError, "non-Git service"):
                control.store.grant_for_onboarding(
                    StandingGrant("example/shared", frozenset({"code"}), 100))
            self.assertEqual(control.store.missions(), ())
            self.assertEqual(control.store._grants(), ())

    def test_exact_mission_lookup_uses_primary_key_without_full_queue_decode(self):
        from unittest.mock import patch
        with self.control(self.a) as control:
            control.store.add_missions([
                Mission(f"task-{i}", "example/shared") for i in range(1000)])
            expected = control.store.missions()[723]
            plan = control.store.db.execute(
                "EXPLAIN QUERY PLAN SELECT id,repo FROM missions WHERE id=?",
                (expected.id,)).fetchone()[3]
            self.assertIn("SEARCH", plan)
            with patch.object(control.store, "_mission", wraps=control.store._mission) as decode:
                self.assertEqual(control.store.mission(expected.id), expected)
                self.assertIsNone(control.store.mission("not-present"))
                self.assertEqual(decode.call_count, 1)
            # Refuse a corrupt cross-project row even in the indexed path.
            control.store.db.execute("UPDATE missions SET repo='example/foreign' WHERE id=?",
                                     (expected.id,))
            with self.assertRaisesRegex(StoreError, "differs from project"):
                control.store.mission(expected.id)

    def test_database_copy_and_legacy_path_refused_without_adoption(self):
        with self.control(self.a) as control:
            control.import_roadmap(roadmap(), source="operator")
            first = control.store.path
        second = self.registry.open_scope(self.b.profile.name, expected_digest=self.b.digest)
        shutil.copyfile(first, second.database)
        with self.assertRaisesRegex(StoreError, "another project"):
            self.control(self.b)
        copied = self.root / "copied.sqlite"
        shutil.copyfile(first, copied)
        with self.assertRaisesRegex(StoreError, "explicit project identity"):
            StateStore(copied)
        local = self.registry.open_scope(self.local.profile.name, expected_digest=self.local.digest)
        legacy = self.root / "legacy.sqlite"
        with StateStore(legacy) as store:
            store.add_missions([Mission("old", "example/shared")])
        shutil.copyfile(legacy, local.database)
        with self.assertRaisesRegex(StoreError, "explicit migration"):
            self.control(self.local)
        with StateStore(legacy) as store:
            self.assertEqual([m.id for m in store.missions()], ["old"])
        with self.control(self.a) as control:
            self.assertEqual([m.id for m in control.store.missions()], ["same-id"])


if __name__ == "__main__":
    unittest.main()
