"""Supervisor-owned contract routing for an already enrolled project.

Neither a roadmap nor a model supplies these routes. A route can narrow the
accepted patch paths, not grant a Git operation. Unknown missions receive the
whole enrolled rule set rather than silently dropping specialized documents.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from .git_worktree import GitSafetyError, validate_contract_paths

_MISSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
_PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z")
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\Z", re.I)


def _portable_patch_path(path: str) -> bool:
    return bool(_PATH.fullmatch(path)
                and all(part not in (".", "..") and not part.startswith((".", "-"))
                        and not part.endswith(".")
                        and not _DEVICE.fullmatch(part.split(".", 1)[0])
                        for part in path.split("/")))


@dataclass(frozen=True)
class ContractRoute:
    mission_id: str
    patch_paths: tuple[str, ...]
    contracts: tuple[str, ...]

    def covers(self, path: str) -> bool:
        # Keep Git's exact pathname semantics. A case-only alias must not
        # silently broaden a route differently on Linux and Windows.
        return _portable_patch_path(path) and any(
            path.startswith(rule) if rule.endswith("/") else path == rule
            for rule in self.patch_paths)


def _paths_for_patch(value: object) -> tuple[str, ...]:
    if type(value) is not list or not 1 <= len(value) <= 32:
        raise GitSafetyError("Route needs bounded explicit patch paths")
    seen = set()
    for path in value:
        if not isinstance(path, str) or not 1 <= len(path) <= 160:
            raise GitSafetyError("Unsafe explicit patch path")
        stem = path.removesuffix("/")
        if not _portable_patch_path(stem) or path.casefold() in seen:
            raise GitSafetyError("Unsafe or duplicate explicit patch path")
        seen.add(path.casefold())
    return tuple(value)


def parse_contract_routes(raw: object, baseline: tuple[str, ...]) -> tuple[ContractRoute, ...]:
    validate_contract_paths(baseline)
    if type(raw) is not dict or not 1 <= len(raw) <= 32:
        raise GitSafetyError("Expected bounded project contract routes")
    routes = []
    docs = dict.fromkeys(baseline)
    seen_ids = set()
    for mission, entry in raw.items():
        if (not isinstance(mission, str) or not _MISSION.fullmatch(mission)
                or mission.casefold() in seen_ids
                or type(entry) is not dict or set(entry) != {"patch_paths", "contracts"}
                or type(entry["contracts"]) is not list):
            raise GitSafetyError("Invalid trusted contract route")
        contracts = tuple(entry["contracts"])
        validate_contract_paths(contracts)
        docs.update(dict.fromkeys(contracts))
        routes.append(ContractRoute(mission, _paths_for_patch(entry["patch_paths"]), contracts))
        seen_ids.add(mission.casefold())
    # Check the fallback too: no case aliases, unrepresentable or overlong union.
    validate_contract_paths(tuple(docs))
    return tuple(sorted(routes, key=lambda rule: rule.mission_id))


def select_contract_paths(baseline: tuple[str, ...], routes: tuple[ContractRoute, ...],
                          mission_id: str) -> tuple[tuple[str, ...], ContractRoute | None]:
    chosen = next((route for route in routes if route.mission_id == mission_id), None)
    selected = (chosen,) if chosen is not None else routes
    return (tuple(dict.fromkeys(path for group in (baseline, *(r.contracts for r in selected))
                                for path in group)), chosen)


def routes_document(routes: tuple[ContractRoute, ...]) -> dict:
    return {entry.mission_id: {"patch_paths": list(entry.patch_paths),
                               "contracts": list(entry.contracts)}
            for entry in routes}
