"""Optional advisory projection of pinned llmfit v1.1.22 JSON.

Never selects a model, interprets suggested commands, downloads anything or
changes the canonical inventory/provisioning plan. Hardware estimates remain
untrusted; model_selection owns qualification.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import time
from typing import Callable

from .bounded_process import BoundedProcessError, run_bounded
from .mcp_local_inventory import PinnedLocalPlugin, inspect_pinned_plugin
from .inventory import Inventory
from .ollama_model_pull import ModelPullError, PinnedModel
from .model_volume import ModelVolumeInspection

VERSION = "1.1.22"
MAX_REPORT_BYTES = 256 * 1024
MAX_AGE_SECONDS = 300
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}(?:/[A-Za-z0-9][A-Za-z0-9_.-]{0,127})?")
_QUANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}")
_SHA = re.compile(r"[a-f0-9]{64}")


class AdvisorError(ValueError):
    pass


@dataclass(frozen=True)
class ModelHint:
    catalog_name: str
    quantization: str
    fit_level: str
    context_tokens: int
    estimated_weight_bytes: int


@dataclass(frozen=True)
class AdvisorReport:
    status: str
    worker_id: str
    schema_version: str = VERSION
    report_sha256: str | None = None
    observed_epoch: int | None = None
    hints: tuple[ModelHint, ...] = ()
    reason: str = ""
    can_select: bool = False
    can_provision: bool = False


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AdvisorError("Duplicate advisor field")
        result[key] = value
    return result


def _nonfinite(value):
    raise AdvisorError("Nonfinite advisor value")


def _number(value, *, minimum=0, maximum=100000):
    if (type(value) not in (int, float) or not minimum <= value <= maximum
            or not math.isfinite(value)):
        raise AdvisorError("Invalid bounded numeric estimate")
    return value


def parse_advice(raw: bytes, *, worker_id: str, expected_worker_id: str,
                 observed_epoch: int, now_epoch: int, minimum_context: int,
                 disk_free_bytes: int) -> AdvisorReport:
    """Parse only the small validated projection, discard all command/URL fields.

    Upstream adds informational fields; they are ignored, never propagated.
    A known machine-code vocabulary is required (llmfit --codes).
    Disk estimates exclude download scratch/runtime buffers: never a grant.
    """
    if (type(worker_id) is not str or not _NAME.fullmatch(worker_id)
            or expected_worker_id != worker_id
            or type(observed_epoch) is not int or type(now_epoch) is not int
            or not 0 <= observed_epoch <= now_epoch
            or now_epoch - observed_epoch > MAX_AGE_SECONDS
            or type(minimum_context) is not int or not 1024 <= minimum_context <= 131072
            or type(disk_free_bytes) is not int or disk_free_bytes < 0
            or type(raw) is not bytes or not 1 <= len(raw) <= MAX_REPORT_BYTES):
        raise AdvisorError("Invalid or stale worker advice context")
    try:
        doc = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise AdvisorError("Invalid advisor JSON") from exc
    if type(doc) is not dict or set(doc) != {"system", "models"}:
        raise AdvisorError("Unknown advisor envelope")
    system, models = doc["system"], doc["models"]
    if type(system) is not dict or type(models) is not list or len(models) > 5:
        raise AdvisorError("Invalid bounded advisor envelope")
    ram = _number(system.get("total_ram_gb"), minimum=0.01)
    _number(system.get("available_ram_gb"), maximum=ram)
    cores = system.get("cpu_cores")
    if type(cores) is not int or not 1 <= cores <= 65536:
        raise AdvisorError("Invalid CPU estimate")
    total, free = system.get("gpu_vram_gb"), system.get("gpu_available_gb")
    if total is not None:
        _number(total)
    if free is not None:
        if total is None:
            raise AdvisorError("Free VRAM without total")
        _number(free, maximum=total)
    hints = []
    seen = set()
    for model in models:
        if type(model) is not dict:
            raise AdvisorError("Invalid model estimate")
        name, quant = model.get("name"), model.get("best_quant")
        fit, context = model.get("fit_level"), model.get("effective_context_length")
        if (type(name) is not str or not _MODEL.fullmatch(name) or name in seen
                or type(fit) is not str or fit not in {"perfect", "good", "marginal", "too_tight"}
                or type(context) is not int or not 0 <= context <= 16_777_216
                or (quant is not None and (type(quant) is not str or not _QUANT.fullmatch(quant)))):
            raise AdvisorError("Unknown or malformed model estimate")
        seen.add(name)
        disk = math.ceil(_number(model.get("disk_size_gb")) * 1_000_000_000)
        _number(model.get("score"), maximum=100)
        needed = _number(model.get("memory_required_gb"))
        available = _number(model.get("memory_available_gb"))
        if (fit == "too_tight" or quant is None or context < minimum_context
                or needed > available or not 0 < disk <= disk_free_bytes):
            continue
        hints.append(ModelHint(name, quant, fit, context, disk))
    return AdvisorReport("ADVISORY_ONLY", worker_id, report_sha256=hashlib.sha256(raw).hexdigest(),
                         observed_epoch=observed_epoch, hints=tuple(hints))


def run_advisor(pin: PinnedLocalPlugin, *, worker_id: str, cwd: Path,
                minimum_context: int, disk_free_bytes: int,
                isolation_check: Callable[[], bool]) -> AdvisorReport:
    """Trusted host entrypoint, not a model tool or an OS sandbox.

    The caller must enforce offline execution, protected installation/working
    directory and no credential access before granting this witness.
    """
    if (type(worker_id) is not str or not _NAME.fullmatch(worker_id)
            or type(pin) is not PinnedLocalPlugin or pin.name != "llmfit"
            or pin.declared_version != VERSION
            or not isinstance(cwd, Path) or not cwd.is_absolute() or not cwd.is_dir()
            or type(minimum_context) is not int or not 1024 <= minimum_context <= 131072
            or type(disk_free_bytes) is not int or disk_free_bytes < 0
            or not callable(isolation_check)):
        raise AdvisorError("Trusted pinned advisor configuration required")
    try:
        if isolation_check() is not True:
            raise AdvisorError("Offline OS isolation unverified")
        if inspect_pinned_plugin(pin).binary_state != "BINARY_VERIFIED":
            raise AdvisorError("Advisor executable pin differs")
        env = {key: value for key, value in os.environ.items()
               if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}}
        env["LLMFIT_GH_CLIENT_ID"] = ""
        env["NO_COLOR"] = "1"
        result = run_bounded((str(pin.executable), "--no-dashboard", "--json",
                              "recommend", "--codes", "--use-case", "coding", "--limit", "5"),
                             cwd=cwd, environment=env, timeout_seconds=30,
                             stdout_limit=MAX_REPORT_BYTES, stderr_limit=8192)
        if (result.returncode != 0 or isolation_check() is not True
                or inspect_pinned_plugin(pin).binary_state != "BINARY_VERIFIED"):
            raise AdvisorError("Advisor execution failed or binary changed")
        now = int(time.time())
        return parse_advice(result.stdout, worker_id=worker_id, expected_worker_id=worker_id,
                            observed_epoch=now, now_epoch=now, minimum_context=minimum_context,
                            disk_free_bytes=disk_free_bytes)
    except (AdvisorError, BoundedProcessError, OSError):
        # No stderr, commands, paths or model claims are echoed.
        return AdvisorReport("ADVISOR_UNAVAILABLE", worker_id, reason="Advisor not qualified or unavailable")


def _read_pinned_json(path: Path, expected_sha256: str) -> bytes:
    if (not isinstance(path, Path) or not path.is_absolute()
            or type(expected_sha256) is not str or not _SHA.fullmatch(expected_sha256)):
        raise AdvisorError("Invalid report pin")
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not 1 <= info.st_size <= MAX_REPORT_BYTES):
        raise AdvisorError("Unsafe advisor input")
    with path.open("rb") as stream:
        raw = stream.read(MAX_REPORT_BYTES + 1)
    if not 1 <= len(raw) <= MAX_REPORT_BYTES or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise AdvisorError("Advisor input changed")
    return raw


def read_advice_file(path: Path, *, expected_sha256: str, **context) -> AdvisorReport:
    """Read an explicitly supplied advisory report, never launch the binary."""
    worker_id = context["expected_worker_id"]
    try:
        return parse_advice(_read_pinned_json(path, expected_sha256), **context)
    except (AdvisorError, OSError, ValueError):
        return AdvisorReport("ADVISOR_UNAVAILABLE", worker_id, reason="Advisor report invalid or stale")


@dataclass(frozen=True)
class ReviewedModel:
    catalog_name: str
    quantization: str
    pin: PinnedModel
    license_id: str
    review_sha256: str
    context_tokens: int
    weight_bytes: int
    scratch_bytes: int
    tool_support: bool


@dataclass(frozen=True)
class ReviewedCatalogue:
    sha256: str
    models: tuple[ReviewedModel, ...]


@dataclass(frozen=True)
class ModelProposal:
    catalog_name: str
    quantization: str
    status: str
    model_name: str = ""
    digest: str = ""
    required_free_bytes: int = 0


@dataclass(frozen=True)
class ProposalReport:
    status: str
    worker_id: str
    catalogue_sha256: str | None = None
    proposals: tuple[ModelProposal, ...] = ()
    can_select: bool = False
    can_provision: bool = False
    benchmark_required: bool = True


def read_reviewed_catalogue(path: Path, *, expected_sha256: str) -> ReviewedCatalogue:
    """Only explicit operator-approved file bytes may define HF→Ollama mapping.

    Review hashes and SPDX-style identifiers record the host's decision; this
    parser does not perform legal review or authenticate a reviewer. Nothing
    is downloaded, and a model-supplied digest is not a trusted approval.
    """
    raw = _read_pinned_json(path, expected_sha256)
    try:
        doc = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise AdvisorError("Invalid reviewed catalogue JSON") from exc
    if (type(doc) is not dict or set(doc) != {"schema", "models"}
            or doc["schema"] != "llmfit-reviewed-catalogue/v1"
            or type(doc["models"]) is not list or not 1 <= len(doc["models"]) <= 200):
        raise AdvisorError("Invalid reviewed catalogue envelope")
    records = []
    keys, tags = set(), set()
    for row in doc["models"]:
        if type(row) is not dict or set(row) != {
            "catalog_name", "quantization", "ollama_name", "digest", "license_id",
            "review_sha256", "context_tokens", "weight_bytes", "scratch_bytes", "tool_support",
        }:
            raise AdvisorError("Invalid reviewed catalogue entry")
        name, quant = row["catalog_name"], row["quantization"]
        pin = PinnedModel(row["ollama_name"], row["digest"])
        try:
            pin.validate()
        except ModelPullError as exc:
            raise AdvisorError("Invalid reviewed model pin") from exc
        # A mutable default alias is not an explicit mapping. Digest remains
        # mandatory even for a versioned tag.
        if (type(name) is not str or not _MODEL.fullmatch(name)
                or type(quant) is not str or not _QUANT.fullmatch(quant)
                or ":" not in pin.name.rsplit("/", 1)[-1]
                or type(row["license_id"]) is not str
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,79}", row["license_id"])
                or row["license_id"].upper() in {"NONE", "NOASSERTION", "UNKNOWN"}
                or type(row["review_sha256"]) is not str or not _SHA.fullmatch(row["review_sha256"])
                or type(row["context_tokens"]) is not int or not 1024 <= row["context_tokens"] <= 131072
                or type(row["weight_bytes"]) is not int or not 1 <= row["weight_bytes"] <= 500 * 1024**3
                or type(row["scratch_bytes"]) is not int or not 0 <= row["scratch_bytes"] <= 500 * 1024**3
                or type(row["tool_support"]) is not bool):
            raise AdvisorError("Unreviewed or invalid catalogue metadata")
        key = (name, quant)
        if key in keys or pin.name.casefold() in tags:
            raise AdvisorError("Ambiguous reviewed model mapping")
        keys.add(key)
        tags.add(pin.name.casefold())
        records.append(ReviewedModel(name, quant, pin, row["license_id"], row["review_sha256"],
                                    row["context_tokens"], row["weight_bytes"],
                                    row["scratch_bytes"], row["tool_support"]))
    return ReviewedCatalogue(expected_sha256, tuple(records))


def reconcile_advice(report: AdvisorReport, catalogue: ReviewedCatalogue, *,
                     inventory: Inventory, volume: ModelVolumeInspection,
                     worker_id: str, now_epoch: int, minimum_context: int = 8192,
                     require_tools: bool = True) -> ProposalReport:
    """Compare suggestions against approved pins and the actual local inventory.

    This is not a new selector or installer. A missing/mismatched model
    remains pending; no pull, grant, healthcheck or benchmark is inferred.
    """
    if (type(report) is not AdvisorReport or type(catalogue) is not ReviewedCatalogue
            or type(inventory) is not Inventory or type(volume) is not ModelVolumeInspection
            or type(worker_id) is not str or not _NAME.fullmatch(worker_id)
            or report.worker_id != worker_id or report.status != "ADVISORY_ONLY"
            or report.schema_version != VERSION
            or type(report.observed_epoch) is not int or type(now_epoch) is not int
            or not 0 <= report.observed_epoch <= now_epoch
            or now_epoch - report.observed_epoch > MAX_AGE_SECONDS
            or type(minimum_context) is not int or not 1024 <= minimum_context <= 131072
            or type(require_tools) is not bool):
        return ProposalReport("ADVISOR_UNAVAILABLE", worker_id)
    if inventory.ollama.status != "FOUND_VALID":
        return ProposalReport("INVENTORY_PENDING_SERVICE", worker_id, catalogue.sha256)
    if len(inventory.models) > 10000:
        return ProposalReport("INVENTORY_UNVERIFIED", worker_id, catalogue.sha256)
    installed = {}
    for model in inventory.models:
        # Match only exact tags; preserve the distinction between absent
        # model and conflicting user-owned tag.
        if model.name in installed:
            return ProposalReport("INVENTORY_UNVERIFIED", worker_id, catalogue.sha256)
        installed[model.name] = model.digest
    approved = {(row.catalog_name, row.quantization): row for row in catalogue.models}
    proposals = []
    for hint in report.hints:
        entry = approved.get((hint.catalog_name, hint.quantization))
        if entry is None:
            proposals.append(ModelProposal(hint.catalog_name, hint.quantization, "UNMAPPED"))
            continue
        required = max(entry.weight_bytes, hint.estimated_weight_bytes) + entry.scratch_bytes + 2 * 1024**3
        def proposal(status):
            return ModelProposal(hint.catalog_name, hint.quantization, status,
                                 entry.pin.name, entry.pin.digest, required)
        if (min(entry.context_tokens, hint.context_tokens) < minimum_context
                or require_tools and not entry.tool_support):
            proposals.append(proposal("CAPABILITY_UNQUALIFIED"))
        elif entry.pin.name in installed:
            observed = installed[entry.pin.name]
            # Ollama may expose a bare SHA256 or a prefixed digest. No
            # case folding, fuzzy tag lookup, or truncated digest accepted.
            if observed == entry.pin.digest or observed == entry.pin.digest.removeprefix("sha256:"):
                proposals.append(proposal("BENCHMARK_INSTALLED"))
            else:
                proposals.append(proposal("DIFFERENT_LOCAL_DIGEST"))
        elif (volume.status != "VOLUME_AVAILABLE" or type(volume.free_bytes) is not int
              or volume.free_bytes < required):
            proposals.append(proposal("INSUFFICIENT_MODEL_VOLUME"))
        else:
            proposals.append(proposal("PROVISION_REVIEW_REQUIRED"))
    # Prefer reuse without overriding the order of hints inside each group.
    proposals.sort(key=lambda row: row.status != "BENCHMARK_INSTALLED")
    return ProposalReport("ADVISORY_ONLY", worker_id, catalogue.sha256, tuple(proposals))
