"""Holdings selected-project -> real mission-import safety gate.

Planner DAGs are not executable missions. This adapter accepts a separate,
explicit operational plan only if every lot, dependency and acceptance agrees
with a validated exact-SHA planner plan for the selected project. The trusted
ControlPlane importer remains responsible for durable atomic state changes;
this module never supplies process authority, merge rights or shell commands.
"""
from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from .project_plan_binding import _verified_project_plan
from .project_registry import ProjectRegistry, _registry_lock
from .roadmap_contract import MAX_ROADMAP_BYTES


class ProjectMissionGateError(ValueError):
    pass


_ALLOWED_OPERATIONS = frozenset({
    "plan", "code", "local_test", "commit", "push", "open_pr", "read_ci",
})


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record = {}
    for key, value in pairs:
        if key in record:
            raise ProjectMissionGateError("duplicate mission JSON field")
        record[key] = value
    return record


def import_verified_project_missions(
    registry: ProjectRegistry,
    planner_bytes: bytes,
    operations_text: str,
    *,
    expected_profile_digest: str,
    expected_snapshot_sha: str,
    expected_source_digest: str,
    runtime_repository: str,
    source: str,
    trusted_importer: Callable[..., object],
    project_name: str | None = None,
    runtime_profile_digest: str | None = None,
) -> object:
    """Import through the genuine engine importer, only after strict binding.

    The registry lock prevents changing project selection during the import.
    The *actual* control plane must independently authorize execution later.
    """
    if not isinstance(runtime_repository, str) or not runtime_repository or "/" not in runtime_repository:
        raise ProjectMissionGateError("trusted runtime repository required")
    if not callable(trusted_importer):
        raise ProjectMissionGateError("trusted mission importer is required")
    if project_name is not None or runtime_profile_digest is not None:
        if (not isinstance(project_name, str) or not project_name
                or runtime_profile_digest != expected_profile_digest):
            raise ProjectMissionGateError("runtime project identity differs from approved profile")
    if not isinstance(source, str) or not source.strip() or len(source) > 500:
        raise ProjectMissionGateError("mission source provenance required")
    if not isinstance(operations_text, str):
        raise ProjectMissionGateError("invalid operational roadmap")
    try:
        encoded = operations_text.encode("utf-8")
    except UnicodeError as exc:
        raise ProjectMissionGateError("invalid operational encoding") from exc
    if not 1 <= len(encoded) <= MAX_ROADMAP_BYTES:
        raise ProjectMissionGateError("operational roadmap exceeds size budget")
    try:
        document = json.loads(operations_text, object_pairs_hook=_unique,
                              parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    except ProjectMissionGateError:
        raise
    except (ValueError, RecursionError, UnicodeError) as exc:
        raise ProjectMissionGateError("invalid operational roadmap JSON") from exc
    if (not isinstance(document, dict)
            or not {"repo", "missions"} <= set(document)
            or set(document) - {"repo", "missions", "project_goal"}
            or not isinstance(document["missions"], list)):
        raise ProjectMissionGateError("invalid operational roadmap structure")
    if len(document["missions"]) > 2000:
        raise ProjectMissionGateError("operational task limit exceeded")

    with _registry_lock(registry.directory):
        binding, plan = _verified_project_plan(
            registry, planner_bytes,
            expected_profile_digest=expected_profile_digest,
            expected_snapshot_sha=expected_snapshot_sha,
            expected_source_digest=expected_source_digest,
            project_name=project_name,
        )
        if document["repo"] != binding.repository:
            raise ProjectMissionGateError("operational roadmap targets another project")
        # A selected UI project does not authorize changing the repo of the
        # installed engine, whose canonical root and Git grants are pinned.
        if binding.repository != runtime_repository:
            raise ProjectMissionGateError("selected project differs from installed engine repository")
        # The operational text is still untrusted: it may not invent or alter
        # the product goal authenticated by the exact-source planner plan.
        if document.get("project_goal") != plan.project_goal:
            raise ProjectMissionGateError("operational project goal differs from verified planner")
        lots = {lot.lot_id: lot for lot in plan.lots}
        # The live importer persists every imported mission as READY. Use the
        # same exact-SHA preflight classification exposed by verify-plan to
        # exclude restricted lots and all their dependent descendants.
        importable = set(binding.importable_lots)
        if not importable:
            raise ProjectMissionGateError(
                "no independently importable planner lots; replan required"
            )
        mission_ids = set()
        for mission in document["missions"]:
            if not isinstance(mission, dict):
                raise ProjectMissionGateError("mission is not an object")
            if not {"id", "operation", "acceptance"} <= set(mission) or set(mission) - {
                "id", "operation", "acceptance", "depends_on", "priority",
                "external_required", "product_decision_required",
            }:
                raise ProjectMissionGateError("unexpected mission shape")
            identifier = mission["id"]
            if not isinstance(identifier, str) or identifier not in lots or identifier in mission_ids:
                raise ProjectMissionGateError("mission IDs differ from approved planner lots")
            mission_ids.add(identifier)
            lot = lots[identifier]
            if identifier not in importable:
                raise ProjectMissionGateError(
                    "restricted or dependent planner lot requires separate replan"
                )
            if (not isinstance(mission["operation"], str)
                    or mission["operation"] not in _ALLOWED_OPERATIONS):
                raise ProjectMissionGateError("unsupported or privileged operation")
            if (mission.get("depends_on", []) != list(lot.dependencies)
                    or mission["acceptance"] != list(lot.acceptance)
                    or type(mission.get("external_required", False)) is not bool
                    or mission.get("external_required", False) != lot.external_evidence_required
                    or mission.get("product_decision_required", False) is not False):
                raise ProjectMissionGateError("mission differs from approved lot")
            priority = mission.get("priority", 0)
            if type(priority) is not int or not -1000 <= priority <= 1000:
                raise ProjectMissionGateError("invalid mission priority")
        if mission_ids != importable:
            raise ProjectMissionGateError("operational roadmap omits importable planner lots")
        # Never trust LLM-shaped strings to grant capabilities. The real
        # ControlPlane importer owns transactional persistence and follow-on
        # authorization is enforced by the engine/lease/standing grants.
        return trusted_importer(operations_text, source=source)
