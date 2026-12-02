"""Verifier of externally signed Doctor/CI evidence for the exact code SHA.

The verifying secret and evidence directory MUST belong to a separately
privileged supervisor, inaccessible to the code-writing agent or its subprocesses.
This module verifies receipts only. It never generates a signature or a PASS.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
from pathlib import Path
from typing import Callable
import re

from .schema import SIGNED_PROOF_SCHEMA, apply_schema
from .project_profile import ProjectProfile

SHA = re.compile(r"^[a-f0-9]{40}$")
NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,119}$")


class ProofError(ValueError):
    pass


def receipt_name(mission_id: str, candidate_sha: str, *,
                 project: ProjectProfile | None = None) -> str:
    """Stable routing only; the signed payload remains authoritative."""
    if not isinstance(mission_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", mission_id):
        raise ValueError("Invalid QA mission identifier")
    if not isinstance(candidate_sha, str) or not SHA.fullmatch(candidate_sha):
        raise ValueError("QA receipt requires an exact lowercase Git SHA")
    identity = mission_id if project is None else project.digest + ":" + mission_id
    return f"qa-{hashlib.sha256(identity.encode('utf-8')).hexdigest()[:20]}-{candidate_sha}.json"


def project_evidence_identity(project: ProjectProfile, mission_id: str) -> dict[str, str]:
    branch = project.mission_branch(mission_id)
    identity = {"project_digest": project.digest, "repository": project.repository,
                "branch": branch}
    if project.certification is not None:
        identity["certification_digest"] = project.certification.digest
    return identity


@dataclass(frozen=True)
class VerifiedProof:
    mission_id: str
    sha: str
    verdict: str
    artifact: str
    proof_digest: str
    runner: str


class ProofVerifier:
    """Validates signed result + local artifact, not free-form runner strings."""

    def __init__(self, evidence_root: str | Path, secret: bytes):
        candidate = Path(evidence_root)
        if candidate.is_symlink():
            raise ProofError("Evidence root cannot be a symlink")
        self.root = candidate.resolve(strict=True)
        if not self.root.is_dir():
            raise ProofError("Evidence root must be an existing directory")
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise ProofError("A protected 256-bit verifier secret is required")
        self.__key = secret

    def verify(self, receipt_name: str, *, mission_id: str, sha: str,
               should_stop: Callable[[], bool] | None = None,
               project: ProjectProfile | None = None) -> VerifiedProof:
        if should_stop is not None and should_stop():
            raise ProofError("Evidence verification interrupted by controller")
        if not NAME.fullmatch(receipt_name) or not SHA.fullmatch(sha):
            raise ProofError("Invalid receipt identifier or SHA")
        receipt_file = self.root / receipt_name
        if not receipt_file.is_file() or receipt_file.is_symlink():
            raise ProofError("No regular evidence receipt")
        # Read at most one byte past the limit. A corrupt multi-GB receipt
        # must never be loaded into the daemon's memory before rejection.
        with receipt_file.open("rb") as stream:
            raw = stream.read(32769)
        if not 0 < len(raw) <= 32768:
            raise ProofError("Receipt size out of bounds")
        try:
            envelope = json.loads(raw)
        except (ValueError, UnicodeError) as exc:
            raise ProofError("Unreadable evidence receipt") from exc
        if not isinstance(envelope, dict) or set(envelope) != {"payload", "mac"}:
            raise ProofError("Unsupported evidence envelope")
        payload = envelope["payload"]
        fields = {"schema", "mission_id", "sha", "verdict", "runner", "artifact", "artifact_sha256"}
        identity = {}
        if project is not None:
            try:
                identity = project_evidence_identity(project, mission_id)
            except ValueError as exc:
                raise ProofError("Invalid scoped evidence identity") from exc
            fields.update(identity)
        if not isinstance(payload, dict) or set(payload) != fields:
            raise ProofError("Project-bound signed evidence required" if project is not None
                             else "Invalid evidence fields")
        if any(payload[field] != expected for field, expected in identity.items()):
            raise ProofError("Evidence belongs to another project or branch")
        if (type(payload["schema"]) is not int or payload["schema"] != (2 if project is not None else 1)
                or payload["mission_id"] != mission_id
                or payload["sha"] != sha
                or payload["verdict"] not in ("PASS", "FAIL")
                or payload["runner"] not in ("doctor_atlas", "github_certification")):
            raise ProofError("Evidence does not match candidate mission and SHA")
        if not isinstance(envelope["mac"], str):
            raise ProofError("Invalid authentication tag")
        message = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        expected_mac = hmac.new(self.__key, message, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_mac, envelope["mac"]):
            raise ProofError("Unauthenticated Doctor/CI proof")
        name = payload["artifact"]
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ProofError("Unsafe artifact filename")
        artifact = self.root / name
        if not artifact.is_file() or artifact.is_symlink():
            raise ProofError("Missing or unsafe evidence artifact")
        if not isinstance(payload["artifact_sha256"], str):
            raise ProofError("Invalid evidence checksum")
        # Doctor artifacts may be large. Hash in bounded chunks so QA does
        # not cause unclassified Holding RAM spikes during regular coding.
        if artifact.stat().st_size > 1024 ** 3:
            raise ProofError("Evidence artifact exceeds 1 GiB limit")
        digest = hashlib.sha256()
        with artifact.open("rb") as stream:
            while True:
                if should_stop is not None and should_stop():
                    raise ProofError("Evidence verification interrupted by controller")
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        actual = digest.hexdigest()
        if not hmac.compare_digest(actual, payload["artifact_sha256"]):
            raise ProofError("Changed evidence artifact")
        return VerifiedProof(mission_id, sha, payload["verdict"], name,
                             hashlib.sha256(raw).hexdigest(), payload["runner"])

    def apply(self, store, receipt_name: str, *, mission_id: str) -> VerifiedProof:
        """Atomically settle QA_PENDING using verified signed evidence.

        Only the privileged supervisor may invoke this. Do not expose the
        verifier secret or direct SQLite access to an LLM or code worker.
        """
        from .state_store import StoreError
        scope = store.project_scope
        project = scope.profile if scope is not None else None
        if store.background_suspended():
            raise StoreError("Holding paused or stopped; signed QA settlement deferred")
        row = store.db.execute(
            "SELECT candidate_sha FROM missions WHERE id=? AND state='QA_PENDING'",
            (mission_id,),
        ).fetchone()
        if row is None or not SHA.fullmatch(row["candidate_sha"]):
            raise StoreError("No pending candidate to validate")
        candidate_sha = row["candidate_sha"]
        # Hash potentially large artifacts OUTSIDE BEGIN IMMEDIATE. Otherwise
        # a slow disk can prevent Pause/STOP for an unbounded time.
        proof = self.verify(
            receipt_name, mission_id=mission_id, sha=candidate_sha,
            should_stop=store.background_suspended, project=project)
        if proof.verdict == "PASS" and proof.runner != "github_certification":
            raise ProofError("A local Doctor PASS is advisory, not final certification")
        with store._transaction():
            if store.background_suspended():
                raise StoreError("Holding paused or stopped; signed QA settlement deferred")
            current = store.db.execute(
                "SELECT candidate_sha FROM missions WHERE id=? AND state='QA_PENDING'",
                (mission_id,),
            ).fetchone()
            if current is None or current["candidate_sha"] != proof.sha:
                raise StoreError("QA candidate changed during proof verification")
            # Keep every SHA's independent verdict. A later repaired commit
            # may replace the latest pointer, never the append-only history.
            apply_schema(store.db, SIGNED_PROOF_SCHEMA)
            replay = store.db.execute(
                "SELECT 1 FROM signed_proof_history WHERE mission_id=? AND candidate_sha=?",
                (mission_id, proof.sha)).fetchone()
            if replay is not None:
                # A repeated signed SHA is not fresh evidence. Return a
                # controlled error rather than crashing the QA watcher on
                # the history table's UNIQUE constraint.
                raise StoreError("Previously verified candidate SHA cannot be replayed")
            store.db.execute("""INSERT INTO signed_proof_history
                (mission_id,candidate_sha,verdict,artifact,receipt_digest,recorded_epoch)
                VALUES(?,?,?,?,?,strftime('%s','now'))""",
                (mission_id, proof.sha, proof.verdict, proof.artifact, proof.proof_digest))
            store.db.execute(
                "INSERT INTO signed_proofs(mission_id,candidate_sha,verdict,artifact,receipt_digest) "
                "VALUES(?,?,?,?,?) ON CONFLICT(mission_id) DO UPDATE SET "
                "candidate_sha=excluded.candidate_sha,verdict=excluded.verdict,"
                "artifact=excluded.artifact,receipt_digest=excluded.receipt_digest",
                (mission_id, proof.sha, proof.verdict, proof.artifact, proof.proof_digest),
            )
            store._transition(mission_id, "QA_PENDING", "DONE" if proof.verdict == "PASS" else "BLOCKED",
                              "signed proof:" + proof.proof_digest)
            if proof.verdict == "PASS":
                store.db.execute("UPDATE missions SET evidence_sha=? WHERE id=?", (proof.sha, mission_id))
            return proof
