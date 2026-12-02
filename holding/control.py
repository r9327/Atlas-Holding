"""Persistent control-plane API for the future Windows Control Center.

Reports actual SQLite states, not imaginary agent/plugin availability.
The UI must have an authenticated local supervisor boundary in deployment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import TYPE_CHECKING
from .state_store import StateStore

if TYPE_CHECKING:
    from .project_registry import ProjectRegistry, ProjectScope
    from .document_folder import FolderImport


@dataclass(frozen=True)
class ControlSnapshot:
    paused: bool
    stop_requested: bool
    lease_valid: bool
    mission_counts: dict[str, int]
    last_event_seq: int
    scoped_qa_counts: dict[str, int] = field(default_factory=dict)
    repair_counts: dict[str, int] = field(default_factory=dict)
    coder_job_peak_bytes: int | None = None


class ControlPlane:
    def __init__(self, path: str | Path, *, _project_scope: ProjectScope | None = None):
        self.store = (StateStore(path) if _project_scope is None else
                      StateStore(path, _project_scope=_project_scope))
        self._project_scope = _project_scope
        self._project_registry: ProjectRegistry | None = None

    @classmethod
    def for_project(cls, registry: ProjectRegistry, name: str, *, expected_digest: str) -> ControlPlane:
        """Trusted local operator entry; explicit identity, never UI selection."""
        from .project_registry import ProjectRegistry
        if not isinstance(registry, ProjectRegistry):
            raise ValueError("trusted project registry required")
        scope = registry.open_scope(name, expected_digest=expected_digest)
        control = cls(scope.database, _project_scope=scope)
        control._project_registry = registry
        return control

    def import_verified_plan(self, planner_bytes: bytes, operations_text: str, *,
                             expected_snapshot_sha: str, expected_source_digest: str,
                             source: str):
        """Use the existing planner gate against this exact project database."""
        from .project_mission_gate import import_verified_project_missions
        from .state_store import StoreError
        scope = self._project_scope
        registry = self._project_registry
        if scope is None or registry is None or scope.profile.repository is None:
            raise StoreError("Verified Git plan requires an explicit Git project scope")
        return import_verified_project_missions(
            registry, planner_bytes, operations_text,
            expected_profile_digest=scope.digest,
            expected_snapshot_sha=expected_snapshot_sha,
            expected_source_digest=expected_source_digest,
            runtime_repository=scope.profile.repository,
            source=source, trusted_importer=self.import_roadmap,
            project_name=scope.profile.name, runtime_profile_digest=scope.digest)

    def import_project_documents(self, *, id_field: str = "id",
                                 max_files: int | None = None,
                                 max_total_bytes: int | None = None) -> FolderImport:
        """Operator-invoked offline service, restricted to a local project's own folders.

        This does not claim or certify a Git mission. A cancelled or failed batch
        may leave already verified immutable exports for idempotent retry.
        """
        from .document_folder import import_document_folder
        from .project_registry import _registry_lock
        from .state_store import StoreError
        scope, registry = self._project_scope, self._project_registry
        if scope is None or registry is None or scope.profile.kind != "local":
            raise StoreError("Document service requires an explicit local project")
        # Revalidate paths and identity before doing any filesystem work.
        scope = registry.open_scope(scope.profile.name, expected_digest=scope.digest)
        with _registry_lock(scope.root):
            if self.store.background_suspended():
                raise StoreError("Project is paused or stopped")
            # Avoid multiple SQLite reads per directory entry while still
            # observing Pause/STOP within 100ms plus the current bounded file.
            last_check = time.monotonic()
            stopped = False

            def should_stop() -> bool:
                nonlocal last_check, stopped
                now = time.monotonic()
                if not stopped and now - last_check >= 0.1:
                    stopped = self.store.background_suspended()
                    last_check = now
                return stopped

            limits = {}
            if max_files is not None:
                limits["max_files"] = max_files
            if max_total_bytes is not None:
                limits["max_total_bytes"] = max_total_bytes
            result = import_document_folder(
                scope.workspace, scope.artifacts, id_field=id_field,
                should_stop=should_stop, **limits)
            with self.store._transaction():
                if self.store.background_suspended():
                    raise StoreError("Project stopped before batch completion was recorded")
                self.store._event(None, "DOCUMENT_BATCH_EXPORTED",
                                  f"created:{result.created} reused:{result.reused} bytes:{result.output_bytes}")
            return result

    def close(self) -> None:
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _setting(self, name: str) -> bool:
        row = self.store.db.execute("SELECT value FROM settings WHERE key=?", (name,)).fetchone()
        return row is not None and row["value"] == "1"

    def snapshot(self) -> ControlSnapshot:
        counts: dict[str, int] = {}
        for row in self.store.db.execute("SELECT state, COUNT(*) AS count FROM missions GROUP BY state"):
            counts[row["state"]] = row["count"]
        lease_exists = self.store.db.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='daemon_lease'"
        ).fetchone()[0]
        lease = (self.store.db.execute("SELECT expires_epoch FROM daemon_lease WHERE singleton=1").fetchone()
                 if lease_exists else None)
        last = self.store.db.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
        return ControlSnapshot(self._setting("paused"), self._setting("stop_requested"),
                               lease is not None and lease["expires_epoch"] > int(time.time()),
                               counts, last, self.scoped_qa_counts(),
                               self.qa_repair_counts(), self.latest_coder_job_peak())

    def latest_coder_job_peak(self) -> int | None:
        """Latest measured normal coder Job commit peak, never an inferred zero.

        This excludes inference outside the adapter's Job, other services
        and the GUI; it cannot certify the 400MB total Holding RAM budget.
        """
        row = self.store.db.execute(
            "SELECT detail FROM events WHERE event='CODER_ADAPTER_JOB_PEAK_BYTES' "
            "ORDER BY seq DESC LIMIT 1").fetchone()
        if row is None:
            return None
        raw = row["detail"]
        if not isinstance(raw, str) or not raw.isascii() or not raw.isdigit():
            return None
        value = int(raw) if len(raw) <= 20 else -1
        return value if 0 <= value <= 1024 ** 4 else None

    def qa_repair_counts(self) -> dict[str, int]:
        """Show actual durable QA retries, never projected completion."""
        present = self.store.db.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='table' "
            "AND name='qa_repair_attempts'").fetchone()[0]
        if not present:
            return {}
        row = self.store.db.execute(
            "SELECT COUNT(*) AS total, COUNT(DISTINCT mission_id) AS tasks "
            "FROM qa_repair_attempts").fetchone()
        blocked = self.store.db.execute("""
            SELECT COUNT(*) FROM missions m
            WHERE m.state='BLOCKED' AND EXISTS (
                SELECT 1 FROM qa_repair_attempts r WHERE r.mission_id=m.id)
        """).fetchone()[0]
        return {"attempts": int(row["total"]), "missions": int(row["tasks"]),
                "blocked": int(blocked)}

    def scoped_qa_counts(self) -> dict[str, int]:
        """Advisory-only status for the UI, never a certification badge."""
        exists = self.store.db.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='table' "
            "AND name='scoped_qa_advisories'").fetchone()[0]
        if not exists:
            return {}
        return {row["status"]: row["count"] for row in self.store.db.execute(
            "SELECT q.status, COUNT(*) AS count FROM scoped_qa_advisories q "
            "JOIN missions m ON m.id=q.mission_id "
            "WHERE m.state='QA_PENDING' AND q.candidate_sha=m.candidate_sha "
            "GROUP BY q.status ORDER BY q.status")}

    def scoped_qa_missions(self, *, limit: int = 100) -> list[dict]:
        """Bounded local QA list, exact-SHA matched, no report contents."""
        if not 1 <= limit <= 500:
            raise ValueError("QA list limit must be between 1 and 500")
        if not self.scoped_qa_counts():
            return []
        return [dict(row) for row in self.store.db.execute(
            "SELECT m.id AS mission_id,q.candidate_sha,q.status,q.checked_epoch "
            "FROM scoped_qa_advisories q JOIN missions m ON m.id=q.mission_id "
            "WHERE m.state='QA_PENDING' AND q.candidate_sha=m.candidate_sha "
            "ORDER BY q.checked_epoch DESC, m.id LIMIT ?", (limit,))]

    def closure_status(self):
        """Check every signed acceptance proof before claiming roadmap closure."""
        from .closure import RoadmapClosure
        return RoadmapClosure(self.store).inspect()

    def requirement_coverage(self):
        """Live read-only requirement/evidence report for the Control Center."""
        from .coverage import RequirementCoverage
        return RequirementCoverage(self.store).summary()

    def requirement_page(self, *, after_mission_id: str = "",
                         after_criterion: int = -1, limit: int = 100):
        """Paginate criteria with proof status; no false certified badges."""
        from .coverage import RequirementCoverage
        return RequirementCoverage(self.store).page(
            after_mission_id=after_mission_id,
            after_criterion=after_criterion, limit=limit)

    def preview_roadmap_change(self, raw: str):
        """Inspect a new direction without modifying existing user work."""
        from .roadmap_replan import SafeRoadmapReplanner
        return SafeRoadmapReplanner(self.store).preview(raw)

    def preview_roadmap_direction(self, raw: str):
        """Classify one additional direction before its atomic append."""
        from .roadmap_replan import SafeRoadmapReplanner
        return SafeRoadmapReplanner(self.store).preview_direction(raw)

    def append_roadmap_direction(self, raw: str, *, source: str):
        """Add user directions without requiring all old roadmap tasks again."""
        from .roadmap_replan import SafeRoadmapReplanner
        return SafeRoadmapReplanner(self.store).append_direction(raw, source=source)

    def amend_roadmap(self, raw: str, *, source: str):
        """Apply only safe READY-state amendments, retaining SHA/proof history."""
        from .roadmap_replan import SafeRoadmapReplanner
        return SafeRoadmapReplanner(self.store).apply(raw, source=source)

    def import_roadmap(self, raw: str, *, source: str):
        """Accept a versioned DAG without granting any new permissions.

        Called by a trusted local operator/UI host. The importer verifies
        dependencies and commits the version plus tasks atomically. A roadmap
        never authorizes its own execution.
        """
        from .roadmap_import import RoadmapImporter
        return RoadmapImporter(self.store).import_text(raw, source=source)

    def prepare_research_brief(self, mission_id: str, *, model_config: Path):
        """Explicit operator action, advisory R&D proposal, no mission execution."""
        from .research_brief import ResearchBriefService
        return ResearchBriefService(self.store).prepare(
            mission_id, config_path=model_config)

    def pause(self) -> None:
        self.store.set_paused(True)

    def resume(self) -> None:
        self.store.set_paused(False)

    def request_recovery(self, mission_id: str) -> None:
        """Request one new auditable inspection without bypassing quarantine."""
        from .state_store import StoreError
        with self.store._transaction():
            row = self.store.db.execute(
                "SELECT state FROM missions WHERE id=?", (mission_id,)
            ).fetchone()
            if row is None or row['state'] != 'RECOVERY_REQUIRED':
                raise StoreError("Only quarantined missions can be re-inspected")
            self.store._event(mission_id, 'RECOVERY_SCAN_REQUESTED')

    def request_stop(self) -> None:
        with self.store._transaction():
            self.store.db.execute("INSERT INTO settings(key,value) VALUES('stop_requested','1') "
                                  "ON CONFLICT(key) DO UPDATE SET value='1'")
            self.store._event(None, "STOP_REQUESTED")

    def clear_stop_for_restart(self) -> None:
        """Trusted operator action only: never resume a STOP implicitly."""
        with self.store._transaction():
            self.store.require_project_activation()
            self.store.db.execute("INSERT INTO settings(key,value) VALUES('stop_requested','0') "
                                  "ON CONFLICT(key) DO UPDATE SET value='0'")
            self.store._event(None, "STOP_RESET")
