"""Deterministic local-model routing from independent benchmark evidence."""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
import hashlib
import hmac
import json
import re
from pathlib import Path
import stat


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@+-]{0,127}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9_.:-]+(?:/[A-Za-z0-9_.:-]+)*$")
MAX_BENCHMARK_BYTES = 512 * 1024
_SHA = re.compile(r"^[0-9a-f]{40}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_ROLES = frozenset({"CEO", "ARCHITECT", "CODER", "AUDITOR"})
_PROFILES = frozenset({"BALANCED_VERIFIED", "QUALITY_FIRST"})


@dataclass(frozen=True)
class HardwareBudget:
    ram_bytes: int
    vram_bytes: int
    minimum_context_tokens: int


@dataclass(frozen=True)
class ModelBenchmark:
    model_id: str
    model_digest: str
    role: str
    suite_id: str
    suite_sha256: str
    repository_sha: str
    environment_sha256: str
    evidence_sha256: str
    required_passed: int
    required_total: int
    quality_passed: int
    quality_total: int
    tool_passed: int
    tool_total: int
    critical_failures: int
    security_failures: int
    regressions: int
    median_latency_ms: int
    peak_ram_bytes: int
    peak_vram_bytes: int
    context_tokens: int
    offload_verified: bool
    installed: bool
    source: str


@dataclass(frozen=True)
class ModelSelection:
    status: str
    model_id: str = ""
    model_digest: str = ""
    reason: str = ""
    eligible_models: int = 0


def _positive_integer(value) -> bool:
    return type(value) is int and value > 0


def _valid_model_id(value: object) -> bool:
    return bool(type(value) is str and 1 <= len(value) <= 100
                and _MODEL_ID.fullmatch(value)
                and all(part not in {".", ".."} for part in value.split("/")))


def _valid(result: ModelBenchmark) -> bool:
    if type(result) is not ModelBenchmark:
        return False
    counts = (
        result.required_passed, result.required_total,
        result.quality_passed, result.quality_total,
        result.tool_passed, result.tool_total,
        result.critical_failures, result.security_failures, result.regressions,
    )
    measures = (
        result.median_latency_ms, result.peak_ram_bytes,
        result.context_tokens,
    )
    return bool(
        _valid_model_id(result.model_id)
        and type(result.model_digest) is str and _DIGEST.fullmatch(result.model_digest)
        and type(result.role) is str and result.role in _ROLES
        and type(result.suite_id) is str and _ID.fullmatch(result.suite_id)
        and type(result.suite_sha256) is str and _DIGEST.fullmatch(result.suite_sha256)
        and type(result.repository_sha) is str and _SHA.fullmatch(result.repository_sha)
        and type(result.environment_sha256) is str and _DIGEST.fullmatch(result.environment_sha256)
        and type(result.evidence_sha256) is str and _DIGEST.fullmatch(result.evidence_sha256)
        and all(type(value) is int and value >= 0 for value in counts)
        and 10 <= result.required_total <= 10_000
        and 20 <= result.quality_total <= 10_000
        and 5 <= result.tool_total <= 10_000
        and result.required_passed <= result.required_total
        and result.quality_passed <= result.quality_total
        and result.tool_passed <= result.tool_total
        and all(_positive_integer(value) for value in measures)
        # A verified CPU-only run legitimately consumes zero GPU VRAM.
        and type(result.peak_vram_bytes) is int
        and result.peak_vram_bytes >= 0
        and type(result.offload_verified) is bool
        and type(result.installed) is bool
        and result.source == "trusted_test_runner"
    )


def select_model(
    results: tuple[ModelBenchmark, ...], *, role: str,
    profile: str = "BALANCED_VERIFIED", budget: HardwareBudget,
    expected_suite_id: str, expected_suite_sha256: str,
    expected_repository_sha: str, expected_environment_sha256: str,
    installed_models: tuple[tuple[str, str], ...] | None = None,
    required_identity: tuple[str, str] | None = None,
) -> ModelSelection:
    """Select one already-installed model; never download or start a model."""
    if (type(results) is not tuple or not results or len(results) > 200
            or type(role) is not str or role not in _ROLES
            or type(profile) is not str or profile not in _PROFILES
            or type(budget) is not HardwareBudget
            or not _positive_integer(budget.ram_bytes)
            or type(budget.vram_bytes) is not int or budget.vram_bytes < 0
            or not _positive_integer(budget.minimum_context_tokens)
            or type(expected_suite_id) is not str
            or not _ID.fullmatch(expected_suite_id)
            or type(expected_suite_sha256) is not str
            or not _DIGEST.fullmatch(expected_suite_sha256)
            or type(expected_repository_sha) is not str
            or not _SHA.fullmatch(expected_repository_sha)
            or type(expected_environment_sha256) is not str
            or not _DIGEST.fullmatch(expected_environment_sha256)):
        return ModelSelection("BLOCKED", reason="Invalid trusted selection context")
    if required_identity is not None and (
            type(required_identity) is not tuple or len(required_identity) != 2
            or not _valid_model_id(required_identity[0])
            or type(required_identity[1]) is not str or not _DIGEST.fullmatch(required_identity[1])):
        return ModelSelection("BLOCKED", reason="Invalid pinned model identity")
    live = None
    if installed_models is not None:
        if (type(installed_models) is not tuple or len(installed_models) > 1024
                or any(type(item) is not tuple or len(item) != 2
                       or not _valid_model_id(item[0]) or type(item[1]) is not str
                       or not _DIGEST.fullmatch(item[1]) for item in installed_models)
                or len({item[0] for item in installed_models}) != len(installed_models)):
            return ModelSelection("BLOCKED", reason="Malformed live model inventory")
        live = set(installed_models)
    if any(not _valid(result) for result in results):
        return ModelSelection("BLOCKED", reason="Malformed or untrusted benchmark evidence")
    identities = [(item.model_id, item.model_digest, item.role) for item in results]
    if len(set(identities)) != len(identities):
        return ModelSelection("BLOCKED", reason="Duplicate model benchmark identity")
    evidence = [item.evidence_sha256 for item in results]
    if len(set(evidence)) != len(evidence):
        return ModelSelection("BLOCKED", reason="Benchmark evidence reused across models")

    # A suite digest identifies a single test contract: comparing results with
    # different denominators would reward a truncated or substituted corpus.
    comparable_counts = {(item.required_total, item.quality_total, item.tool_total)
                         for item in results
                         if item.role == role and item.suite_id == expected_suite_id
                         and item.suite_sha256 == expected_suite_sha256
                         and item.repository_sha == expected_repository_sha
                         and item.environment_sha256 == expected_environment_sha256}
    if len(comparable_counts) > 1:
        return ModelSelection("BLOCKED", reason="Inconsistent comparable benchmark corpus")
    eligible = []
    for item in results:
        comparable = (
            item.role == role
            and item.suite_id == expected_suite_id
            and item.suite_sha256 == expected_suite_sha256
            and item.repository_sha == expected_repository_sha
            and item.environment_sha256 == expected_environment_sha256
        )
        gates = (
            item.installed
            and (live is None or (item.model_id, item.model_digest) in live)
            and (required_identity is None or (item.model_id, item.model_digest) == required_identity)
            and item.required_passed == item.required_total
            and item.tool_passed == item.tool_total
            and item.critical_failures == 0
            and item.security_failures == 0
            and item.regressions == 0
            and item.peak_ram_bytes <= budget.ram_bytes
            and item.context_tokens >= budget.minimum_context_tokens
            # Offload never excuses measured VRAM above physical capacity. A
            # verified offload run should itself report a compliant peak.
            and item.peak_vram_bytes <= budget.vram_bytes
        )
        if comparable and gates:
            eligible.append(item)
    if not eligible:
        return ModelSelection(
            "BLOCKED", reason="No installed model passed comparable safety and resource gates",
        )

    def quality(item: ModelBenchmark) -> float:
        return item.quality_passed / item.quality_total

    best_quality = max(quality(item) for item in eligible)
    if profile == "QUALITY_FIRST":
        pool = [item for item in eligible if quality(item) == best_quality]
    else:
        # Within two percentage points of the best independently measured
        # quality, prefer lower latency and resource use.
        pool = [item for item in eligible if quality(item) >= best_quality - 0.02]
    chosen = min(pool, key=lambda item: (
        item.median_latency_ms,
        item.peak_vram_bytes + item.peak_ram_bytes,
        item.model_id,
        item.model_digest,
    ))
    return ModelSelection(
        "SELECTED", chosen.model_id, chosen.model_digest,
        f"{profile}: independent comparable benchmark and resource gates passed",
        len(eligible),
    )


class ModelEvidenceError(ValueError):
    """Invalid or stale trusted benchmark bundle."""


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ModelEvidenceError("Duplicate benchmark field")
        result[key] = value
    return result


@dataclass(frozen=True)
class ModelRuntimeObservation:
    """Fresh observation from the trusted worker host, not a model response.

    The repository SHA identifies the benchmark fixture snapshot, not each
    candidate worktree commit. Host/runtime changes invalidate comparability.
    """

    benchmark_repository_sha: str
    environment_sha256: str
    budget: HardwareBudget
    installed_models: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ModelRoutingContext:
    """Trusted supervisor-provisioned benchmark context, not a model report."""

    suite_id: str
    suite_sha256: str
    repository_sha: str
    environment_sha256: str
    benchmarks: tuple[ModelBenchmark, ...]

    def select(self, *, role: str, budget: HardwareBudget,
               installed_models: tuple[tuple[str, str], ...],
               profile: str = "QUALITY_FIRST",
               required_identity: tuple[str, str] | None = None) -> ModelSelection:
        if installed_models is None:
            return ModelSelection("BLOCKED", reason="Fresh local inventory required")
        return select_model(
            self.benchmarks, role=role, profile=profile, budget=budget,
            expected_suite_id=self.suite_id, expected_suite_sha256=self.suite_sha256,
            expected_repository_sha=self.repository_sha,
            expected_environment_sha256=self.environment_sha256,
            installed_models=installed_models, required_identity=required_identity)

    def qualify_pinned(self, *, role: str, model_id: str, model_digest: str,
                       context_tokens: int, observation: ModelRuntimeObservation) -> ModelSelection:
        """Keep a healthy existing pin; never switch or download during work."""
        if (type(observation) is not ModelRuntimeObservation
                or observation.benchmark_repository_sha != self.repository_sha
                or observation.environment_sha256 != self.environment_sha256
                or type(observation.budget) is not HardwareBudget
                or not _positive_integer(observation.budget.minimum_context_tokens)
                or type(context_tokens) is not int
                or not observation.budget.minimum_context_tokens <= context_tokens <= 131072):
            return ModelSelection("BLOCKED", reason="Stale benchmark context or insufficient configured context")
        return self.select(role=role, budget=replace(observation.budget,
                           minimum_context_tokens=context_tokens),
                           installed_models=observation.installed_models,
                           required_identity=(model_id, model_digest))


def load_benchmark_context(path: Path, *, expected_sha256: str,
                           suite_id: str, suite_sha256: str, repository_sha: str,
                           environment_sha256: str) -> ModelRoutingContext:
    """Load a bounded, exact-byte pin supplied by an independent trusted host.

    A digest alone is not runner authentication: the caller must provision
    this expected hash and context outside the model/roadmap's authority.
    Nothing here runs a benchmark, installs a model or grants permissions.
    """
    if (not isinstance(path, Path) or not path.is_absolute()
            or type(expected_sha256) is not str or not _DIGEST.fullmatch(expected_sha256)
            or type(suite_id) is not str or not _ID.fullmatch(suite_id)
            or type(suite_sha256) is not str or not _DIGEST.fullmatch(suite_sha256)
            or type(repository_sha) is not str or not _SHA.fullmatch(repository_sha)
            or type(environment_sha256) is not str or not _DIGEST.fullmatch(environment_sha256)):
        raise ModelEvidenceError("Invalid trusted benchmark context")
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or not 1 <= info.st_size <= MAX_BENCHMARK_BYTES):
            raise ModelEvidenceError("Unsafe benchmark evidence file")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BENCHMARK_BYTES + 1)
        if len(raw) > MAX_BENCHMARK_BYTES or not hmac.compare_digest(
                hashlib.sha256(raw).hexdigest(), expected_sha256):
            raise ModelEvidenceError("Benchmark evidence pin differs")
        data = json.loads(raw, object_pairs_hook=_unique_pairs)
        if (type(data) is not dict or set(data) != {"schema", "benchmarks"}
                or data["schema"] != "holding-model-benchmarks/v1"
                or type(data["benchmarks"]) is not list
                or not 1 <= len(data["benchmarks"]) <= 200):
            raise ModelEvidenceError("Invalid benchmark evidence bundle")
        keys = {field.name for field in fields(ModelBenchmark)}
        records = []
        for record in data["benchmarks"]:
            if type(record) is not dict or set(record) != keys:
                raise ModelEvidenceError("Invalid benchmark record fields")
            item = ModelBenchmark(**record)
            if (not _valid(item) or item.suite_id != suite_id
                    or item.suite_sha256 != suite_sha256
                    or item.repository_sha != repository_sha
                    or item.environment_sha256 != environment_sha256):
                raise ModelEvidenceError("Malformed or incomparable benchmark record")
            records.append(item)
        return ModelRoutingContext(suite_id, suite_sha256, repository_sha,
                                   environment_sha256, tuple(records))
    except ModelEvidenceError:
        raise
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError) as exc:
        raise ModelEvidenceError("Benchmark evidence unavailable") from exc
