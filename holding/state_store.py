"""Durable, atomic local task queue for Atlas Holding.

This is orchestration infrastructure, not an executor: it cannot validate Doctor
artifacts, create Git worktrees, or authenticate a user. Grants are inserted only
by an external, authenticated onboarding component (not by model tool calls).
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import time
from typing import Iterable, Iterator, TYPE_CHECKING

from .autonomy import (Decision, KNOWN_OPERATIONS, LOCAL_OPERATIONS, Mission, StandingGrant,
                       choose_next, operations_for_resource)
from .schema import CORE_SCHEMA, LOCAL_SERVICE_SCHEMA, apply_schema
from .standing_grant import (
    StandingGrantError, authorize_operation, serialize_github_authorization,
    validate_standing_grant_record,
)

if TYPE_CHECKING:
    from .project_registry import ProjectScope

_PROJECT_SCOPE_KEY = "project_scope_digest"
_PROJECT_MIGRATION_KEY = "project_migration_pending"

SHA_RE = re.compile(r"^[a-fA-F0-9]{40}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
DIGEST_RE = re.compile(r"^[a-f0-9]{64}$")
SYNC_OPERATIONS = frozenset({
    "github.push", "github.pr_draft", "github.pr_ready",
    "github.ci_trigger", "github.merge",
})
SERVICE_STATUSES = frozenset({
    "UNKNOWN", "PROBING", "ONLINE", "DEGRADED", "OFFLINE", "BLOCKED",
})


class StoreError(RuntimeError):
    pass


class StateStore:
    """SQLite WAL queue. Every mutation is a short BEGIN IMMEDIATE transaction.

    Intended as the *single process* persistence layer for a daemon. Multiple
    store objects are safe to compete for a task; only one can acquire it.
    """

    def __init__(self, path: str | Path, *, _project_scope: ProjectScope | None = None):
        self.path = Path(path)
        self._project_scope = _project_scope
        if _project_scope is not None:
            from .project_registry import ProjectScope
            if not isinstance(_project_scope, ProjectScope) or self.path != _project_scope.database:
                raise StoreError("Invalid project storage scope")
            _project_scope.verify()
        else:
            # Legacy callers may not initialize an unbound database inside a
            # reserved project space. The SQLite marker also protects copies.
            marker = self.path.parent / "identity"
            if (self.path.name == "state.sqlite"
                    and self.path.parent.parent.name == "project-data"
                    and self.path.parent.name.startswith("p-")
                    and (marker.exists() or marker.is_symlink())):
                raise StoreError("Scoped database requires an explicit project identity")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), isolation_level=None, timeout=8)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA busy_timeout=8000")
            if self.db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise StoreError("SQLite database is invalid or corrupt")
            # Check ownership before setting WAL or creating any tables.
            self._verify_project_scope()
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA synchronous=FULL")
            if self._project_scope is None:
                apply_schema(self.db, CORE_SCHEMA)
                self.db.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('paused', '0')")
            else:
                # The identity and first schema are one durable operation.
                # A concurrent open must observe the same identity.
                with self._transaction():
                    self._verify_project_scope()
                    apply_schema(self.db, CORE_SCHEMA)
                    self.db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",
                                    (_PROJECT_SCOPE_KEY, self._project_scope.digest))
                    self.db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES ('paused','0')")
        except StoreError:
            self.db.close()
            raise
        except sqlite3.DatabaseError as exc:
            self.db.close()
            raise StoreError("SQLite database is invalid or corrupt") from exc

    def _verify_project_scope(self) -> None:
        settings = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'").fetchone()
        row = (self.db.execute("SELECT value FROM settings WHERE key=?", (_PROJECT_SCOPE_KEY,)).fetchone()
               if settings else None)
        if self._project_scope is None:
            if row is not None:
                raise StoreError("Scoped database requires an explicit project identity")
            return
        if row is not None:
            if row["value"] != self._project_scope.digest:
                raise StoreError("Database belongs to another project or profile revision")
        elif self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' LIMIT 1").fetchone():
            raise StoreError("Existing database has no project identity; explicit migration required")

    @property
    def project_scope(self) -> ProjectScope | None:
        return self._project_scope

    def require_project_binding(self, scope: ProjectScope | None) -> None:
        """A repository name alone cannot identify a scoped Git runtime."""
        if self._project_scope != scope:
            raise StoreError("Adapter and database belong to different project scopes")

    def require_project_repository(self, repo: str) -> None:
        """Enforce the existing Git mission boundary for scoped stores only."""
        if self._project_scope is None:
            return
        expected = self._project_scope.profile.repository
        if expected is None:
            raise StoreError("Local project requires a non-Git service contract")
        if repo != expected:
            raise StoreError("Repository differs from project storage scope")

    @property
    def local_resource(self) -> str | None:
        scope = self._project_scope
        return "local:" + scope.digest if scope is not None and scope.profile.kind == "local" else None

    def require_mission_resource(self, resource: str, operation: str) -> None:
        if self.local_resource is not None:
            if resource != self.local_resource or operation not in LOCAL_OPERATIONS:
                raise StoreError("Local project requires a non-Git service contract")
            return
        if operation not in KNOWN_OPERATIONS or resource.startswith("local:"):
            raise StoreError("Local service requires its exact registered project")
        self.require_project_repository(resource)

    def grant_local_service(self, operations: frozenset[str], *, expires_epoch: int,
                            enabled: bool = True) -> None:
        """Trusted operator consent only; roadmap import cannot call this."""
        resource = self.local_resource
        if (resource is None or not isinstance(operations, frozenset) or not operations
                or not operations <= LOCAL_OPERATIONS or type(expires_epoch) is not int
                or expires_epoch < 0 or type(enabled) is not bool):
            raise StoreError("Invalid local service grant scope")
        with self._transaction():
            self._write_grant_rows(StandingGrant(resource, operations, expires_epoch, enabled))
            self._event(None, "LOCAL_SERVICE_GRANT_CHANGED", ",".join(sorted(operations)))

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> StateStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        else:
            self.db.execute("COMMIT")

    def _event(self, task: str | None, name: str, detail: str = "") -> None:
        self.db.execute(
            "INSERT INTO events(ts,mission_id,event,detail) VALUES(?,?,?,?)",
            (int(time.time()), task, name, detail[:1200]),
        )

    @staticmethod
    def _mission(row: sqlite3.Row) -> Mission:
        return Mission(
            id=row["id"], repo=row["repo"], operation=row["operation"],
            dependencies=tuple(json.loads(row["dependencies"])),
            priority=row["priority"], state=row["state"],
            candidate_sha=row["candidate_sha"], evidence_sha=row["evidence_sha"],
            external_required=bool(row["external_required"]),
            product_decision_required=bool(row["product_decision_required"]),
            failures_without_progress=row["failures_without_progress"],
        )

    def missions(self) -> tuple[Mission, ...]:
        missions = tuple(self._mission(r) for r in self.db.execute("SELECT * FROM missions ORDER BY id"))
        for mission in missions:
            # Unknown historical unscoped operations are left to the scheduler's
            # existing BLOCKED decision, but reserved local identities never leak.
            if self._project_scope is not None or mission.repo.startswith("local:"):
                self.require_mission_resource(mission.repo, mission.operation)
        return missions

    def mission(self, mission_id: str) -> Mission | None:
        """Fetch one exact mission through the existing primary key index."""
        row = self.db.execute(
            "SELECT id,repo,operation,dependencies,priority,state,candidate_sha,"
            "evidence_sha,external_required,product_decision_required,failures_without_progress "
            "FROM missions WHERE id=?", (mission_id,)).fetchone()
        if row is None:
            return None
        result = self._mission(row)
        if self._project_scope is not None or result.repo.startswith("local:"):
            self.require_mission_resource(result.repo, result.operation)
        return result

    def _grants(self) -> tuple[StandingGrant, ...]:
        grouped: dict[tuple[str, int, bool], set[str]] = {}
        for row in self.db.execute("SELECT * FROM grants"):
            if self._project_scope is not None or row["repo"].startswith("local:"):
                self.require_mission_resource(row["repo"], row["operation"])
            key = (row["repo"], row["expires_epoch"], bool(row["enabled"]))
            grouped.setdefault(key, set()).add(row["operation"])
        return tuple(StandingGrant(k[0], frozenset(ops), k[1], k[2]) for k, ops in grouped.items())

    def add_missions(self, missions: Iterable[Mission]) -> None:
        incoming = tuple(missions)
        if not incoming:
            return
        for mission in incoming:
            self.require_project_repository(mission.repo)
            if isinstance(mission.repo, str) and mission.repo.startswith("local:"):
                raise StoreError("Local service requires a registered typed roadmap")
        with self._transaction():
            old = self.missions()
            seen = {m.id for m in old}
            if any(not m.id or m.id in seen or m.state != "READY" or
                   not m.repo or m.operation not in KNOWN_OPERATIONS for m in incoming):
                raise StoreError("Only unique, known-operation, READY missions may be added")
            if len({m.id for m in incoming}) != len(incoming):
                raise StoreError("Duplicate mission IDs in import")
            checked = choose_next((*old, *incoming), (), now_epoch=int(time.time()), online=False)
            if checked.action == "BLOCKED" and checked.reason in {
                "Dependency cycle", "Unknown dependency", "Duplicate or blank task IDs",
                "Task missing exact repository", "Missing or stale completion evidence",
            }:
                raise StoreError(checked.reason)
            now = int(time.time())
            for m in incoming:
                self.db.execute(
                    """INSERT INTO missions(
                       id,repo,operation,dependencies,priority,state,candidate_sha,evidence_sha,
                       external_required,product_decision_required,failures_without_progress,updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (m.id, m.repo, m.operation, json.dumps(m.dependencies), m.priority, m.state,
                     m.candidate_sha, m.evidence_sha, int(m.external_required),
                     int(m.product_decision_required), m.failures_without_progress, now),
                )
                self._event(m.id, "MISSION_IMPORTED", m.operation)

    @staticmethod
    def _validate_onboarding_grant(grant: StandingGrant) -> None:
        if (not isinstance(grant, StandingGrant)
                or not isinstance(grant.repository, str)
                or not REPO_RE.fullmatch(grant.repository)
                or any(part in {".", ".."} for part in grant.repository.split("/"))
                or not isinstance(grant.operations, frozenset) or not grant.operations
                or any(not isinstance(op, str) or op not in KNOWN_OPERATIONS
                       for op in grant.operations)
                or type(grant.expires_epoch) is not int or grant.expires_epoch < 0
                or type(grant.enabled) is not bool):
            raise StoreError("Invalid grant scope")

    def _write_grant_rows(self, grant: StandingGrant) -> None:
        self.require_project_activation()
        for operation in sorted(grant.operations):
            self.db.execute(
                """INSERT INTO grants(repo,operation,expires_epoch,enabled) VALUES(?,?,?,?)
                   ON CONFLICT(repo,operation) DO UPDATE SET
                   expires_epoch=excluded.expires_epoch, enabled=excluded.enabled""",
                (grant.repository, operation, grant.expires_epoch, int(grant.enabled)),
            )

    def grant_for_onboarding(self, grant: StandingGrant) -> None:
        """Add operations from trusted setup; never expose this as an LLM tool."""
        self._validate_onboarding_grant(grant)
        self.require_project_repository(grant.repository)
        with self._transaction():
            self._write_grant_rows(grant)
            self._event(None, "GRANT_CHANGED", f"{grant.repository}: {','.join(sorted(grant.operations))}")

    def replace_grant_for_onboarding(self, grant: StandingGrant) -> None:
        """Atomically replace one repository's operations after trusted consent.

        This is the safe path for reducing a standing grant: omitted operations
        are removed in the same transaction before the new scope becomes visible.
        """
        self._validate_onboarding_grant(grant)
        self.require_project_repository(grant.repository)
        with self._transaction():
            self.db.execute("DELETE FROM grants WHERE repo=?", (grant.repository,))
            self._write_grant_rows(grant)
            self._event(None, "GRANT_REPLACED",
                        f"{grant.repository}: {','.join(sorted(grant.operations))}")

    def revoke(self, repo: str) -> None:
        if (not isinstance(repo, str) or not REPO_RE.fullmatch(repo)
                or any(part in {".", ".."} for part in repo.split("/"))):
            raise StoreError("Invalid exact repository")
        self.require_project_repository(repo)
        with self._transaction():
            self.db.execute("UPDATE grants SET enabled=0 WHERE repo=?", (repo,))
            if self.db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='github_authorization_grants'").fetchone():
                self.db.execute(
                    "UPDATE github_authorization_grants SET enabled=0 WHERE repo=?",
                    (repo,))
            self._event(None, "GRANT_REVOKED", repo)

    def install_github_grant_for_onboarding(
        self, raw_grant: bytes, *, expected_record_sha256: str,
        observed_account_id: str, expected_policy_sha: str,
        repository: str, now_epoch: int, lease_owner: str,
    ) -> None:
        """Persist authenticated consent metadata; never stores a GitHub token."""
        self.require_project_repository(repository)
        try:
            record = validate_standing_grant_record(
                raw_grant, expected_record_sha256=expected_record_sha256,
                expected_policy_sha=expected_policy_sha,
                observed_account_id=observed_account_id,
                repository=repository, now_epoch=now_epoch)
        except StandingGrantError as exc:
            raise StoreError("Invalid GitHub onboarding grant") from exc
        with self._transaction():
            self.require_project_activation()
            self._assert_daemon_fence(lease_owner)
            try:
                self.db.execute(
                    """INSERT INTO github_authorization_grants(
                       repo,raw_grant,grant_sha256,account_id,policy_sha,
                       expires_epoch,enabled,updated_epoch)
                       VALUES(?,?,?,?,?,?,1,?)
                       ON CONFLICT(repo) DO UPDATE SET
                       raw_grant=excluded.raw_grant,
                       grant_sha256=excluded.grant_sha256,
                       account_id=excluded.account_id,
                       policy_sha=excluded.policy_sha,
                       expires_epoch=excluded.expires_epoch,
                       enabled=1,updated_epoch=excluded.updated_epoch""",
                    (repository, raw_grant, record.grant_sha256,
                     record.account_id, record.policy_sha,
                     record.expires_at, now_epoch))
            except sqlite3.OperationalError as exc:
                raise StoreError("GitHub grant schema is not installed") from exc
            self._event(None, "GITHUB_GRANT_INSTALLED",
                        f"{repository}:{record.grant_id}:{record.grant_sha256}")

    def github_authorization_receipt(
        self, *, repository: str, operation: str, branch: str,
        candidate_sha: str, expected_account_id: str,
        expected_policy_sha: str, now_epoch: int,
    ) -> tuple[bytes, str]:
        """Revalidate persisted consent and bind a fresh exact-SHA receipt."""
        self.require_project_repository(repository)
        self.require_project_activation()
        try:
            row = self.db.execute(
                "SELECT * FROM github_authorization_grants WHERE repo=?",
                (repository,)).fetchone()
        except sqlite3.OperationalError as exc:
            raise StoreError("GitHub grant schema is not installed") from exc
        if row is None or not bool(row["enabled"]):
            raise StoreError("No active GitHub authorization grant")
        if (row["account_id"] != expected_account_id
                or row["policy_sha"] != expected_policy_sha
                or type(row["raw_grant"]) is not bytes
                or type(row["expires_epoch"]) is not int
                or type(row["enabled"]) is not int
                or row["expires_epoch"] <= now_epoch):
            raise StoreError("GitHub authorization metadata is stale")
        try:
            decision = authorize_operation(
                row["raw_grant"],
                expected_record_sha256=row["grant_sha256"],
                expected_policy_sha=expected_policy_sha,
                observed_account_id=expected_account_id,
                repository=repository, operation=operation,
                now_epoch=now_epoch, branch=branch,
                candidate_sha=candidate_sha)
            receipt = serialize_github_authorization(decision)
        except StandingGrantError as exc:
            raise StoreError("GitHub authorization revalidation failed") from exc
        return receipt, hashlib.sha256(receipt).hexdigest()

    def migration_pending(self) -> bool:
        if self._project_scope is None:
            return False
        return self.db.execute("SELECT 1 FROM settings WHERE key=?",
                               (_PROJECT_MIGRATION_KEY,)).fetchone() is not None

    def require_project_activation(self) -> None:
        if self.migration_pending():
            raise StoreError("Project migration pending explicit cutover")

    def set_paused(self, paused: bool) -> None:
        with self._transaction():
            if not paused:
                self.require_project_activation()
            self.db.execute("UPDATE settings SET value=? WHERE key='paused'", ("1" if paused else "0",))
            self._event(None, "PAUSED" if paused else "RESUMED")

    def _paused(self) -> bool:
        row = self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
        return row is not None and row["value"] == "1"

    def background_suspended(self) -> bool:
        """Durable Pause/STOP gate shared by daemon, scoped QA and proof intake.

        Read inside BEGIN IMMEDIATE when claiming or settling work, so a
        concurrent control-plane STOP cannot interleave with that mutation.
        """
        if self._paused() or self.migration_pending():
            return True
        row = self.db.execute(
            "SELECT value FROM settings WHERE key='stop_requested'").fetchone()
        return row is not None and row["value"] == "1"

    def _assert_daemon_fence(self, lease_owner: str | None) -> None:
        """Verify ownership within BEGIN IMMEDIATE before changing mission state.

        Legacy direct StateStore callers can omit a lease; the autonomous daemon
        MUST pass its unique owner token at every state transition.
        """
        if lease_owner is None:
            return
        row = self.db.execute(
            "SELECT owner,expires_epoch FROM daemon_lease WHERE singleton=1"
        ).fetchone()
        if row is None or row["owner"] != lease_owner or row["expires_epoch"] <= int(time.time()):
            raise StoreError("DAEMON_LEASE_LOST")

    def worker_demand(self, *, now_epoch: int | None = None) -> frozenset[str]:
        """Advisory operation set for health probes; never authorizes a claim.

        This projection does not deserialize the full DAG or load a model.
        The canonical scheduler still checks all invariants under its lease.
        """
        if self.background_suspended():
            return frozenset()
        now = int(time.time()) if now_epoch is None else now_epoch
        rows = self.db.execute("""
            SELECT DISTINCT m.repo,m.operation
              FROM missions m
              JOIN grants g ON g.repo=m.repo AND g.operation=m.operation
             WHERE m.state='READY' AND m.product_decision_required=0
               AND m.failures_without_progress<3
               AND g.enabled=1 AND g.expires_epoch>?
               AND NOT EXISTS (SELECT 1 FROM missions WHERE state='RUNNING')
               AND NOT EXISTS (
                 SELECT 1 FROM json_each(m.dependencies) d
                 LEFT JOIN missions p ON p.id=d.value
                 WHERE p.id IS NULL OR p.state!='DONE'
                    OR p.candidate_sha='' OR p.candidate_sha!=p.evidence_sha
               )
        """, (now,))
        operations = set()
        for row in rows:
            self.require_mission_resource(row["repo"], row["operation"])
            operations.add(row["operation"])
        return frozenset(operations)

    def claim_next(self, *, online: bool, now_epoch: int | None = None,
                   lease_owner: str | None = None,
                   supported_operations: frozenset[str] | None = None) -> Decision:
        """Atomically choose and claim one mission; never dispatch an executor here."""
        if self.local_resource is not None and not lease_owner:
            raise StoreError("Local service dispatch requires a daemon lease")
        now = int(time.time()) if now_epoch is None else now_epoch
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            if self._paused():
                return Decision("WAIT", None, "Holding paused")
            if self.background_suspended():
                return Decision("WAIT", None, "Holding stopped")
            choice = choose_next(self.missions(), self._grants(), now_epoch=now, online=online,
                                 supported_operations=supported_operations)
            if choice.action == "RUN" and choice.mission_id:
                if self._project_scope is not None and not lease_owner:
                    raise StoreError("Scoped dispatch requires a daemon lease")
                updated = self.db.execute(
                    "UPDATE missions SET state='RUNNING', updated_at=? WHERE id=? AND state='READY'",
                    (now, choice.mission_id),
                )
                if updated.rowcount != 1:
                    raise StoreError("Mission was already claimed")
                self._event(choice.mission_id, "MISSION_CLAIMED", choice.reason)
            return choice

    def _transition(self, mission_id: str, source: str, destination: str, reason: str = "") -> None:
        updated = self.db.execute(
            "UPDATE missions SET state=?,updated_at=? WHERE id=? AND state=?",
            (destination, int(time.time()), mission_id, source),
        )
        if updated.rowcount != 1:
            raise StoreError(f"Invalid transition for {mission_id}: expected {source}")
        self._event(mission_id, f"{source}_TO_{destination}", reason)

    def local_service_spec(self, mission_id: str) -> str:
        from .local_service import document_spec
        mission = self.mission(mission_id)
        if self.local_resource is None or mission is None or mission.operation not in LOCAL_OPERATIONS:
            raise StoreError("Expected registered local service mission")
        row = self.db.execute("SELECT spec_json FROM mission_specs WHERE id=?", (mission_id,)).fetchone()
        if row is None:
            raise StoreError("Local service specification missing")
        document_spec(row[0], mission_id)
        return row[0]

    def local_service_authorized(self, mission_id: str, *, lease_owner: str) -> bool:
        if not lease_owner:
            return False
        self._assert_daemon_fence(lease_owner)
        mission = self.mission(mission_id)
        return bool(self.local_resource and mission is not None
                    and mission.state == "RUNNING" and not self.background_suspended()
                    and any(g.allows(mission.repo, mission.operation, int(time.time()))
                            for g in self._grants()))

    def recover_local_services(self, *, lease_owner: str) -> tuple[str, ...]:
        """Only immutable, create-only local operations may replay after a crash."""
        if self.local_resource is None or not lease_owner:
            raise StoreError("Local recovery requires its project and lease")
        from .local_service import LocalServiceError
        # Avoid a writer transaction on every idle tick when no recovery exists.
        if not self.db.execute("SELECT 1 FROM missions WHERE state='RECOVERY_REQUIRED' "
                               "AND operation='document_import' LIMIT 1").fetchone():
            return ()
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            if self.background_suspended():
                return ()
            recovered = []
            for row in self.db.execute(
                    "SELECT id FROM missions WHERE state='RECOVERY_REQUIRED' "
                    "AND operation='document_import' ORDER BY id").fetchall():
                try:
                    self.local_service_spec(row["id"])
                except (StoreError, LocalServiceError):
                    continue
                self._transition(row["id"], "RECOVERY_REQUIRED", "READY",
                                 "Create-only service; retry revalidates every existing export")
                recovered.append(row["id"])
            return tuple(recovered)

    def complete_local_service(self, result, *, lease_owner: str) -> None:
        """Settle only verified on-disk artifact evidence, never a worker's PASS string."""
        from .local_service import LocalServiceResult, LocalServiceError, verify_document_result, digest_text
        if not isinstance(result, LocalServiceResult) or not self.local_service_authorized(
                result.mission_id, lease_owner=lease_owner):
            raise StoreError("Local service not authorized at settlement")
        scope = self.project_scope
        raw = self.local_service_spec(result.mission_id)
        try:
            receipt = verify_document_result(
                scope, raw, result, check_sources=True,
                should_stop=lambda: not self.local_service_authorized(
                    result.mission_id, lease_owner=lease_owner))
        except LocalServiceError:
            raise
        except (OSError, ValueError) as exc:
            raise LocalServiceError("Local artifact verification unavailable") from exc
        digest = digest_text(receipt)
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            if (not self.local_service_authorized(result.mission_id, lease_owner=lease_owner)
                    or self.local_service_spec(result.mission_id) != raw):
                raise StoreError("Local service authorization or specification changed")
            apply_schema(self.db, LOCAL_SERVICE_SCHEMA)
            self.db.execute(
                "INSERT INTO local_service_receipts VALUES(?,?,?,?,?)",
                (result.mission_id, result.spec_sha256, digest, receipt, int(time.time())))
            self._transition(result.mission_id, "RUNNING", "DONE", "verified local artifact:" + digest)
            self.db.execute(
                "UPDATE missions SET candidate_sha=?,evidence_sha=?,failures_without_progress=0 WHERE id=?",
                (digest, digest, result.mission_id))

    def verify_local_prerequisite(self, mission_id: str) -> None:
        from .local_service import LocalServiceError
        try:
            self.local_service_receipt(mission_id)
        except (StoreError, OSError, ValueError) as exc:
            raise LocalServiceError("Local prerequisite evidence unavailable: " + mission_id) from exc

    def local_service_receipt(self, mission_id: str) -> dict:
        from .local_service import LocalServiceResult, verify_document_result, digest_text
        mission = self.mission(mission_id)
        if (self.local_resource is None or mission is None or mission.state != "DONE"
                or not DIGEST_RE.fullmatch(mission.candidate_sha)
                or mission.candidate_sha != mission.evidence_sha):
            raise StoreError("No completed local service evidence")
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                               "AND name='local_service_receipts'").fetchone():
            raise StoreError("Missing local service receipt")
        row = self.db.execute("SELECT * FROM local_service_receipts WHERE mission_id=?",
                              (mission_id,)).fetchone()
        raw_spec = self.local_service_spec(mission_id)
        if (row is None or row["receipt_sha256"] != mission.candidate_sha
                or digest_text(row["receipt_json"]) != mission.candidate_sha
                or row["spec_sha256"] != digest_text(raw_spec)):
            raise StoreError("Local service receipt is stale or damaged")
        from .local_service import LocalServiceError
        try:
            receipt = json.loads(row["receipt_json"])
            result = LocalServiceResult(mission_id, row["spec_sha256"],
                                        tuple(sorted(receipt["exports"].items())))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LocalServiceError("Malformed local service receipt") from exc
        if verify_document_result(self.project_scope, raw_spec, result) != row["receipt_json"]:
            raise StoreError("Local service receipt does not match artifacts")
        return {"receipt_sha256": mission.candidate_sha, **receipt}

    def checkpoint(self, mission_id: str, candidate_sha: str, *,
                   lease_owner: str | None = None) -> None:
        """Store a code checkpoint. A checkpoint is NOT Doctor/CI verification."""
        if self.local_resource is not None:
            raise StoreError("Local service requires verified artifact evidence, not Git SHA")
        if not SHA_RE.fullmatch(candidate_sha):
            raise StoreError("Candidate SHA must be a real Git SHA-1 object ID")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            prior = self.db.execute(
                "SELECT candidate_sha FROM missions WHERE id=? AND state='RUNNING'",
                (mission_id,)).fetchone()
            if prior is None:
                raise StoreError("Checkpoint requires a RUNNING mission")
            if prior["candidate_sha"] == candidate_sha.lower():
                # A failed SHA can never be "repaired" by resubmitting the
                # same commit. Keep the existing QA history and retry budget.
                raise StoreError("UNCHANGED_CANDIDATE_SHA")
            self._transition(mission_id, "RUNNING", "QA_PENDING")
            self.db.execute(
                "UPDATE missions SET candidate_sha=?,evidence_sha='', "
                "failures_without_progress=0 WHERE id=?",
                (candidate_sha.lower(), mission_id),
            )

    def register_test_verdict(
        self, mission_id: str, *, candidate_sha: str, evidence_sha: str,
        verdict: str, runner: str, artifact_id: str,
    ) -> None:
        """Legacy string-only attestations are not sufficient to mark DONE.

        Only the independently privileged ProofVerifier.apply() can accept
        an actual signed Doctor/CI artifact bound to the candidate SHA.
        """
        raise StoreError("Unauthenticated text verdict refused; use ProofVerifier.apply")

    def fail_running(self, mission_id: str, reason: str, *, max_attempts: int = 3,
                     lease_owner: str | None = None) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            row = self.db.execute(
                "SELECT failures_without_progress FROM missions WHERE id=? AND state='RUNNING'",
                (mission_id,),
            ).fetchone()
            if row is None:
                raise StoreError("Only running tasks can fail")
            attempts = row[0] + 1
            self._transition(mission_id, "RUNNING", "BLOCKED" if attempts >= max_attempts else "READY", reason)
            self.db.execute(
                "UPDATE missions SET failures_without_progress=? WHERE id=?", (attempts, mission_id)
            )

    def defer_running(self, mission_id: str, reason: str, *, lease_owner: str) -> None:
        """Return a safely untouched external mission to READY without a retry."""
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            self._transition(mission_id, "RUNNING", "READY", reason[:160])

    def block_running(self, mission_id: str, reason: str, *, lease_owner: str) -> None:
        """Persist a deterministic external safety refusal without fake retries."""
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            self._transition(mission_id, "RUNNING", "BLOCKED", reason[:160])

    def complete_github_sync_mission(
        self, mission_id: str, *, sync_operation: str, branch: str,
        candidate_sha: str, idempotency_key: str, lease_owner: str,
    ) -> None:
        """Set DONE only from this exact operation's settled durable journal."""
        operation_map = {
            "push": "github.push", "ready_for_review": "github.pr_ready",
            "merge": "github.merge",
        }
        if (sync_operation not in operation_map.values()
                or not BRANCH_RE.fullmatch(branch) or branch.startswith("refs/")
                or branch in {"main", "master"} or ".." in branch or "//" in branch
                or not SHA_RE.fullmatch(candidate_sha)
                or not DIGEST_RE.fullmatch(idempotency_key)):
            raise StoreError("Invalid verified GitHub synchronization result")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            mission = self.db.execute(
                "SELECT repo,operation,external_required FROM missions "
                "WHERE id=? AND state='RUNNING'", (mission_id,)).fetchone()
            if (mission is None or not bool(mission["external_required"])
                    or operation_map.get(mission["operation"]) != sync_operation):
                raise StoreError("Mission does not match GitHub synchronization result")
            proof = self.db.execute(
                """SELECT 1 FROM github_sync_attempts
                   WHERE operation=? AND repo=? AND branch=? AND candidate_sha=?
                   AND idempotency_key=? AND status='SUCCEEDED' LIMIT 1""",
                (sync_operation, mission["repo"], branch,
                 candidate_sha.lower(), idempotency_key)).fetchone()
            if proof is None:
                raise StoreError("GitHub synchronization has no settled exact-SHA proof")
            self._transition(
                mission_id, "RUNNING", "DONE",
                f"verified sync:{sync_operation}:{idempotency_key}")
            self.db.execute(
                "UPDATE missions SET candidate_sha=?,evidence_sha=?,"
                "failures_without_progress=0 WHERE id=?",
                (candidate_sha.lower(), candidate_sha.lower(), mission_id))

    def interrupt_running(self, mission_id: str, *, lease_owner: str, reason: str) -> None:
        """Quarantine an interrupted worker without consuming its retry budget.

        No automatic replay is safe until Git journal/worktree inspection.
        """
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            self._transition(mission_id, "RUNNING", "RECOVERY_REQUIRED", reason[:160])

    def quarantine_interrupted(self, *, lease_owner: str | None = None) -> tuple[str, ...]:
        """On daemon restart: NEVER automatically rerun an interrupted writer."""
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            ids = [r[0] for r in self.db.execute("SELECT id FROM missions WHERE state='RUNNING'")]
            for task in ids:
                self._transition(task, "RUNNING", "RECOVERY_REQUIRED", "Interrupted process; inspect worktree")
            return tuple(ids)

    def acknowledge_recovery(self, mission_id: str, *, safe_worktree_confirmed: bool,
                             lease_owner: str | None = None) -> None:
        """Must be called by a Git/worktree repair service, never by the LLM."""
        if self.local_resource is not None:
            raise StoreError("Local service requires its own replay contract")
        if not safe_worktree_confirmed:
            raise StoreError("Worktree inspection has not succeeded")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            self._transition(mission_id, "RECOVERY_REQUIRED", "READY")

    def recover_verified_commit(self, mission_id: str, candidate_sha: str, *,
                                lease_owner: str) -> None:
        """Recovery coordinator only: checkpoint a Git-verified interrupted commit.

        Does NOT accept a Doctor PASS, and cannot transition to DONE.
        """
        if self.local_resource is not None:
            raise StoreError("Local service cannot recover a Git commit")
        if not SHA_RE.fullmatch(candidate_sha):
            raise StoreError("Invalid recovered Git SHA")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            self._transition(mission_id, "RECOVERY_REQUIRED", "QA_PENDING",
                             "Verified Git commit recovered; QA still required")
            self.db.execute(
                "UPDATE missions SET candidate_sha=?,evidence_sha='' WHERE id=?",
                (candidate_sha.lower(), mission_id),
            )

    def events(self, limit: int = 100) -> list[dict]:
        if not 1 <= limit <= 10000:
            raise ValueError("limit must be 1..10000")
        return [dict(row) for row in self.db.execute(
            "SELECT * FROM events ORDER BY seq DESC LIMIT ?", (limit,)
        )]

    def save_service_health(
        self, *, service: str, status: str, observed_at: int | None,
        consecutive_successes: int, consecutive_failures: int,
        retry_attempts: int, retry_not_before: int | None, reason: str | None,
        updated_epoch: int, lease_owner: str,
    ) -> None:
        """Persist one newer service observation without accepting time reversal."""
        integers = (consecutive_successes, consecutive_failures, retry_attempts, updated_epoch)
        if (service not in {"github", "context7", "firecrawl"}
                or status not in SERVICE_STATUSES
                or any(type(value) is not int or value < 0 for value in integers)
                or retry_attempts > 5
                or (observed_at is not None
                    and (type(observed_at) is not int or observed_at < 0))
                or (retry_not_before is not None
                    and (type(retry_not_before) is not int or retry_not_before < 0))
                or (reason is not None and (not isinstance(reason, str) or len(reason) > 160))
                or (observed_at is None) != (status == "UNKNOWN")
                or observed_at is not None and updated_epoch < observed_at
                or retry_not_before is not None
                and (observed_at is None or retry_not_before <= observed_at)
                or consecutive_successes and consecutive_failures
                or status == "ONLINE" and consecutive_successes < 2
                or status == "BLOCKED" and not reason):
            raise StoreError("Invalid external service health")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            prior = self.db.execute(
                "SELECT observed_at FROM external_service_health WHERE service=?",
                (service,),
            ).fetchone()
            if (prior is not None and (observed_at is None
                    or prior["observed_at"] is not None
                    and observed_at <= prior["observed_at"])):
                raise StoreError("STALE_SERVICE_OBSERVATION")
            self.db.execute(
                """INSERT INTO external_service_health(
                   service,status,observed_at,consecutive_successes,consecutive_failures,
                   retry_attempts,retry_not_before,reason,updated_epoch)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(service) DO UPDATE SET
                   status=excluded.status, observed_at=excluded.observed_at,
                   consecutive_successes=excluded.consecutive_successes,
                   consecutive_failures=excluded.consecutive_failures,
                   retry_attempts=excluded.retry_attempts,
                   retry_not_before=excluded.retry_not_before,
                   reason=excluded.reason, updated_epoch=excluded.updated_epoch""",
                (service, status, observed_at, consecutive_successes,
                 consecutive_failures, retry_attempts, retry_not_before,
                 reason, updated_epoch),
            )
            self._event(None, "SERVICE_HEALTH", f"{service}:{status}")

    def service_health(self, service: str) -> dict | None:
        if service not in {"github", "context7", "firecrawl"}:
            raise StoreError("Invalid external service")
        row = self.db.execute(
            "SELECT * FROM external_service_health WHERE service=?", (service,)
        ).fetchone()
        return None if row is None else dict(row)

    def _validate_sync_identity(
        self, operation: str, repo: str, branch: str, candidate_sha: str,
        idempotency_key: str,
    ) -> None:
        # Legacy authorization receipts and privileged brokers bind a repository,
        # not a project digest. Even two projects of the same repository must
        # not share that authority. Reject before reading or writing a journal.
        self.require_project_binding(None)
        if (operation not in SYNC_OPERATIONS
                or not isinstance(repo, str) or not REPO_RE.fullmatch(repo)
                or any(part in {".", ".."} for part in repo.split("/"))
                or not isinstance(branch, str) or not BRANCH_RE.fullmatch(branch)
                or branch in {"main", "master"} or branch.startswith("refs/")
                or ".." in branch or "//" in branch
                or not isinstance(candidate_sha, str) or not SHA_RE.fullmatch(candidate_sha)
                or candidate_sha != candidate_sha.lower()
                or not isinstance(idempotency_key, str)
                or not DIGEST_RE.fullmatch(idempotency_key)):
            raise StoreError("Invalid GitHub synchronization identity")

    def begin_sync_attempt(
        self, *, operation: str, repo: str, branch: str, candidate_sha: str,
        attempt: int, idempotency_key: str, updated_epoch: int,
        lease_owner: str, recovery_context: bytes | None = None,
        recovery_context_sha256: str | None = None,
    ) -> None:
        """Atomically persist PENDING before any privileged network mutation."""
        self._validate_sync_identity(
            operation, repo, branch, candidate_sha, idempotency_key)
        if (type(attempt) is not int or not 1 <= attempt <= 3
                or type(updated_epoch) is not int or updated_epoch < 0):
            raise StoreError("Invalid GitHub synchronization attempt")
        if ((recovery_context is None) != (recovery_context_sha256 is None)
                or recovery_context is not None and (
                    not isinstance(recovery_context, bytes)
                    or not 1 <= len(recovery_context) <= 16 * 1024
                    or not isinstance(recovery_context_sha256, str)
                    or not DIGEST_RE.fullmatch(recovery_context_sha256)
                    or hashlib.sha256(recovery_context).hexdigest()
                    != recovery_context_sha256)):
            raise StoreError("Invalid synchronization recovery context")
        candidate_sha = candidate_sha.lower()
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            rows = self.db.execute(
                """SELECT attempt,status,retryable,idempotency_key,updated_epoch
                   FROM github_sync_attempts
                   WHERE operation=? AND repo=? AND branch=? AND candidate_sha=?
                   ORDER BY attempt""",
                (operation, repo, branch, candidate_sha),
            ).fetchall()
            foreign_key = self.db.execute(
                """SELECT 1 FROM github_sync_attempts WHERE idempotency_key=?
                   AND (operation<>? OR repo<>? OR branch<>? OR candidate_sha<>?)
                   LIMIT 1""",
                (idempotency_key, operation, repo, branch, candidate_sha),
            ).fetchone()
            if foreign_key is not None:
                raise StoreError("Synchronization idempotency key reused across identities")
            if any(row["idempotency_key"] != idempotency_key for row in rows):
                raise StoreError("Synchronization idempotency key changed")
            if [row["attempt"] for row in rows] != list(range(1, len(rows) + 1)):
                raise StoreError("Synchronization attempt sequence has gaps")
            if any(row["status"] != "FAILED" or not row["retryable"] for row in rows):
                raise StoreError("Synchronization operation is pending or terminal")
            expected = 1 if not rows else rows[-1]["attempt"] + 1
            if attempt != expected:
                raise StoreError("Unexpected synchronization attempt number")
            if rows and updated_epoch <= rows[-1]["updated_epoch"]:
                raise StoreError("STALE_SYNCHRONIZATION_ATTEMPT")
            self.db.execute(
                """INSERT INTO github_sync_attempts(
                   operation,repo,branch,candidate_sha,attempt,status,retryable,
                   idempotency_key,updated_epoch) VALUES(?,?,?,?,?,'PENDING',0,?,?)""",
                (operation, repo, branch, candidate_sha, attempt,
                 idempotency_key, updated_epoch),
            )
            if recovery_context is not None:
                self.db.execute(
                    """INSERT INTO github_sync_context(
                       operation,repo,branch,candidate_sha,attempt,pre_state,
                       pre_state_sha256,recorded_epoch) VALUES(?,?,?,?,?,?,?,?)""",
                    (operation, repo, branch, candidate_sha, attempt,
                     recovery_context, recovery_context_sha256, updated_epoch),
                )
            self._event(None, "SYNC_ATTEMPT_STARTED",
                        f"{operation}:{repo}:{candidate_sha}:{attempt}")

    def finish_sync_attempt(
        self, *, operation: str, repo: str, branch: str, candidate_sha: str,
        attempt: int, idempotency_key: str, status: str, retryable: bool,
        updated_epoch: int, lease_owner: str,
    ) -> None:
        """Settle exactly one PENDING attempt; terminal rows are immutable."""
        self._validate_sync_identity(
            operation, repo, branch, candidate_sha, idempotency_key)
        if (type(attempt) is not int or not 1 <= attempt <= 3
                or status not in {"SUCCEEDED", "FAILED", "BLOCKED"}
                or type(retryable) is not bool
                or (status != "FAILED" and retryable)
                or type(updated_epoch) is not int or updated_epoch < 0):
            raise StoreError("Invalid synchronization verdict")
        with self._transaction():
            self._assert_daemon_fence(lease_owner)
            updated = self.db.execute(
                """UPDATE github_sync_attempts SET status=?,retryable=?,updated_epoch=?
                   WHERE operation=? AND repo=? AND branch=? AND candidate_sha=?
                   AND attempt=? AND idempotency_key=? AND status='PENDING'
                   AND updated_epoch<=?""",
                (status, int(retryable), updated_epoch, operation, repo, branch,
                 candidate_sha.lower(), attempt, idempotency_key, updated_epoch),
            )
            if updated.rowcount != 1:
                raise StoreError("Synchronization attempt is missing or already settled")
            self._event(None, "SYNC_ATTEMPT_FINISHED",
                        f"{operation}:{repo}:{candidate_sha.lower()}:{attempt}:{status}")

    def sync_attempts(
        self, *, operation: str, repo: str, branch: str, candidate_sha: str,
    ) -> tuple[dict, ...]:
        self._validate_sync_identity(
            operation, repo, branch, candidate_sha, "0" * 64)
        return tuple(dict(row) for row in self.db.execute(
            """SELECT * FROM github_sync_attempts
               WHERE operation=? AND repo=? AND branch=? AND candidate_sha=?
               ORDER BY attempt""",
            (operation, repo, branch, candidate_sha.lower()),
        ))

    def sync_recovery_context(
        self, *, operation: str, repo: str, branch: str,
        candidate_sha: str, attempt: int,
    ) -> dict | None:
        self._validate_sync_identity(
            operation, repo, branch, candidate_sha, "0" * 64)
        if type(attempt) is not int or not 1 <= attempt <= 3:
            raise StoreError("Invalid synchronization attempt")
        row = self.db.execute(
            """SELECT pre_state,pre_state_sha256,recorded_epoch
               FROM github_sync_context WHERE operation=? AND repo=? AND branch=?
               AND candidate_sha=? AND attempt=?""",
            (operation, repo, branch, candidate_sha.lower(), attempt),
        ).fetchone()
        if row is None:
            return None
        try:
            raw = bytes(row["pre_state"])
            digest = row["pre_state_sha256"]
        except (KeyError, TypeError, ValueError) as exc:
            raise StoreError(
                "Malformed synchronization recovery context") from exc
        if (not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest)
                or hashlib.sha256(raw).hexdigest() != digest):
            raise StoreError("Synchronization recovery context integrity mismatch")
        return {
            "pre_state": raw,
            "pre_state_sha256": digest,
            "recorded_epoch": row["recorded_epoch"],
        }

    def integrity_check(self) -> bool:
        return self.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
