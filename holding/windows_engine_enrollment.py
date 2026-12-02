"""Approved Windows first-run enrollment of a pinned Holding engine config.

The setup may not launch autonomous agents without an exact agent executable,
canonical Atlas clone, installed GUI+engine pair and protected native files.
This does not connect GitHub, download LLMs or attest engine readiness.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Mapping

from .contract_scope import ContractRoute, parse_contract_routes, routes_document
from .git_worktree import GitSafetyError, validate_contract_paths
from .windows_runtime_payload import verify_runtime_payload, RuntimePayloadError
from .embedded_python_stage import (EmbeddedPythonRelease, EmbeddedRuntimeStage,
                                    verify_staged_embedded_python)

_HEX = re.compile(r"^[0-9a-f]{64}$")
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class EngineEnrollmentError(RuntimeError):
    pass


@dataclass(frozen=True)
class EngineEnrollmentRequest:
    install_root: Path
    runtime_directory: Path
    viewer_sha256: str
    engine_sha256: str
    repository: str
    canonical_root: Path
    workspace: Path
    health_directory: Path
    agent_executable: Path
    agent_sha256: str
    agent_arguments: tuple[Path, ...] = ()
    agent_argument_pins: Mapping[str, str] | None = None
    agent_timeout_seconds: int = 600
    mcp_runtime: EmbeddedRuntimeStage | None = None
    mcp_release: EmbeddedPythonRelease | None = None
    required_contract_paths: tuple[str, ...] | None = None
    contract_routes: tuple[ContractRoute, ...] = ()


@dataclass(frozen=True)
class EngineEnrollment:
    config_path: Path
    config_sha256: str
    status: str
    engine_healthy: bool = False


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical(path: Path, *, directory: bool) -> None:
    if (not isinstance(path, Path) or not path.is_absolute()
            or ".." in path.parts or path.is_symlink()):
        raise EngineEnrollmentError("Trusted canonical enrollment path required")
    try:
        resolved = path.resolve(strict=True)
        good = path.is_dir() if directory else path.is_file()
    except (OSError, ValueError) as exc:
        raise EngineEnrollmentError("Trusted enrollment file or directory unavailable") from exc
    if resolved != path or not good:
        raise EngineEnrollmentError("Untrusted enrollment path or link")


def _validate(request: EngineEnrollmentRequest) -> None:
    if not isinstance(request, EngineEnrollmentRequest):
        raise EngineEnrollmentError("Trusted installer enrollment request required")
    directories = (
        request.install_root, request.runtime_directory,
        request.canonical_root, request.workspace, request.health_directory,
    )
    for directory in directories:
        _canonical(directory, directory=True)
    # A path that merely exists is not enough: starting this service with a
    # non-checkout would fail at GitWorktrees.inspect_canonical() on first boot.
    git_marker = request.canonical_root / ".git"
    if (git_marker.is_symlink() or not
            (git_marker.is_dir() or git_marker.is_file())):
        raise EngineEnrollmentError("Canonical target must be an existing Git checkout")
    if request.runtime_directory.parent != request.install_root / "runtime":
        raise EngineEnrollmentError("Runtime must be installed on selected disk")
    if (not isinstance(request.repository, str) or not _REPO.fullmatch(request.repository)
            or any(part in (".", "..") for part in request.repository.split("/"))
            or type(request.agent_timeout_seconds) is not int
            or not 1 <= request.agent_timeout_seconds <= 3600):
        raise EngineEnrollmentError("Invalid pinned repository or agent timeout")
    if request.required_contract_paths is not None:
        try:
            validate_contract_paths(request.required_contract_paths)
        except GitSafetyError as exc:
            raise EngineEnrollmentError("Invalid trusted project contract scope") from exc
    if (type(request.contract_routes) is not tuple
            or any(type(route) is not ContractRoute for route in request.contract_routes)):
        raise EngineEnrollmentError("Invalid trusted project contract route")
    if request.contract_routes:
        try:
            if len({r.mission_id for r in request.contract_routes}) != len(request.contract_routes):
                raise GitSafetyError("Duplicate contract route")
            parse_contract_routes(routes_document(request.contract_routes),
                                  request.required_contract_paths)
        except (GitSafetyError, TypeError) as exc:
            raise EngineEnrollmentError("Invalid trusted project contract route") from exc
    if (not isinstance(request.agent_arguments, tuple)
            or len(request.agent_arguments) > 8
            or request.agent_argument_pins is None
            or not isinstance(request.agent_argument_pins, Mapping)
            or set(request.agent_argument_pins) != set(map(str, request.agent_arguments))):
        raise EngineEnrollmentError("Every trusted agent argument must be pinned")
    _canonical(request.agent_executable, directory=False)
    # Code that an agent may modify must never become the trusted worker
    # executable (or an executable argument) on the next service start.
    mutable = (request.canonical_root, request.workspace)
    def in_mutable_checkout(path: Path) -> bool:
        return any(path == directory or directory in path.parents
                   for directory in mutable)
    if in_mutable_checkout(request.agent_executable):
        raise EngineEnrollmentError("Agent executable is inside a mutable checkout")
    if (type(request.agent_sha256) is not str or not _HEX.fullmatch(request.agent_sha256)
            or _sha(request.agent_executable) != request.agent_sha256):
        raise EngineEnrollmentError("Trusted agent executable changed")
    for path in request.agent_arguments:
        _canonical(path, directory=False)
        if in_mutable_checkout(path):
            raise EngineEnrollmentError("Pinned agent argument is inside a mutable checkout")
        digest = request.agent_argument_pins[str(path)]
        if type(digest) is not str or not _HEX.fullmatch(digest) or _sha(path) != digest:
            raise EngineEnrollmentError("Trusted agent argument changed")
    if any(type(digest) is not str or not _HEX.fullmatch(digest)
           for digest in (request.viewer_sha256, request.engine_sha256)):
        raise EngineEnrollmentError("Invalid installed runtime pins")
    try:
        verify_runtime_payload(request.runtime_directory, {
            "AtlasHoldingControlCenter.exe": request.viewer_sha256,
            "AtlasHoldingEngine.exe": request.engine_sha256,
        })
    except RuntimePayloadError as exc:
        raise EngineEnrollmentError("Installed runtime pair does not match pins") from exc
    if (request.mcp_runtime is None) != (request.mcp_release is None):
        raise EngineEnrollmentError("Complete pinned installed MCP companion required")
    if request.mcp_runtime is not None:
        runtime, release = request.mcp_runtime, request.mcp_release
        if (type(runtime) is not EmbeddedRuntimeStage
                or type(release) is not EmbeddedPythonRelease
                or runtime.directory.parent != request.install_root / "mcp-python"
                or runtime.directory.name != "python-embedded-" + release.zip_sha256[:16]
                or runtime.python_exe != runtime.directory / "python.exe"
                or runtime.source_sha256 != tuple(sorted(release.module_sha256.items()))):
            raise EngineEnrollmentError("Installed MCP companion differs from release inputs")
        try:
            verified = verify_staged_embedded_python(
                directory=runtime.directory, pin=release)
            if verified.interpreter_sha256 != runtime.interpreter_sha256:
                raise EngineEnrollmentError("Installed MCP Python binary changed")
        except (ValueError, OSError) as exc:
            raise EngineEnrollmentError("Pinned MCP companion integrity invalid") from exc


def _require_native_windows() -> None:
    if os.name != "nt":
        raise EngineEnrollmentError("Native Windows ACL enrollment is required")


def _native_security(paths: tuple[Path, ...]) -> None:
    _require_native_windows()
    from .windows_runtime_acl import (
        validate_runtime_acl, secure_runtime_acl,
    )
    # Never relax permissions on existing user-owned data; the caller must
    # provision protected config/data roots separately before enrollment.
    for path in paths:
        validate_runtime_acl(path)


def protect_approved_install_root(
    install_root: Path, *, approved: bool,
) -> None:
    """Explicitly secure a dedicated Holding root, never a drive/profile root."""
    if approved is not True:
        raise EngineEnrollmentError("Separate Windows root permission consent required")
    _canonical(install_root, directory=True)
    _require_native_windows()
    from .windows_runtime_acl import (
        validate_runtime_acl, secure_runtime_acl, RuntimeAclError,
    )
    # An installer may secure its chosen app folder, not an entire disk,
    # user's home, Windows directory or the containing Programs directory.
    root = Path(install_root.anchor)
    home = Path.home().resolve()
    prohibited = {root, home, home.parent}
    protected_names = {"windows", "users", "program files",
                       "program files (x86)", "programdata"}
    if (install_root in prohibited or len(install_root.parts) < 3
            or install_root.name.casefold() in protected_names):
        raise EngineEnrollmentError("Refusing broad Windows folder permission changes")
    try:
        validate_runtime_acl(install_root)
    except RuntimeAclError:
        secure_runtime_acl(install_root)
        validate_runtime_acl(install_root)


def prepare_protected_engine_roots(
    install_root: Path, *, approved: bool,
) -> tuple[Path, Path]:
    """Create data/config dirs on the chosen disk; protect or refuse existing.

    This is a separate privileged installer step. Untrusted model output may
    not invoke it, and existing unsafe dirs are not silently ACL-repaired.
    """
    if approved is not True:
        raise EngineEnrollmentError("Installer approval required for config roots")
    _canonical(install_root, directory=True)
    _require_native_windows()
    from .windows_runtime_acl import secure_runtime_acl, validate_runtime_acl
    # Child DACLs do not prevent an untrusted parent from being renamed.
    # Root protection is a separate, explicitly approved installer operation.
    validate_runtime_acl(install_root)
    data = install_root / "data"
    config = install_root / "config"
    created = []
    try:
        for path in (data, config):
            if path.exists() or path.is_symlink():
                _canonical(path, directory=True)
                validate_runtime_acl(path)
                continue
            path.mkdir()
            created.append(path)
            secure_runtime_acl(path)
            validate_runtime_acl(path)
        return data, config
    except (OSError, ValueError):
        # Clean only newly created and still-empty folders; NEVER destroy user
        # data or a previously established config during a partial failure.
        for path in reversed(created):
            try:
                path.rmdir()
            except OSError:
                pass
        raise


def _document(request: EngineEnrollmentRequest) -> bytes:
    # Exact key set matches Installation.load; legacy configs stay unchanged.
    config = {
        "schema": 6 if request.mcp_runtime is not None else 3,
        "database": str(request.install_root / "data" / "engine.sqlite"),
        "repository": request.repository,
        "canonical_root": str(request.canonical_root),
        "workspace": str(request.workspace),
        "health_directory": str(request.health_directory),
        "executable": str(request.agent_executable),
        "executable_sha256": request.agent_sha256,
        "arguments": [str(path) for path in request.agent_arguments],
        "argument_sha256": dict(request.agent_argument_pins),
        "timeout_seconds": request.agent_timeout_seconds,
        "github": None,  # GitHub credentials cannot be inferred.
        "dashboard": {
            "executable": str(request.runtime_directory / "AtlasHoldingControlCenter.exe"),
            "executable_sha256": request.viewer_sha256,
            "script": None,
            "script_sha256": None,
            "readonly": False,
        },
    }
    if request.required_contract_paths is not None:
        config.update(schema=7, mcp=None,
                      required_contract_paths=list(request.required_contract_paths))
        if request.contract_routes:
            config["contract_routes"] = routes_document(request.contract_routes)
    if request.mcp_runtime is not None:
        runtime, release = request.mcp_runtime, request.mcp_release
        config["mcp"] = {
            "interpreter": str(runtime.python_exe),
            "interpreter_sha256": runtime.interpreter_sha256,
            "package_root": str(runtime.directory),
            "module_sha256": dict(release.module_sha256),
            "source_release_zip_sha256": release.zip_sha256,
            "python_minor": release.python_minor,
            "response_timeout": 3.0,
        }
    return (json.dumps(config, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            + "\n").encode("utf-8")


def enroll_pinned_engine(
    request: EngineEnrollmentRequest, *, approved: bool,
) -> EngineEnrollment:
    """Write protected config once and report configuration only, not READY."""
    if type(approved) is not bool or not approved:
        raise EngineEnrollmentError("Installer approval required for engine enrollment")
    _validate(request)
    root = request.install_root
    data_root = root / "data"
    config_root = root / "config"
    # Directories must already be created and security-enrolled by setup.
    # Do not create a user-writable config root just to make enrollment pass.
    _canonical(data_root, directory=True)
    _canonical(config_root, directory=True)
    security_targets = (
        request.install_root,
        request.runtime_directory.parent,
        request.runtime_directory,
        request.runtime_directory / "AtlasHoldingControlCenter.exe",
        request.runtime_directory / "AtlasHoldingEngine.exe",
        data_root, config_root,
    )
    if request.mcp_runtime is not None:
        root = request.mcp_runtime.directory
        security_targets += (
            root.parent, root, root / "python.exe", root / "holding",
        ) + tuple(root / "holding" / name
                  for name in sorted(request.mcp_release.module_sha256))
    _native_security(security_targets)
    payload = _document(request)
    if len(payload) > 32 * 1024:
        raise EngineEnrollmentError("Trusted engine config exceeds size limit")
    target = config_root / "engine.json"
    if target.exists() or target.is_symlink():
        _canonical(target, directory=False)
        _native_security((target,))
        if target.read_bytes() != payload:
            raise EngineEnrollmentError("Existing config differs; explicit repair required")
        return EngineEnrollment(target, hashlib.sha256(payload).hexdigest(),
                                "REUSED_CONFIG_HEALTH_PENDING")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w+b", dir=config_root, prefix=".engine-config-",
                suffix=".tmp", delete=False) as writer:
            temp = Path(writer.name)
            from .windows_runtime_acl import secure_runtime_acl
            secure_runtime_acl(temp)
            writer.write(payload)
            writer.flush()
            os.fsync(writer.fileno())
        if temp.read_bytes() != payload:
            raise EngineEnrollmentError("Staged engine config bytes were modified")
        _native_security((temp,))
        if target.exists() or target.is_symlink():
            raise EngineEnrollmentError("Engine config appeared during enrollment")
        # os.rename raises on Windows if the target was created concurrently.
        os.rename(temp, target)
        temp = None
        _native_security((target,))
        if target.read_bytes() != payload:
            raise EngineEnrollmentError("Installed engine config changed")
        return EngineEnrollment(target, hashlib.sha256(payload).hexdigest(),
                                "CONFIGURED_ENGINE_HEALTH_PENDING")
    except OSError as exc:
        raise EngineEnrollmentError("Engine config enrollment failed") from exc
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def prepare_installed_engine_launch(
    request: EngineEnrollmentRequest, enrollment: EngineEnrollment,
):
    """Bind an actual enrollment receipt to the existing native launch gate.

    Does not start a process or grant model/GitHub authority. The caller
    must independently obtain launch approval and call launch_installed_engine.
    """
    from .windows_runtime_launch import (
        InstalledEngineSpec, RuntimeLaunchError, verify_installed_engine,
    )
    _require_native_windows()
    if (not isinstance(enrollment, EngineEnrollment)
            or enrollment.engine_healthy is not False
            or enrollment.status not in {
                "CONFIGURED_ENGINE_HEALTH_PENDING",
                "REUSED_CONFIG_HEALTH_PENDING",
            }):
        raise EngineEnrollmentError("A pending native enrollment receipt is required")
    _validate(request)
    config = request.install_root / "config" / "engine.json"
    if enrollment.config_path != config:
        raise EngineEnrollmentError("Config receipt does not match selected installation")
    _canonical(config, directory=False)
    payload = _document(request)
    digest = hashlib.sha256(payload).hexdigest()
    if (enrollment.config_sha256 != digest or config.read_bytes() != payload):
        raise EngineEnrollmentError("Config receipt is stale or changed")
    _native_security((
        request.install_root,
        request.runtime_directory.parent,
        request.runtime_directory,
        request.runtime_directory / "AtlasHoldingControlCenter.exe",
        request.runtime_directory / "AtlasHoldingEngine.exe",
        config.parent, config,
        request.install_root / "data",
    ))
    spec = InstalledEngineSpec(
        request.install_root, request.runtime_directory, config,
        request.viewer_sha256, request.engine_sha256, digest,
    )
    # This last check uses the actual installed-launcher authority and its
    # native ACL validation; it never silently starts an engine.
    try:
        verify_installed_engine(spec)
    except (RuntimeLaunchError, ValueError, OSError) as exc:
        raise EngineEnrollmentError("Native installed launch preflight failed") from exc
    return spec


def launch_enrolled_engine(
    request: EngineEnrollmentRequest,
    enrollment: EngineEnrollment, *, approved: bool,
):
    """Launch a freshly revalidated local engine, with separate user consent.

    Returns the real launcher's health-pending result, never a readiness claim.
    The frozen engine itself authenticates and opens the pinned GUI.
    """
    from .windows_runtime_launch import launch_installed_engine
    if type(approved) is not bool or not approved:
        raise EngineEnrollmentError("Separate engine launch approval required")
    return launch_installed_engine(
        prepare_installed_engine_launch(request, enrollment), approved=True,
    )
