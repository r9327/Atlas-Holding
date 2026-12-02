"""Durable multi-project profile registry for Holding (trusted operator data only).

Registry actions select configuration; they DO NOT launch agents, execute
commands, edit Git or grant any new capability. An orchestrator must authorize
the repository/branch and adapter independently before running a mission.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat
import tempfile
from functools import wraps

from .project_profile import (
    InvalidProjectProfile, ProjectProfile, load_profile, _unique_json_object,
)

_SCHEMA = "holding-project-registry/v1"
_MAX_BYTES = 4 * 1024 * 1024
_MAX_PROFILES = 128


class ProjectRegistryError(ValueError):
    """Invalid registry state or unauthorized mutation request."""


class ProjectRegistryBusy(ProjectRegistryError):
    """Another cooperating process owns this resource lock."""


@dataclass(frozen=True, slots=True)
class ProfileEntry:
    profile: ProjectProfile
    digest: str
    selected: bool


@dataclass(frozen=True, slots=True)
class ProjectScope:
    """Pinned local paths, not a grant or an executable mission."""
    profile: ProjectProfile
    digest: str
    root: Path

    @property
    def database(self) -> Path:
        return self.root / "state.sqlite"

    @property
    def artifacts(self) -> Path:
        return self.root / "artifacts"

    @property
    def workspace(self) -> Path:
        return self.root / "workspace"

    @property
    def checkout(self) -> Path:
        """Canonical Git checkout location; provisioning is explicit."""
        return self.root / "checkout"

    def _verify_identity(self) -> None:
        if (not self.root.is_absolute() or self.digest != self.profile.digest
                or self.root.name != "p-" + self.profile.name
                or self.root.parent.name != "project-data"):
            raise ProjectRegistryError("invalid project scope identity")
        _check_directory_chain(self.root)
        marker = self.root / "identity"
        if not _safe_existing(marker):
            raise ProjectRegistryError("project scope identity missing")
        expected = _scope_identity(self.profile.name, self.digest)
        with marker.open("rb") as stream:
            if stream.read(len(expected) + 1) != expected:
                raise ProjectRegistryError("project scope identity mismatch")

    def verify(self) -> None:
        self._verify_identity()
        _check_scope_files(self)
        for directory in (self.workspace, self.artifacts):
            if not _safe_existing(directory, directory=True):
                raise ProjectRegistryError("project scope directory missing")
        _safe_existing(self.checkout, directory=True)


def _safe_existing(path: Path, *, directory: bool = False) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ProjectRegistryError("unsafe symlink or reparse point")
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ProjectRegistryError("project path must be a directory")
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ProjectRegistryError("project state must be a single-link regular file")
    return True


def _check_directory_chain(folder: Path, *, allow_missing: bool = False) -> None:
    if ".." in folder.parts:
        raise ProjectRegistryError("registry root has an unsafe ancestor")
    # Inspect the actual entries rather than compare lexical and resolved
    # paths: Windows can expand an ordinary 8.3 path without a reparse point.
    for directory in reversed((folder, *folder.parents)):
        if not _safe_existing(directory, directory=True) and not allow_missing:
            raise ProjectRegistryError("registry directory disappeared")


def _root(folder: Path) -> Path:
    if not isinstance(folder, Path):
        raise ProjectRegistryError("registry root is unsafe")
    folder = folder.absolute()
    _check_directory_chain(folder, allow_missing=True)
    folder.mkdir(parents=True, exist_ok=True)
    _check_directory_chain(folder)
    canonical = folder.resolve(strict=True)
    _check_directory_chain(canonical)
    return canonical


def _scope_directory(folder: Path) -> None:
    if not _safe_existing(folder, directory=True):
        folder.mkdir(exist_ok=True)
    if not _safe_existing(folder, directory=True):
        raise ProjectRegistryError("project directory disappeared")


def _scope_root(folder: Path, name: str) -> Path:
    # Names were validated by the registry. A prefix also avoids Windows
    # device names even for historically valid v1 profile IDs.
    return folder / "project-data" / ("p-" + name)


def _scope_identity(name: str, digest: str) -> bytes:
    return f"project-scope/v1\n{name}\n{digest}\n".encode("ascii")


def _check_scope_files(scope: ProjectScope) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        _safe_existing(scope.database.with_name(scope.database.name + suffix))


def _check_registry_root(folder: Path) -> None:
    _check_directory_chain(folder.absolute())


def _read(folder: Path) -> dict:
    _check_registry_root(folder)
    location = folder / "project-registry.json"
    if not _safe_existing(location):
        return {"schema": _SCHEMA, "selected": None, "profiles": {}}
    if location.stat().st_size > _MAX_BYTES:
        raise ProjectRegistryError("registry exceeds size limit")
    try:
        with location.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ProjectRegistryError("registry exceeds size limit")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object)
        if (not isinstance(data, dict) or set(data) != {"schema", "selected", "profiles"}
                or data["schema"] != _SCHEMA or
                not isinstance(data["profiles"], dict) or
                len(data["profiles"]) > _MAX_PROFILES):
            raise ProjectRegistryError("invalid registry structure")
        profiles: dict = data["profiles"]
        names = set()
        worktrees = set()
        for name, entry in profiles.items():
            if not isinstance(entry, dict) or set(entry) != {"digest", "data"}:
                raise ProjectRegistryError("invalid registry profile entry")
            profile = ProjectProfile.parse(entry["data"])
            if name != profile.name or profile.digest != entry["digest"]:
                raise ProjectRegistryError("profile identity or digest mismatch")
            if profile.checkout_dir.casefold() in worktrees:
                raise ProjectRegistryError("checkout directory reused by multiple projects")
            worktrees.add(profile.checkout_dir.casefold())
            names.add(name)
        if data["selected"] is not None and data["selected"] not in names:
            raise ProjectRegistryError("selected project is missing")
        return data
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError,
            InvalidProjectProfile) as exc:
        if isinstance(exc, ProjectRegistryError):
            raise
        raise ProjectRegistryError("registry content cannot be verified") from exc


def _write(folder: Path, content: dict) -> None:
    location = folder / "project-registry.json"
    _safe_existing(location)
    serialized = json.dumps(content, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":")).encode("utf-8")
    if len(serialized) > _MAX_BYTES:
        raise ProjectRegistryError("registry exceeds size limit")
    _atomic_write(folder, location, serialized)


def _atomic_write(folder: Path, location: Path, serialized: bytes) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".registry-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, location)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def _registry_lock(folder: Path, *, lock_name: str = ".project-registry.lock"):
    """Fail closed when another cooperating process holds this file lock.

    The registry lock and the model-dispatch slot are independent resources.
    """
    if lock_name not in {".project-registry.lock", ".model-dispatch.lock"}:
        raise ProjectRegistryError("Unknown project lock resource")
    _check_registry_root(folder)
    lockfile = folder / lock_name
    _safe_existing(lockfile)
    with lockfile.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ProjectRegistryBusy("another registry writer is active") from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def project_model_slot(scope: ProjectScope):
    """One managed inference dispatch per registry, across daemon processes.

    This is not a GPU reservation or proof that an external Ollama server
    unloaded prior models; independent native resource gates still apply.
    """
    scope.verify()
    with _registry_lock(scope.root.parent, lock_name=".model-dispatch.lock"):
        yield


def _exclusive_registry_write(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with _registry_lock(self.directory):
            return method(self, *args, **kwargs)
    return wrapped


class ProjectRegistry:
    def __init__(self, directory: Path):
        self.directory = _root(directory)

    def list_entries(self) -> tuple[ProfileEntry, ...]:
        data = _read(self.directory)
        return tuple(
            ProfileEntry(ProjectProfile.parse(entry["data"]), entry["digest"],
                         name == data["selected"])
            for name, entry in sorted(data["profiles"].items())
        )

    def selected(self) -> ProfileEntry | None:
        data = _read(self.directory)
        name = data["selected"]
        if name is None:
            return None
        row = data["profiles"][name]
        return ProfileEntry(ProjectProfile.parse(row["data"]), row["digest"], True)

    def resolve(self, name: str, *, expected_digest: str) -> ProfileEntry:
        """Resolve an explicit project independently of the UI selection.

        This is a read-only identity lookup, not an execution grant. A caller
        must still bind the project to its own state and runtime authority.
        """
        if not isinstance(name, str) or not isinstance(expected_digest, str):
            raise ProjectRegistryError("profile identity and digest required")
        data = _read(self.directory)
        row = data["profiles"].get(name)
        if row is None or row["digest"] != expected_digest:
            raise ProjectRegistryError("profile changed or does not exist")
        return ProfileEntry(ProjectProfile.parse(row["data"]), row["digest"],
                            data["selected"] == name)

    def existing_scope(self, name: str, *, expected_digest: str) -> ProjectScope:
        """Resolve an already provisioned identity without allocating folders."""
        entry = self.resolve(name, expected_digest=expected_digest)
        scope = ProjectScope(entry.profile, entry.digest,
                             _scope_root(self.directory, entry.profile.name))
        scope.verify()
        return scope

    @_exclusive_registry_write
    def open_scope(self, name: str, *, expected_digest: str) -> ProjectScope:
        """Reserve/reopen one data space without changing the selected profile.

        Only trusted local operators may use this API. Deployment still needs
        OS access controls; pathname checks are not a sandbox against another
        process with the same filesystem privileges.
        """
        entry = self.resolve(name, expected_digest=expected_digest)
        root = _scope_root(self.directory, entry.profile.name)
        _scope_directory(root.parent)
        _scope_directory(root)
        scope = ProjectScope(entry.profile, entry.digest, root)
        marker = root / "identity"
        if not _safe_existing(marker):
            if any(root.iterdir()):
                raise ProjectRegistryError("unbound project directory is not empty")
            _atomic_write(root, marker, _scope_identity(entry.profile.name, entry.digest))
        scope._verify_identity()
        _scope_directory(scope.artifacts)
        _scope_directory(scope.workspace)
        scope.verify()
        return scope

    @_exclusive_registry_write
    def register(self, raw_profile: str, *, expected_digest: str | None = None) -> ProfileEntry:
        profile = load_profile(raw_profile)
        digest = profile.digest
        data = _read(self.directory)
        entries = data["profiles"]
        old = entries.get(profile.name)
        if old is not None and (expected_digest is None or old["digest"] != expected_digest):
            raise ProjectRegistryError("profile update requires its current digest")
        if old is None and expected_digest is not None:
            raise ProjectRegistryError("cannot replace a missing profile")
        if old is not None:
            previous = ProjectProfile.parse(old["data"])
            if previous.kind != profile.kind or previous.repository != profile.repository:
                raise ProjectRegistryError("project target change requires a new identity")
            if old["digest"] != digest:
                root = _scope_root(self.directory, profile.name)
                if _safe_existing(root.parent, directory=True) and _safe_existing(root, directory=True):
                    raise ProjectRegistryError("scoped profile change requires explicit migration")
        for key, entry in entries.items():
            if key == profile.name:
                continue
            # _read already validated every entry and its canonical fields.
            payload = entry["data"]
            directory = payload.get("checkout_dir", payload.get("workspace_dir"))
            if directory.casefold() == profile.checkout_dir.casefold():
                raise ProjectRegistryError("checkout directory already assigned to another project")
        if old is None and len(entries) >= _MAX_PROFILES:
            raise ProjectRegistryError("maximum profile count reached")
        entries[profile.name] = {"digest": digest, "data": profile.canonical_dict()}
        _write(self.directory, data)
        return ProfileEntry(profile, digest, data["selected"] == profile.name)

    @_exclusive_registry_write
    def select(self, name: str, *, expected_digest: str) -> ProfileEntry:
        data = _read(self.directory)
        row = data["profiles"].get(name)
        if row is None or row["digest"] != expected_digest:
            raise ProjectRegistryError("profile changed or does not exist")
        data["selected"] = name
        _write(self.directory, data)
        return ProfileEntry(ProjectProfile.parse(row["data"]), row["digest"], True)

    @_exclusive_registry_write
    def clear_selection(self) -> None:
        data = _read(self.directory)
        if data["selected"] is not None:
            data["selected"] = None
            _write(self.directory, data)
