"""Typed, offline local service contracts. No dynamic commands or model authority."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .project_registry import ProjectScope

DOCUMENT_ACCEPTANCE = "DOCUMENT_EXPORT_MATCHES_PINNED_SOURCES"
_DIGEST = re.compile(r"[a-f0-9]{64}")
_MISSION = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
_EXTENSIONS = frozenset({".json", ".csv", ".md", ".markdown", ".html", ".htm"})
_DEVICES = {"con", "prn", "aux", "nul"} | {f"{p}{i}" for p in ("com", "lpt") for i in range(1, 10)}


class LocalServiceError(ValueError):
    pass


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise LocalServiceError("Duplicate service contract field")
        out[key] = value
    return out


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_local_mission_id(value: str) -> None:
    if not isinstance(value, str) or not _MISSION.fullmatch(value):
        raise LocalServiceError("Local mission ID must be a safe lowercase identifier")


def validate_document_parameters(value: object) -> dict:
    if not isinstance(value, dict) or set(value) != {"sources", "id_field"}:
        raise LocalServiceError("Document service requires sources and id_field")
    field, sources = value["id_field"], value["sources"]
    if not isinstance(field, str) or not 1 <= len(field) <= 100 or any(ord(c) < 32 for c in field):
        raise LocalServiceError("Invalid document ID field")
    if not isinstance(sources, dict) or not 1 <= len(sources) <= 2000:
        raise LocalServiceError("Document service requires 1..2000 pinned sources")
    names = set()
    for name, digest in sources.items():
        if (not isinstance(name, str) or not _FILENAME.fullmatch(name)
                or ".." in name or name.endswith(".") or name.split(".")[0].lower() in _DEVICES
                or Path(name).suffix.lower() not in _EXTENSIONS or name.casefold() in names
                or not isinstance(digest, str) or not _DIGEST.fullmatch(digest)):
            raise LocalServiceError("Unsafe or duplicate pinned document source")
        names.add(name.casefold())
    return {"id_field": field, "sources": dict(sorted(sources.items()))}


def parse_local_document_roadmap(raw: str, resource: str) -> dict:
    try:
        doc = json.loads(raw, object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError, UnicodeError) as exc:
        raise LocalServiceError("Local roadmap must be valid JSON") from exc
    if (not isinstance(doc, dict) or set(doc) != {"schema", "project_digest", "missions"}
            or doc["schema"] != "local-service-roadmap/v1"
            or "local:" + str(doc["project_digest"]) != resource
            or not isinstance(doc["missions"], list) or not doc["missions"]):
        raise LocalServiceError("Local project requires a non-Git service contract with exact profile digest")
    # Storage compatibility: repo is an internal tagged resource, not a Git URL.
    return {"repo": resource, "missions": doc["missions"]}


@dataclass(frozen=True)
class LocalServiceResult:
    mission_id: str
    spec_sha256: str
    exports: tuple[tuple[str, str], ...]


def document_spec(raw: str, mission_id: str) -> dict:
    validate_local_mission_id(mission_id)
    try:
        spec = json.loads(raw, object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError) as exc:
        raise LocalServiceError("Invalid persisted service specification") from exc
    if (not isinstance(spec, dict) or spec.get("id") != mission_id
            or spec.get("operation") != "document_import"
            or spec.get("acceptance") != [DOCUMENT_ACCEPTANCE]
            or spec.get("external_required") is not False):
        raise LocalServiceError("Invalid persisted document mission contract")
    return validate_document_parameters(spec.get("parameters"))


def output_folder(scope: ProjectScope, mission_id: str) -> Path:
    validate_local_mission_id(mission_id)
    scope.verify()
    return scope.artifacts / ("m-" + mission_id)


def verify_document_result(scope: ProjectScope, raw_spec: str,
                           result: LocalServiceResult, *, should_stop=None) -> str:
    """Verify exact exported bytes and pinned provenance without inventing Git proof."""
    from .project_registry import _safe_existing
    from .document_intake import MAX_DOCUMENT_BYTES
    parameters = document_spec(raw_spec, result.mission_id)
    folder = output_folder(scope, result.mission_id)
    if not _safe_existing(folder, directory=True):
        raise LocalServiceError("Missing document output folder")
    if result.spec_sha256 != digest_text(raw_spec):
        raise LocalServiceError("Service specification changed")
    exports = dict(result.exports)
    if len(exports) != len(result.exports) or set(exports) != set(parameters["sources"]):
        raise LocalServiceError("Incomplete or duplicate document outputs")
    for name, expected in sorted(exports.items()):
        if should_stop is not None and should_stop():
            raise LocalServiceError("Local service settlement interrupted")
        path = folder / (name + ".batch.json")
        if not _safe_existing(path) or path.stat().st_size > MAX_DOCUMENT_BYTES:
            raise LocalServiceError("Missing or oversized document export")
        with path.open("rb") as stream:
            raw = stream.read(MAX_DOCUMENT_BYTES + 1)
        if len(raw) > MAX_DOCUMENT_BYTES or hashlib.sha256(raw).hexdigest() != expected:
            raise LocalServiceError("Export digest differs")
        try:
            batch = json.loads(raw, object_pairs_hook=_unique_pairs)
        except (ValueError, RecursionError) as exc:
            raise LocalServiceError("Invalid document export") from exc
        if (not isinstance(batch, dict) or batch.get("schema") != "documentalist-batch/v1"
                or batch.get("source") != "local:" + name
                or batch.get("source_sha256") != parameters["sources"][name]
                or not isinstance(batch.get("records"), list)):
            raise LocalServiceError("Export provenance differs from pinned input")
        for record in batch["records"]:
            if (not isinstance(record, dict) or set(record) != {"id", "sha256", "payload"}
                    or record["sha256"] != digest_text(canonical(record["payload"]))):
                raise LocalServiceError("Export record digest differs")
    return canonical({"schema": "local-service-receipt/v1", "project_digest": scope.digest,
                      "mission_id": result.mission_id, "spec_sha256": result.spec_sha256,
                      "operation": "document_import", "exports": exports})
