"""Pure-data project profiles; never grant permission to execute commands.

A profile describes a project.  Authorization, process spawning and Git writes
belong to the existing orchestrator and its privileged execution boundary.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import re
from typing import Any, Mapping

SCHEMA = "project-profile/v1"
LOCAL_SCHEMA = "project-profile/v2"
_ID = re.compile(r"[a-z][a-z0-9-]{1,47}\Z", re.ASCII)
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z", re.ASCII)
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*\Z", re.ASCII)
_ALLOWED_STAGES = frozenset({"test", "lint", "build"})
_ALLOWED_ADAPTERS = frozenset({"doctor", "graphify", "ai-context"})
_MAX_COMMAND_PARTS = 32
_MAX_PART_LENGTH = 4096
_WINDOWS_DEVICES = frozenset({"con", "prn", "aux", "nul"} |
                             {f"{prefix}{n}" for prefix in ("com", "lpt") for n in range(1, 10)})


class InvalidProjectProfile(ValueError):
    """A profile is malformed or requires unsupported capabilities."""


def _safe_ref(value: object) -> str:
    if not isinstance(value, str) or not _REF.fullmatch(value):
        raise InvalidProjectProfile("branch must be a valid Git work branch")
    if value.lower() in {"main", "master"} or any(
        fragment in value for fragment in ("..", "//", "@{", "\\")
    ) or value.endswith(("/", ".", ".lock")):
        raise InvalidProjectProfile("unsafe branch name")
    return value


def _safe_directory(value: object) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise InvalidProjectProfile("checkout_dir must be a single safe directory name")
    return value


def _safe_commands(raw: object) -> tuple[tuple[str, tuple[str, ...]], ...]:
    if not isinstance(raw, dict) or not raw:
        raise InvalidProjectProfile("commands must have at least one stage")
    if set(raw) - _ALLOWED_STAGES:
        raise InvalidProjectProfile("unsupported stage")
    normalized = []
    for stage, argv in sorted(raw.items()):
        if (not isinstance(argv, list) or not argv or
            len(argv) > _MAX_COMMAND_PARTS or
            any(not isinstance(a, str) or not a or len(a) > _MAX_PART_LENGTH or
                any(ch in a for ch in "\x00\r\n") for a in argv)):
            raise InvalidProjectProfile(f"invalid argv for {stage}")
        # Parser accepts data, not shell strings; executor must still authorize it.
        normalized.append((stage, tuple(argv)))
    return tuple(normalized)


@dataclass(frozen=True, slots=True)
class ProjectProfile:
    name: str
    repository: str | None
    branch: str | None
    checkout_dir: str
    commands: tuple[tuple[str, tuple[str, ...]], ...]
    adapters: tuple[str, ...]

    @property
    def kind(self) -> str:
        return "local" if self.repository is None else "git"

    @classmethod
    def parse(cls, payload: Mapping[str, Any]) -> "ProjectProfile":
        if not isinstance(payload, dict):
            raise InvalidProjectProfile("profile must be a JSON object")
        if payload.get("schema") == LOCAL_SCHEMA:
            if set(payload) != {"schema", "kind", "name", "workspace_dir"} or payload["kind"] != "local":
                raise InvalidProjectProfile("unexpected local project fields")
            name = payload["name"]
            if not isinstance(name, str) or not _ID.fullmatch(name):
                raise InvalidProjectProfile("invalid name")
            workspace = _safe_directory(payload["workspace_dir"])
            if workspace in _WINDOWS_DEVICES:
                raise InvalidProjectProfile("reserved workspace directory")
            return cls(name, None, None, workspace, (), ())
        expected = {"schema", "name", "repository", "branch", "checkout_dir", "commands", "adapters"}
        if set(payload) != expected or payload.get("schema") != SCHEMA:
            raise InvalidProjectProfile("unexpected fields or schema")
        name = payload["name"]
        repository = payload["repository"]
        if not isinstance(name, str) or not _ID.fullmatch(name):
            raise InvalidProjectProfile("invalid name")
        if not isinstance(repository, str) or not _REPO.fullmatch(repository) or ".." in repository:
            raise InvalidProjectProfile("invalid repository")
        adapters = payload["adapters"]
        if (not isinstance(adapters, list) or
            len(adapters) != len(set(a for a in adapters if isinstance(a, str))) or
            any(not isinstance(a, str) or a not in _ALLOWED_ADAPTERS for a in adapters)):
            raise InvalidProjectProfile("unknown or repeated adapter")
        return cls(
            name=name,
            repository=repository,
            branch=_safe_ref(payload["branch"]),
            checkout_dir=_safe_directory(payload["checkout_dir"]),
            commands=_safe_commands(payload["commands"]),
            adapters=tuple(sorted(adapters)),
        )

    def mission_branch_prefix(self) -> str:
        """One namespace for the local Git adapter and independent evidence."""
        if self.repository is None or self.branch is None:
            raise InvalidProjectProfile("Git project profile required")
        prefix = f"{self.branch}/p-{self.name}"
        if (len(prefix) + 81 > 200 or prefix.startswith("refs/")
                or prefix.split("/")[0].lower() in {"main", "master"}
                or any(part.startswith(".") or part.endswith(".lock")
                       for part in prefix.split("/"))):
            raise InvalidProjectProfile("Unsafe project Git branch namespace")
        return prefix

    def mission_branch(self, mission_id: str) -> str:
        if (not isinstance(mission_id, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", mission_id)
                or mission_id.endswith((".", ".lock")) or ".." in mission_id):
            raise InvalidProjectProfile("Unsafe scoped mission branch")
        return f"{self.mission_branch_prefix()}/{mission_id}"

    def canonical_dict(self) -> dict[str, object]:
        if self.kind == "local":
            return {"schema": LOCAL_SCHEMA, "kind": "local", "name": self.name,
                    "workspace_dir": self.checkout_dir}
        return {
            "schema": SCHEMA, "name": self.name, "repository": self.repository,
            "branch": self.branch, "checkout_dir": self.checkout_dir,
            "commands": {name: list(argv) for name, argv in self.commands},
            "adapters": list(self.adapters),
        }

    @property
    def digest(self) -> str:
        data = json.dumps(self.canonical_dict(), ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
        return sha256(data).hexdigest()


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidProjectProfile("duplicate profile JSON field")
        result[key] = value
    return result


def load_profile(text: str) -> ProjectProfile:
    if not isinstance(text, str) or len(text) > 65536:
        raise InvalidProjectProfile("profile text is not bounded")
    try:
        if len(text.encode("utf-8")) > 65536:
            raise InvalidProjectProfile("profile text is not bounded")
        payload = json.loads(text, object_pairs_hook=_unique_json_object)
    except InvalidProjectProfile:
        raise
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise InvalidProjectProfile("invalid JSON") from exc
    return ProjectProfile.parse(payload)
