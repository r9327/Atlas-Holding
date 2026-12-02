"""Fail-closed policy for optional, advisory-only code intelligence."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any, Callable, Iterable


MAX_REPORT_BYTES = 4 * 1024 * 1024
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_VERSION = re.compile(r"^[0-9]+(?:\.[0-9]+){1,3}(?:[-+][A-Za-z0-9.-]+)?$")
_SAFE_PATH = re.compile(r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$")
SERENA_READ_TOOLS = frozenset({
    "find_symbol", "find_referencing_symbols", "get_symbols_overview",
    "find_file", "search_for_pattern", "find_declaration",
    "find_implementing_symbols", "get_diagnostics_for_file",
})
SERENA_CORE_TOOLS = frozenset({
    "find_symbol", "find_referencing_symbols", "get_symbols_overview",
})


class CodeIntelligenceError(ValueError):
    pass


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise CodeIntelligenceError("Tool report contains duplicate JSON keys")
        result[key] = value
    return result


@dataclass(frozen=True)
class SerenaAvailability:
    status: str
    version: str | None
    exposed_tools: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class SemgrepInvocation:
    argv: tuple[str, ...]
    rules_sha256: str
    timeout_seconds: int
    advisory_only: bool = True


@dataclass(frozen=True)
class SemgrepFinding:
    rule_id: str
    path: str
    start_line: int
    message: str


@dataclass(frozen=True)
class SemgrepAdvisory:
    status: str
    findings: tuple[SemgrepFinding, ...]
    report_sha256: str
    can_certify: bool = False
    can_promote_mission: bool = False
    scanned_files: int | None = None
    scan_coverage: str = "UNREPORTED"


def _local_path(value: Any) -> bool:
    return (isinstance(value, str) and len(value) <= 1024 and bool(_SAFE_PATH.fullmatch(value))
            and not value.startswith("-")
            and all(part not in {".", ".."} for part in value.split("/")))


def discover_serena(
    *, installed: bool, version: str | None,
    advertised_tools: Iterable[str], permission: str,
) -> SerenaAvailability:
    """Expose only known symbolic read tools from an observed Serena server."""
    if type(installed) is not bool or permission not in {"READ", "NONE"}:
        raise CodeIntelligenceError("Invalid Serena discovery evidence")
    if isinstance(advertised_tools, (str, bytes, dict)):
        raise CodeIntelligenceError("Invalid Serena tool advertisement")
    try:
        bounded_tools = []
        for index, tool in enumerate(advertised_tools, start=1):
            if index > 200:
                raise CodeIntelligenceError("Invalid Serena tool advertisement")
            bounded_tools.append(tool)
    except TypeError as exc:
        raise CodeIntelligenceError("Invalid Serena tool advertisement") from exc
    tools = tuple(bounded_tools)
    if any(not isinstance(tool, str) or not tool or len(tool) > 100 for tool in tools):
        raise CodeIntelligenceError("Invalid Serena tool advertisement")
    if len(set(tools)) != len(tools):
        raise CodeIntelligenceError("Invalid Serena tool advertisement")
    if not installed:
        if version is not None or tools:
            raise CodeIntelligenceError("Unavailable Serena has contradictory evidence")
        return SerenaAvailability("UNAVAILABLE", None, (), "not-installed")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise CodeIntelligenceError("Installed Serena lacks a valid version")
    exposed = tuple(sorted(SERENA_READ_TOOLS.intersection(tools)))
    if permission != "READ":
        return SerenaAvailability("BLOCKED", version, (), "read-permission-denied")
    if not SERENA_CORE_TOOLS.issubset(exposed):
        return SerenaAvailability("BLOCKED", version, exposed, "core-tools-missing")
    return SerenaAvailability("READY", version, exposed, "read-only-allowlist")


def prepare_semgrep_scan(
    *, executable: str, rules_path: str, rules_sha256: str,
    target_path: str, timeout_seconds: int,
) -> SemgrepInvocation:
    """Build an offline CE scan request; a supervisor still owns execution."""
    if (executable not in {"semgrep", "semgrep.exe"}
            or not _local_path(rules_path)
            or not rules_path.endswith((".yml", ".yaml"))
            or not _local_path(target_path)
            or not isinstance(rules_sha256, str) or not _DIGEST.fullmatch(rules_sha256)
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 600):
        raise CodeIntelligenceError("Invalid bounded Semgrep scan request")
    return SemgrepInvocation((
        executable, "scan", "--config", rules_path, "--json", "--metrics=off",
        "--disable-version-check", "--strict", "--error", target_path,
    ), rules_sha256, timeout_seconds)


def consume_semgrep_report(
    raw: bytes, *, observed_exit_code: int,
    expected_rules_sha256: str, observed_rules_sha256: str,
) -> SemgrepAdvisory:
    """Parse bounded Semgrep JSON as advice, never as CI or certification."""
    if (not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_REPORT_BYTES
            or type(observed_exit_code) is not int
            or not isinstance(expected_rules_sha256, str)
            or not _DIGEST.fullmatch(expected_rules_sha256)
            or observed_rules_sha256 != expected_rules_sha256):
        raise CodeIntelligenceError("Invalid Semgrep process evidence")
    try:
        payload = json.loads(raw, object_pairs_hook=_unique_object)
    except CodeIntelligenceError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise CodeIntelligenceError("Semgrep report is not valid JSON") from exc
    if not isinstance(payload, dict) or not {"results", "errors"} <= set(payload):
        raise CodeIntelligenceError("Unexpected Semgrep report shape")
    native = "paths" in payload
    allowed = {"results", "errors", "paths", "version", "time", "explanations",
               "rules_by_engine", "engine_requested", "interfile_languages_used",
               "skipped_rules", "subprojects", "mcp_scan_results", "profiling_results"}
    if (native and not set(payload) <= allowed
            or not native and set(payload) != {"results", "errors"}):
        raise CodeIntelligenceError("Unexpected Semgrep report shape")
    scanned = None
    coverage = "UNREPORTED"
    if native:
        paths = payload["paths"]
        if (type(paths) is not dict or not {"scanned"} <= set(paths)
                or not set(paths) <= {"scanned", "skipped"}
                or type(paths["scanned"]) is not list or len(paths["scanned"]) > 20000
                or type(paths.get("skipped", [])) is not list
                or len(paths.get("skipped", [])) > 20000
                or payload.get("engine_requested", "OSS") != "OSS"):
            raise CodeIntelligenceError("Invalid native Semgrep scan coverage")
        normalized = [_reported_path(path) for path in paths["scanned"]]
        scanned = set(normalized)
        if len(scanned) != len(normalized):
            raise CodeIntelligenceError("Duplicate scanned path")
        coverage = ("REPORTED_FILES_ONLY" if scanned and not paths.get("skipped")
                    and not payload.get("skipped_rules") else "INCOMPLETE")
    if observed_exit_code not in {0, 1}:
        raise CodeIntelligenceError("Semgrep execution failed")
    if not isinstance(payload["errors"], list) or payload["errors"]:
        raise CodeIntelligenceError("Semgrep report contains scan errors")
    if not isinstance(payload["results"], list) or len(payload["results"]) > 1_000:
        raise CodeIntelligenceError("Invalid bounded Semgrep findings")
    findings = []
    for value in payload["results"]:
        expected = {"check_id", "path", "start", "extra"} | ({"end"} if native else set())
        if not isinstance(value, dict) or set(value) != expected:
            raise CodeIntelligenceError("Unexpected Semgrep finding shape")
        start, extra = value["start"], value["extra"]
        path = _reported_path(value["path"]) if native else value["path"]
        if native:
            _position(start)
            _position(value["end"])
            if ((value["end"]["line"], value["end"]["col"]) < (start["line"], start["col"])
                    or path not in scanned):
                raise CodeIntelligenceError("Finding lies outside reported scan coverage")
        if (not isinstance(start, dict) or "line" not in start
                or not native and set(start) != {"line"}
                or type(start["line"]) is not int or not 1 <= start["line"] <= 10_000_000
                or not isinstance(extra, dict) or "message" not in extra
                or not native and set(extra) != {"message"}
                or not isinstance(value["check_id"], str) or not value["check_id"]
                or len(value["check_id"]) > 200
                or not _local_path(path)
                or not isinstance(extra["message"], str) or not extra["message"]
                or len(extra["message"]) > 2_000):
            raise CodeIntelligenceError("Invalid Semgrep finding")
        findings.append(SemgrepFinding(
            value["check_id"], path, start["line"], extra["message"],
        ))
    if native and observed_exit_code == 1 and not findings:
        raise CodeIntelligenceError("Semgrep failure without reported findings")
    status = ("ADVISORY_PARTIAL" if coverage == "INCOMPLETE" else
              "ADVISORY_FINDINGS" if findings else "ADVISORY_CLEAR")
    return SemgrepAdvisory(status, tuple(findings), hashlib.sha256(raw).hexdigest(),
                           scanned_files=len(scanned) if native else None, scan_coverage=coverage)


def _reported_path(value: Any) -> str:
    if type(value) is not str:
        raise CodeIntelligenceError("Invalid reported scan path")
    path = value.replace("\\", "/")
    if not _local_path(path):
        raise CodeIntelligenceError("Invalid reported scan path")
    return path


def _position(value: Any) -> None:
    if (type(value) is not dict or not {"line", "col"} <= set(value)
            or not set(value) <= {"line", "col", "offset"}
            or any(type(value[key]) is not int or not 1 <= value[key] <= 10_000_000
                   for key in ("line", "col"))
            or "offset" in value and (type(value["offset"]) is not int
                                      or not 0 <= value["offset"] <= 2**40)):
        raise CodeIntelligenceError("Invalid native Semgrep position")


def run_semgrep_scan(*, executable_pin, rules_pin, root: Path, target_path: str,
                     timeout_seconds: int, read_permission: bool,
                     isolation_check: Callable[[], bool]) -> SemgrepAdvisory:
    """Trusted supervisor adapter; never callable from an untrusted model.

    The host must enforce a protected, read-only worktree and deny network,
    credentials and other projects. Process containment alone is not that
    isolation. Only native JSON with reported coverage is accepted here.
    """
    from .bounded_process import BoundedProcessError, run_bounded
    from .mcp_local_inventory import PinnedLocalPlugin, inspect_pinned_plugin
    if (type(executable_pin) is not PinnedLocalPlugin or executable_pin.name != "semgrep"
            or type(rules_pin) is not PinnedLocalPlugin or rules_pin.name != "semgrep-rules"
            or not isinstance(root, Path) or not root.is_absolute() or not root.is_dir()
            or read_permission is not True or not callable(isolation_check)):
        raise CodeIntelligenceError("Trusted scan configuration and READ grant required")
    try:
        # Host validates filesystem isolation; reject linked paths too.
        root = root.resolve(strict=True)
        if root not in rules_pin.executable.parents:
            raise CodeIntelligenceError("Rules must belong to this worktree")
        rules_path = rules_pin.executable.relative_to(root).as_posix()
        request = prepare_semgrep_scan(executable="semgrep", rules_path=rules_path,
                                       rules_sha256=rules_pin.expected_sha256,
                                       target_path=target_path, timeout_seconds=timeout_seconds)
        for path in (root / target_path, rules_pin.executable):
            for part in (path, *path.parents):
                if part == root:
                    break
                info = part.lstat()
                if (stat.S_ISLNK(info.st_mode)
                        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                    raise CodeIntelligenceError("Linked scan paths are forbidden")
        if not 1 <= rules_pin.executable.stat().st_size <= 1024 * 1024:
            raise CodeIntelligenceError("Rules exceed scan budget")
        def verify():
            return (isolation_check() is True
                    and inspect_pinned_plugin(executable_pin).binary_state == "BINARY_VERIFIED"
                    and inspect_pinned_plugin(rules_pin).binary_state == "BINARY_VERIFIED")
        if not verify():
            raise CodeIntelligenceError("Scan isolation or pins unverified")
        env = {key: value for key, value in os.environ.items()
               if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}}
        result = run_bounded((str(executable_pin.executable), *request.argv[1:]),
                             cwd=root, environment=env, timeout_seconds=timeout_seconds,
                             stdout_limit=MAX_REPORT_BYTES, stderr_limit=8192)
        if not verify():
            raise CodeIntelligenceError("Scan isolation or pins changed")
        advisory = consume_semgrep_report(
            result.stdout, observed_exit_code=result.returncode,
            expected_rules_sha256=rules_pin.expected_sha256,
            observed_rules_sha256=rules_pin.expected_sha256)
        if advisory.scanned_files is None:
            raise CodeIntelligenceError("Native scan coverage missing")
        # A report is advisory only, and must not reference another scope.
        payload = json.loads(result.stdout)
        for path in payload["paths"]["scanned"]:
            path = _reported_path(path)
            if path != target_path and not path.startswith(target_path + "/"):
                raise CodeIntelligenceError("Scan report escaped authorized target")
        return advisory
    except (OSError, BoundedProcessError) as exc:
        raise CodeIntelligenceError("Bounded local scan failed") from exc
