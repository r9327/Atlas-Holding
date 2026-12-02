"""Read exact, bounded contract blobs with the caller's existing Git transport."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import re


class ContractBlobError(ValueError):
    pass


@dataclass(frozen=True)
class ContractBlob:
    path: str
    blob_sha: str
    digest: str
    size: int
    text: str


def read_contract_blobs(tree: dict[str, str], paths: tuple[str, ...],
                        read: Callable[..., bytes], *, max_document: int,
                        max_total: int | None = None) -> tuple[ContractBlob, ...]:
    """Dedupe Git reads by blob, preserve path order, and count all payload bytes."""
    if not paths:
        return ()
    by_blob = {}
    for path in paths:
        blob = tree.get(path)
        if blob is None:
            raise ContractBlobError(f"Missing regular contract: {path}")
        by_blob.setdefault(blob, path)
    query = "".join(blob + "\n" for blob in by_blob).encode("ascii")
    metadata = read("cat-file", "--batch-check", stdin=query).splitlines()
    if len(metadata) != len(by_blob):
        raise ContractBlobError("Incomplete contract metadata")
    sizes = {}
    for (blob, path), line in zip(by_blob.items(), metadata):
        match = re.fullmatch(rb"([0-9a-f]{40}) blob ([0-9]{1,9})", line)
        if not match or match[1] != blob.encode("ascii"):
            raise ContractBlobError(f"Invalid contract metadata: {path}")
        size = int(match[2])
        if not 0 < size <= max_document:
            raise ContractBlobError(f"Invalid contract size: {path}")
        sizes[blob] = size
    if max_total is not None and sum(sizes[tree[path]] for path in paths) > max_total:
        raise ContractBlobError("Required contracts exceed context budget")
    batch = read("cat-file", "--batch", stdin=query)
    offset = 0
    contents = {}
    for blob, path in by_blob.items():
        size = sizes[blob]
        header = f"{blob} blob {size}\n".encode("ascii")
        if not batch.startswith(header, offset):
            raise ContractBlobError(f"Invalid contract batch header: {path}")
        start = offset + len(header)
        end = start + size
        raw = batch[start:end]
        if len(raw) != size or batch[end:end + 1] != b"\n":
            raise ContractBlobError(f"Contract size changed: {path}")
        if hashlib.sha1(f"blob {size}\0".encode("ascii") + raw,
                        usedforsecurity=False).hexdigest() != blob:
            raise ContractBlobError(f"Contract object mismatch: {path}")
        try:
            text = raw.decode("utf-8")
        except UnicodeError as exc:
            raise ContractBlobError(f"Invalid UTF-8 contract: {path}") from exc
        if not text.strip():
            raise ContractBlobError(f"Empty contract: {path}")
        contents[blob] = (hashlib.sha256(raw).hexdigest(), text, size)
        offset = end + 1
    if offset != len(batch):
        raise ContractBlobError("Unexpected trailing contract batch data")
    result = []
    for path in paths:
        blob = tree[path]
        digest, text, size = contents[blob]
        result.append(ContractBlob(path, blob, digest, size, text))
    return tuple(result)
