"""Versioned core schema upgrades, with verified snapshot before mutation.

Schema upgrades require the trusted daemon's exclusive lease. Offline
project migration is an explicit operator preparation, not runtime activation.
Failures never silently continue with a partly upgraded database.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import os
from pathlib import Path
import re
import secrets
import sqlite3
import tempfile
import time
from typing import TYPE_CHECKING

from .sqlite_backup import create_snapshot, restore_snapshot, digest_file, Snapshot, BackupError
from .schema import (
    MODEL_SCHEMA_V1, RUNTIME_SCHEMA_V2, RUNTIME_SCHEMA_V3,
    RUNTIME_SCHEMA_V4, RUNTIME_SCHEMA_V5, apply_schema,
)
from .state_store import StateStore, StoreError, _PROJECT_SCOPE_KEY, _PROJECT_MIGRATION_KEY

if TYPE_CHECKING:
    from .project_registry import ProjectRegistry

CURRENT_SCHEMA = 5
SHA256 = re.compile(r'^[0-9a-f]{64}$')


@dataclass(frozen=True)
class Upgrade:
    from_version: int
    to_version: int
    backup: Snapshot | None


@dataclass(frozen=True)
class ProjectMigration:
    database: Path
    source_digest: str
    profile_digest: str
    mission_count: int
    schema_version: int


def _validate_legacy_project(db: sqlite3.Connection, repository: str) -> tuple[int, int]:
    """Accept only a stopped, single-repository legacy snapshot.

    Preserve the complete database rather than reconstructing selected rows.
    Explicitly refuse mixed histories instead of silently filtering them.
    """
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if not 0 <= version <= CURRENT_SCHEMA:
        raise StoreError("Unsupported legacy schema version")
    tables = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"missions", "grants", "events", "settings"} <= tables:
        raise StoreError("Not a legacy Holding database")
    if db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') LIMIT 1").fetchone():
        raise StoreError("Unexpected legacy database executable schema")
    settings = dict(db.execute("SELECT key,value FROM settings WHERE key IN (?,?,?)",
                               (_PROJECT_SCOPE_KEY, _PROJECT_MIGRATION_KEY, "stop_requested")))
    if _PROJECT_SCOPE_KEY in settings or _PROJECT_MIGRATION_KEY in settings:
        raise StoreError("Snapshot already belongs to a project")
    if settings.get("stop_requested") != "1":
        raise StoreError("Stop the legacy installation before making a snapshot")
    if ("daemon_lease" in tables and
            db.execute("SELECT 1 FROM daemon_lease LIMIT 1").fetchone()):
        raise StoreError("Legacy daemon lease must be released before migration")
    if db.execute("SELECT 1 FROM missions WHERE state='RUNNING' LIMIT 1").fetchone():
        raise StoreError("Legacy work still running; reconcile before migration")
    # These are the canonical tables that carry a Git repository identity.
    for table, field in (
        ("missions", "repo"), ("grants", "repo"), ("roadmap_versions", "repo"),
        ("github_sync_attempts", "repo"), ("github_sync_context", "repo"),
        ("github_authorization_grants", "repo"),
        ("project_chat_sessions", "repository"), ("project_workplans", "repository"),
    ):
        if table in tables and db.execute(
                f"SELECT 1 FROM {table} WHERE {field} IS NOT ? LIMIT 1",
                (repository,)).fetchone():
            raise StoreError("Legacy snapshot contains another repository")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise StoreError("Legacy snapshot contains invalid references")
    return version, db.execute("SELECT COUNT(*) FROM missions").fetchone()[0]


def snapshot_stopped_project(registry: ProjectRegistry, name: str, *,
                             expected_profile_digest: str, source: Path,
                             destination: Path) -> Snapshot:
    """Capture a consistent read-only legacy backup after operator shutdown."""
    from .project_registry import _safe_existing, _check_directory_chain
    entry = registry.resolve(name, expected_digest=expected_profile_digest)
    repository = entry.profile.repository
    if repository is None:
        raise StoreError("Legacy Git database requires a Git project")
    source, destination = Path(source).absolute(), Path(destination).absolute()
    _check_directory_chain(source.parent)
    _check_directory_chain(destination.parent)
    if not _safe_existing(source):
        raise StoreError("Legacy database must exist")
    for suffix in ("-wal", "-shm", "-journal"):
        _safe_existing(source.with_name(source.name + suffix))
    try:
        # A read transaction pins validation and the backup to the same state.
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True,
                                     timeout=8, isolation_level=None)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            _validate_legacy_project(db, repository)
            result = create_snapshot(db, destination)
            db.execute("COMMIT")
            return result
    except (sqlite3.Error, BackupError, OSError) as exc:
        raise StoreError("Legacy snapshot could not be created") from exc


def prepare_project_migration(registry: ProjectRegistry, name: str, *,
                              expected_profile_digest: str, snapshot: Path,
                              expected_snapshot_digest: str) -> ProjectMigration:
    """Prepare a stopped, non-authorized copy from an immutable verified backup.

    The legacy database and backup remain untouched. This is not a cutover:
    the operator must retire the old runtime and re-authorize the new one.
    """
    from .project_registry import ProjectRegistry, _check_scope_files, _safe_existing, _check_directory_chain
    if not isinstance(registry, ProjectRegistry):
        raise StoreError("Trusted project registry required")
    if not isinstance(expected_snapshot_digest, str) or not SHA256.fullmatch(expected_snapshot_digest):
        raise StoreError("Exact source snapshot digest required")
    entry = registry.resolve(name, expected_digest=expected_profile_digest)
    repository = entry.profile.repository
    if repository is None:
        raise StoreError("Legacy Git database requires a Git project")
    snapshot = Path(snapshot).absolute()
    _check_directory_chain(snapshot.parent)
    if not _safe_existing(snapshot) or not _safe_existing(snapshot.with_suffix(snapshot.suffix + ".sha256")):
        raise StoreError("Verified snapshot and manifest required")
    for suffix in ("-wal", "-shm", "-journal"):
        if _safe_existing(snapshot.with_name(snapshot.name + suffix)):
            raise StoreError("Source snapshot must be standalone")
    if digest_file(snapshot) != expected_snapshot_digest:
        raise StoreError("Source snapshot digest differs")
    scope = registry.open_scope(name, expected_digest=expected_profile_digest)
    _check_scope_files(scope)
    for suffix in ("", "-wal", "-shm", "-journal"):
        if _safe_existing(scope.database.with_name(scope.database.name + suffix)):
            raise StoreError("Project migration destination must be unused")
    # Stage on the destination volume. The final hard link publishes a fully
    # closed SQLite file without ever replacing another writer's data.
    with tempfile.TemporaryDirectory(prefix=".migration-", dir=scope.root) as folder:
        staged = Path(folder) / "state.sqlite"
        try:
            restore_snapshot(snapshot, staged)
            if digest_file(snapshot) != expected_snapshot_digest:
                raise StoreError("Source snapshot changed during migration")
            with closing(sqlite3.connect(staged, isolation_level=None)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                version, count = _validate_legacy_project(db, repository)
                db.executemany(
                    "INSERT INTO settings(key,value) VALUES(?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    ((_PROJECT_SCOPE_KEY, scope.digest), (_PROJECT_MIGRATION_KEY, "1"),
                     ("paused", "1"), ("stop_requested", "1")))
                # Preserve grant records, but never duplicate usable authority.
                db.execute("UPDATE grants SET enabled=0")
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                              "AND name='github_authorization_grants'").fetchone():
                    db.execute("UPDATE github_authorization_grants SET enabled=0")
                db.execute("INSERT INTO events(ts,mission_id,event,detail) VALUES(?,NULL,?,?)",
                           (int(time.time()), "PROJECT_MIGRATION_PREPARED",
                            f"source_sha256:{expected_snapshot_digest} profile_sha256:{scope.digest}"))
                db.execute("COMMIT")
                if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise StoreError("Migrated database integrity failed")
                if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                    raise StoreError("Migrated database must be standalone")
            _check_directory_chain(scope.root)
            _check_scope_files(scope)
            for suffix in ("", "-wal", "-shm", "-journal"):
                if _safe_existing(scope.database.with_name(scope.database.name + suffix)):
                    raise StoreError("Project migration destination must be unused")
            os.link(staged, scope.database)
        except (sqlite3.Error, BackupError, OSError) as exc:
            raise StoreError("Project migration could not be prepared") from exc
    return ProjectMigration(scope.database, expected_snapshot_digest, scope.digest, count, version)


class SchemaMigrator:
    def __init__(self, store: StateStore, *, backup_dir: Path):
        self.store = store
        self.backup_dir = backup_dir

    def _require_integrity(self) -> None:
        try:
            valid = self.store.integrity_check()
        except sqlite3.DatabaseError as exc:
            raise StoreError('SQLite integrity check failed') from exc
        if not valid:
            raise StoreError('SQLite integrity check failed')

    def ensure(self, *, lease_owner: str) -> Upgrade:
        self.store._assert_daemon_fence(lease_owner)
        self._require_integrity()
        try:
            version = int(self.store.db.execute('PRAGMA user_version').fetchone()[0])
        except (sqlite3.DatabaseError, TypeError, ValueError) as exc:
            raise StoreError('Invalid SQLite schema version') from exc
        if version > CURRENT_SCHEMA:
            raise StoreError('Refusing database created by newer Holding version')
        if version == CURRENT_SCHEMA:
            return Upgrade(version, version, None)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        path = self.backup_dir / (
            f'{self.store.path.name}.before-v{CURRENT_SCHEMA}.{int(time.time())}.{secrets.token_hex(6)}.sqlite'
        )
        snapshot = create_snapshot(self.store.db, path)
        with self.store._transaction():
            self.store._assert_daemon_fence(lease_owner)
            if int(self.store.db.execute('PRAGMA user_version').fetchone()[0]) != version:
                raise StoreError('Concurrent schema version change')
            if version < 1:
                apply_schema(self.store.db, MODEL_SCHEMA_V1)
            if version < 2:
                apply_schema(self.store.db, RUNTIME_SCHEMA_V2)
            if version < 3:
                apply_schema(self.store.db, RUNTIME_SCHEMA_V3)
            if version < 4:
                apply_schema(self.store.db, RUNTIME_SCHEMA_V4)
            if version < 5:
                apply_schema(self.store.db, RUNTIME_SCHEMA_V5)
            self.store.db.execute(f'PRAGMA user_version={CURRENT_SCHEMA}')
            self._require_integrity()
            self.store._event(
                None, 'SCHEMA_MIGRATION',
                f'{version}->{CURRENT_SCHEMA} backup_sha256:{snapshot.digest}',
            )
        return Upgrade(version, CURRENT_SCHEMA, snapshot)

    def register_model(self, *, lease_owner: str, digest_sha256: str, name: str,
                       provider: str, quantization: str, context_measured: int,
                       ram_peak_bytes: int, vram_peak_bytes: int,
                       benchmark_digest: str) -> None:
        if (not SHA256.fullmatch(digest_sha256) or not SHA256.fullmatch(benchmark_digest) or
                not name or not provider or not quantization or
                any(type(v) is not int or v<0 for v in
                    (context_measured, ram_peak_bytes, vram_peak_bytes)) or
                context_measured < 1):
            raise StoreError('Only measured models with verifiable digests may be registered')
        with self.store._transaction():
            self.store._assert_daemon_fence(lease_owner)
            self.store.db.execute('''INSERT INTO model_profiles(
                digest_sha256,model_name,provider,quantization,context_measured,
                ram_peak_bytes,vram_peak_bytes,benchmark_digest,observed_at)
                VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(digest_sha256) DO NOTHING''',
                (digest_sha256,name,provider,quantization,context_measured,
                 ram_peak_bytes,vram_peak_bytes,benchmark_digest,int(time.time())))

    def record_use(self, *, lease_owner: str, mission_id: str, role: str,
                   model_digest_sha256: str, candidate_sha: str = '') -> None:
        if not role or not SHA256.fullmatch(model_digest_sha256):
            raise StoreError('Invalid model assignment')
        with self.store._transaction():
            self.store._assert_daemon_fence(lease_owner)
            self.store.db.execute('''INSERT INTO mission_model_usage(
                mission_id,role,model_digest_sha256,candidate_sha,observed_at)
                VALUES(?,?,?,?,?)''',
                (mission_id,role,model_digest_sha256,candidate_sha,int(time.time())))
            self.store._event(mission_id, 'MODEL_ROLE_USED', role + ':' + model_digest_sha256)
