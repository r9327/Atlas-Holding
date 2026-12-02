"""Deterministic, bounded offline batch import for Documentalist sources.

Reads a flat directory sequentially and writes one immutable exchange file per
source. No recursion, network, execution of document text, deletion or overwrite.
Existing exports are reused only when their contents still match the source;
changes require separate review and produce a conflict rather than data loss.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from typing import Callable

from .document_csv import ingest_csv_records
from .document_exchange import export_document_batch
from .document_html import ingest_html_table
from .document_intake import (
    DocumentIntakeError, MAX_DOCUMENT_BYTES, _timestamp, ingest_json_records,
)
from .document_markdown import ingest_markdown_table

_FORMATS = {
    ".json": ingest_json_records,
    ".csv": ingest_csv_records,
    ".html": ingest_html_table,
    ".htm": ingest_html_table,
    ".md": ingest_markdown_table,
    ".markdown": ingest_markdown_table,
}
_MAX_SCANNED = 10000
_MAX_FILES = 2000
_MAX_TOTAL_BYTES = 256 * 1024 * 1024


class DocumentFolderError(ValueError):
    """Invalid inputs, contradictory previously exported data or write failure."""


@dataclass(frozen=True, slots=True)
class FolderImport:
    scanned: int
    eligible: int
    created: int
    reused: int
    input_bytes: int
    output_bytes: int
    export_digests: tuple[tuple[str, str], ...] = ()


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise DocumentFolderError("duplicate saved exchange key")
        result[key] = value
    return result


def _linked(info: os.stat_result) -> bool:
    return bool(stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _regular_size(path: Path) -> int:
    info = path.lstat()
    if _linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise DocumentFolderError("unsafe source/output: symlinks, reparse points and hard links prohibited")
    return info.st_size


def _matched_digest(path: Path, fresh: bytes) -> str | None:
    if _regular_size(path) > MAX_DOCUMENT_BYTES:
        raise DocumentFolderError("unsafe or oversized existing output")
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_DOCUMENT_BYTES + 1)
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise DocumentFolderError("oversized existing output")
        old = json.loads(raw, object_pairs_hook=_unique_pairs)
        new = json.loads(fresh)
    except (ValueError, UnicodeError, TypeError, RecursionError) as exc:
        raise DocumentFolderError("invalid saved exchange") from exc
    if not isinstance(old, dict) or set(old) != set(new):
        raise DocumentFolderError("saved exchange schema mismatch")
    try:
        _timestamp(old.get("collected_at"))
    except DocumentIntakeError as exc:
        raise DocumentFolderError("invalid saved provenance timestamp") from exc
    # Timestamp records the FIRST successful import. A later identical import
    # must not change or silently reset the provenance timestamp.
    new["collected_at"] = old["collected_at"]
    return hashlib.sha256(raw).hexdigest() if old == new else None


def render_exchange(name: str, raw: bytes, *, id_field: str, collected_at: str) -> bytes:
    """Canonical conversion shared by execution and independent artifact settlement."""
    ext = Path(name).suffix.lower()
    if ext not in _FORMATS:
        raise DocumentFolderError("Unsupported document format")
    options = {"table_index": 0} if ext in (".md", ".markdown", ".html", ".htm") else {}
    try:
        batch = _FORMATS[ext](raw, source="local:" + name, collected_at=collected_at,
                              id_field=id_field, **options)
        return export_document_batch(batch)
    except DocumentIntakeError as exc:
        raise DocumentFolderError("invalid source: " + name) from exc


def import_document_folder(
    input_dir: Path,
    output_dir: Path,
    *,
    id_field: str = "id",
    max_files: int = _MAX_FILES,
    max_total_bytes: int = _MAX_TOTAL_BYTES,
    collected_at: str | None = None,
    should_stop: Callable[[], bool] | None = None,
    expected_sources: dict[str, str] | None = None,
) -> FolderImport:
    """Process up to max_files tabular documents, one at a time.

    This mode deliberately does not crawl nested directories or parse PDF/Word
    files. Unknown extensions are ignored, not mislabelled as processed.
    """
    if not isinstance(input_dir, Path) or not isinstance(output_dir, Path):
        raise DocumentFolderError("folder paths must be Path instances")
    if (type(max_files) is not int or not 1 <= max_files <= _MAX_FILES
            or not isinstance(id_field, str) or not 1 <= len(id_field) <= 100
            or type(max_total_bytes) is not int
            or not 1 <= max_total_bytes <= 2 * 1024 * 1024 * 1024):
        raise DocumentFolderError("invalid batch configuration")
    if expected_sources is not None and (not isinstance(expected_sources, dict) or not expected_sources):
        raise DocumentFolderError("Pinned sources must be a nonempty mapping")
    if should_stop is not None and not callable(should_stop):
        raise DocumentFolderError("invalid cancellation check")

    def check_stop() -> None:
        if should_stop is not None and should_stop():
            raise DocumentFolderError("document import stopped at safe boundary")

    check_stop()
    if not input_dir.is_dir() or _linked(input_dir.lstat()):
        raise DocumentFolderError("input must be an existing non-symlink directory")
    if output_dir.is_symlink() or (output_dir.exists() and
            (not output_dir.is_dir() or _linked(output_dir.lstat()))):
        raise DocumentFolderError("unsafe output directory")
    if input_dir.resolve() == output_dir.resolve():
        raise DocumentFolderError("input and output directories must differ")
    now = collected_at or datetime.now(timezone.utc).isoformat()
    if not isinstance(now, str):
        raise DocumentFolderError("invalid collection time")

    selected: list[Path] = []
    names: set[str] = set()
    scanned = 0
    with os.scandir(input_dir) as iterator:
        for entry in iterator:
            scanned += 1
            if scanned > _MAX_SCANNED:
                raise DocumentFolderError("too many input directory entries")
            check_stop()
            file_path = Path(entry.path)
            info = entry.stat(follow_symlinks=False)
            if _linked(info):
                raise DocumentFolderError("source symlinks and reparse points are prohibited")
            if expected_sources is not None and file_path.name not in expected_sources:
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            if file_path.suffix.lower() not in _FORMATS:
                continue
            # Windows DirEntry.stat may omit st_nlink; the complete
            # preflight below uses Path.lstat before any output is written.
            name_key = file_path.name.casefold()
            if name_key in names:
                raise DocumentFolderError("case-colliding source filenames")
            names.add(name_key)
            selected.append(file_path)
            if len(selected) > max_files:
                raise DocumentFolderError("batch source count exceeds quota")
    selected.sort(key=lambda p: (p.name.casefold(), p.name))
    if expected_sources is not None and {p.name for p in selected} != set(expected_sources):
        raise DocumentFolderError("Missing pinned source")
    # Reject an excessive batch before creating ANY exported documents.
    projected_bytes = 0
    for candidate in selected:
        check_stop()
        size = _regular_size(candidate)
        if size > MAX_DOCUMENT_BYTES:
            raise DocumentFolderError("source exceeds 8 MiB")
        projected_bytes += size
        if projected_bytes > max_total_bytes:
            raise DocumentFolderError("batch exceeds total byte budget")
    check_stop()
    output_dir.mkdir(parents=True, exist_ok=True)
    if _linked(output_dir.lstat()) or not output_dir.is_dir():
        raise DocumentFolderError("unsafe output directory")

    created = reused = input_bytes = output_bytes = 0
    export_digests = []
    for source in selected:
        check_stop()
        size = _regular_size(source)
        if size > MAX_DOCUMENT_BYTES:
            raise DocumentFolderError("source exceeds 8 MiB")
        if input_bytes + size > max_total_bytes:
            raise DocumentFolderError("batch exceeds total byte budget")
        with source.open("rb") as stream:
            raw = stream.read(min(MAX_DOCUMENT_BYTES, max_total_bytes - input_bytes) + 1)
        if len(raw) > MAX_DOCUMENT_BYTES or input_bytes + len(raw) > max_total_bytes:
            raise DocumentFolderError("source exceeds batch byte budget")
        if expected_sources is not None and hashlib.sha256(raw).hexdigest() != expected_sources[source.name]:
            raise DocumentFolderError("Pinned source digest differs: " + source.name)
        wire = render_exchange(source.name, raw, id_field=id_field, collected_at=now)
        check_stop()
        target = output_dir / (source.name + ".batch.json")
        input_bytes += len(raw)
        output_bytes += len(wire)
        if expected_sources is not None and output_bytes > 512 * 1024 * 1024:
            raise DocumentFolderError("Local service export byte budget exceeded")
        if target.exists() or target.is_symlink():
            digest = _matched_digest(target, wire)
            if digest is None:
                raise DocumentFolderError("existing output conflicts: " + target.name)
            if expected_sources is not None:
                export_digests.append((source.name, digest))
            reused += 1
            continue
        # A partial write is never published under the final export name.
        # Hard-link publication is create-only on NTFS/POSIX. If a power loss
        # leaves an extra link, subsequent validation refuses that artifact.
        fd, stage = tempfile.mkstemp(prefix=".export-", dir=output_dir)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(wire)
                out.flush()
                os.fsync(out.fileno())
            check_stop()
            try:
                os.link(stage, target)
            except FileExistsError as exc:
                raise DocumentFolderError("output created concurrently") from exc
        finally:
            Path(stage).unlink(missing_ok=True)
        created += 1
        if expected_sources is not None:
            export_digests.append((source.name, hashlib.sha256(wire).hexdigest()))
    return FolderImport(scanned, len(selected), created, reused, input_bytes, output_bytes,
                        tuple(export_digests))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import bounded tabular documents from one folder")
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--id-field", default="id")
    parser.add_argument("--max-files", type=int, default=_MAX_FILES)
    parser.add_argument("--max-bytes", type=int, default=_MAX_TOTAL_BYTES)
    args = parser.parse_args(argv)
    try:
        result = import_document_folder(
            args.input_dir, args.out_dir, id_field=args.id_field,
            max_files=args.max_files, max_total_bytes=args.max_bytes,
        )
    except (DocumentFolderError, OSError, ValueError, UnicodeError) as exc:
        print(json.dumps({"status": "ERROR", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps({
        "status": "EXPORTED",
        "scanned": result.scanned,
        "eligible": result.eligible,
        "created": result.created,
        "reused": result.reused,
        "source_bytes": result.input_bytes,
        "exchange_bytes": result.output_bytes,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
