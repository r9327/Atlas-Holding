"""Trusted operator CLI for persisted, non-executing Holding project profiles.

Usage: python -m holding.project_registry_cli --root PATH list|register|select|clear
Selecting a profile never launches a model, process, test or Git write.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .project_profile import InvalidProjectProfile
from .project_plan_binding import ProjectPlanBindingError, bind_selected_project_plan
from .roadmap_contract import MAX_ROADMAP_BYTES
from .project_registry import ProjectRegistry, ProjectRegistryError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Holding multi-project config (no execution)")
    parser.add_argument("--root", type=Path, required=True, help="local profile registry folder")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    register = actions.add_parser("register")
    register.add_argument("file", type=Path)
    register.add_argument("--expected-digest", help="mandatory when replacing an existing profile")
    select = actions.add_parser("select")
    select.add_argument("name")
    select.add_argument("--expected-digest", required=True)
    actions.add_parser("clear")
    scope = actions.add_parser("scope", help="reserve or reopen an isolated local data space")
    scope.add_argument("name")
    scope.add_argument("--expected-digest", required=True)
    documents = actions.add_parser("import-documents", help="explicit local document batch")
    documents.add_argument("name")
    documents.add_argument("--expected-digest", required=True)
    documents.add_argument("--id-field", default="id")
    documents.add_argument("--max-files", type=int)
    documents.add_argument("--max-bytes", type=int)
    local_plan = actions.add_parser("import-local-roadmap")
    local_plan.add_argument("name")
    local_plan.add_argument("--expected-digest", required=True)
    local_plan.add_argument("file", type=Path)
    for action in ("amend-local-roadmap", "append-local-direction"):
        revision = actions.add_parser(action)
        revision.add_argument("name")
        revision.add_argument("--expected-digest", required=True)
        revision.add_argument("file", type=Path)
        revision.add_argument("--preview", action="store_true")
    local_grant = actions.add_parser("authorize-local-documents")
    local_grant.add_argument("name")
    local_grant.add_argument("--expected-digest", required=True)
    local_grant.add_argument("--expires-epoch", type=int, required=True)
    local_grant.add_argument("--revoke", action="store_true")
    local_run = actions.add_parser("run-local")
    local_run.add_argument("name")
    local_run.add_argument("--expected-digest", required=True)
    local_run.add_argument("--once", action="store_true")
    receipt = actions.add_parser("local-receipt")
    receipt.add_argument("name")
    receipt.add_argument("--expected-digest", required=True)
    receipt.add_argument("mission_id")
    local_control = actions.add_parser("control-local")
    local_control.add_argument("name")
    local_control.add_argument("--expected-digest", required=True)
    local_control.add_argument("command", choices=("status", "pause", "resume", "stop", "clear-stop",
                                                          "coverage", "closure"))
    backup = actions.add_parser("snapshot-legacy", help="backup a stopped legacy database")
    backup.add_argument("name")
    backup.add_argument("--expected-digest", required=True)
    backup.add_argument("--source", type=Path, required=True)
    backup.add_argument("--destination", type=Path, required=True)
    migrate = actions.add_parser("prepare-migration", help="stage a stopped legacy snapshot, without activation")
    migrate.add_argument("name")
    migrate.add_argument("--expected-digest", required=True)
    migrate.add_argument("--snapshot", type=Path, required=True)
    migrate.add_argument("--snapshot-digest", required=True)
    check = actions.add_parser("verify-plan")
    check.add_argument("file", type=Path, help="planner-produced, exact-SHA roadmap")
    check.add_argument("--expected-profile-digest", required=True)
    check.add_argument("--snapshot-sha", required=True)
    check.add_argument("--source-digest", required=True)
    args = parser.parse_args(argv)
    try:
        registry = ProjectRegistry(args.root)
        if args.action == "verify-plan":
            if (args.file.is_symlink() or not args.file.is_file() or
                    args.file.stat().st_size > MAX_ROADMAP_BYTES):
                raise ProjectPlanBindingError("roadmap must be a bounded regular file")
            binding = bind_selected_project_plan(
                registry, args.file.read_bytes(),
                expected_profile_digest=args.expected_profile_digest,
                expected_snapshot_sha=args.snapshot_sha,
                expected_source_digest=args.source_digest,
            )
            out = {
                "status": binding.status,
                "profile": binding.profile_name,
                "profile_digest": binding.profile_digest,
                "repository": binding.repository,
                "branch": binding.branch,
                "snapshot_sha": binding.snapshot_sha,
                "source_digest": binding.source_digest,
                "ready_lots": list(binding.initially_ready_lots),
                "importable_lots": list(binding.importable_lots),
                "deferred_lots": list(binding.deferred_lots),
                "lot_count": len(binding.lot_ids),
                "execution_performed": False,
            }
        elif args.action == "register":
            if args.file.is_symlink() or not args.file.is_file() or args.file.stat().st_size > 65536:
                raise ProjectRegistryError("profile input must be a bounded regular file")
            result = registry.register(args.file.read_text(encoding="utf-8"),
                                       expected_digest=args.expected_digest)
            out = {"status": "REGISTERED", "name": result.profile.name,
                   "digest": result.digest, "selected": result.selected}
        elif args.action == "select":
            result = registry.select(args.name, expected_digest=args.expected_digest)
            out = {"status": "SELECTED", "name": result.profile.name,
                   "repository": result.profile.repository, "digest": result.digest}
        elif args.action == "scope":
            result = registry.open_scope(args.name, expected_digest=args.expected_digest)
            out = {"status": "SCOPE_READY", "name": result.profile.name,
                   "kind": result.profile.kind, "digest": result.digest,
                   "database": str(result.database), "workspace": str(result.workspace),
                   "artifacts": str(result.artifacts), "execution_performed": False}
        elif args.action == "import-documents":
            from dataclasses import asdict
            from .control import ControlPlane
            from .state_store import StoreError
            try:
                with ControlPlane.for_project(registry, args.name, expected_digest=args.expected_digest) as control:
                    result = control.import_project_documents(
                        id_field=args.id_field, max_files=args.max_files, max_total_bytes=args.max_bytes)
            except StoreError as exc:
                raise ProjectRegistryError(str(exc)) from exc
            out = {"status": "EXPORTED", "project": args.name, "profile_digest": args.expected_digest,
                   "mission_certified": False, **asdict(result)}
        elif args.action in {"import-local-roadmap", "amend-local-roadmap", "append-local-direction",
                             "authorize-local-documents", "local-receipt", "run-local", "control-local"}:
            from dataclasses import asdict
            from .control import ControlPlane
            from .state_store import StoreError
            from .service import HoldingService, ServiceSettings, termination_signals
            from .local_service import LocalServiceError
            try:
                scope = registry.existing_scope(args.name, expected_digest=args.expected_digest)
                if scope.profile.kind != "local":
                    raise StoreError("Explicit local project required")
                if args.action == "run-local":
                    settings = ServiceSettings(scope.database, project_scope=scope)
                    with HoldingService.from_local_services(settings) as service, termination_signals(service):
                        service.start()
                        outcome = service.run(max_ticks=1 if args.once else None)
                        out = asdict(outcome)
                else:
                    with ControlPlane.for_project(registry, args.name, expected_digest=args.expected_digest) as control:
                        if args.action in {"import-local-roadmap", "amend-local-roadmap", "append-local-direction"}:
                            if args.file.is_symlink() or not args.file.is_file():
                                raise StoreError("Existing regular roadmap file required")
                            with args.file.open("rb") as stream:
                                raw = stream.read(MAX_ROADMAP_BYTES + 1)
                            if len(raw) > MAX_ROADMAP_BYTES:
                                raise StoreError("Roadmap exceeds intake limit")
                            raw_text = raw.decode("utf-8")
                            if args.action == "import-local-roadmap":
                                result = control.import_roadmap(raw_text, source="operator:local-roadmap")
                            elif args.action == "amend-local-roadmap":
                                result = (control.preview_roadmap_change(raw_text) if args.preview else
                                          control.amend_roadmap(raw_text, source="operator:local-amendment"))
                            else:
                                result = (control.preview_roadmap_direction(raw_text) if args.preview else
                                          control.append_roadmap_direction(raw_text, source="operator:local-direction"))
                            out = asdict(result)
                        elif args.action == "authorize-local-documents":
                            import time
                            if not args.revoke and args.expires_epoch <= int(time.time()):
                                raise StoreError("Local grant expiration must be in the future")
                            control.store.grant_local_service(frozenset({"document_import"}),
                                expires_epoch=args.expires_epoch, enabled=not args.revoke)
                            out = {"status": "REVOKED" if args.revoke else "AUTHORIZED",
                                   "project_digest": scope.digest}
                        elif args.action == "control-local":
                            if args.command == "coverage":
                                out = asdict(control.requirement_coverage())
                            elif args.command == "closure":
                                out = asdict(control.closure_status())
                            else:
                                if args.command != "status":
                                    commands = {"pause": control.pause, "resume": control.resume,
                                                "stop": control.request_stop, "clear-stop": control.clear_stop_for_restart}
                                    commands[args.command]()
                                out = asdict(control.snapshot())
                        else:
                            out = control.store.local_service_receipt(args.mission_id)
            except (StoreError, LocalServiceError) as exc:
                raise ProjectRegistryError(str(exc)) from exc
        elif args.action == "snapshot-legacy":
            from .migrations import snapshot_stopped_project
            from .state_store import StoreError
            try:
                snapshot = snapshot_stopped_project(
                    registry, args.name, expected_profile_digest=args.expected_digest,
                    source=args.source, destination=args.destination)
            except StoreError as exc:
                raise ProjectRegistryError(str(exc)) from exc
            out = {"status": "LEGACY_SNAPSHOT", "database": str(snapshot.database),
                   "digest": snapshot.digest, "bytes_written": snapshot.bytes_written,
                   "execution_performed": False}
        elif args.action == "prepare-migration":
            from .migrations import prepare_project_migration
            from .state_store import StoreError
            try:
                result = prepare_project_migration(
                    registry, args.name, expected_profile_digest=args.expected_digest,
                    snapshot=args.snapshot, expected_snapshot_digest=args.snapshot_digest)
            except StoreError as exc:
                raise ProjectRegistryError(str(exc)) from exc
            out = {"status": "MIGRATION_PREPARED", "database": str(result.database),
                   "source_digest": result.source_digest, "profile_digest": result.profile_digest,
                   "mission_count": result.mission_count, "schema_version": result.schema_version,
                   "execution_performed": False, "activated": False}
        elif args.action == "clear":
            registry.clear_selection()
            out = {"status": "SELECTION_CLEARED"}
        else:
            entries = registry.list_entries()
            out = {"status": "READ_ONLY", "profiles": [
                {"name": item.profile.name, "repository": item.profile.repository,
                 "checkout_dir": item.profile.checkout_dir,
                 "digest": item.digest, "selected": item.selected}
                for item in entries
            ]}
    except (ProjectRegistryError, ProjectPlanBindingError, InvalidProjectProfile, OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, ensure_ascii=False),
              file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
