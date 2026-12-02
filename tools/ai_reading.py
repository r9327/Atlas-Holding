"""Select contribution contracts and guard the first local patch; never certify QA."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys


from holding.git_contract_blobs import ContractBlobError, read_contract_blobs


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ".ai/task_profiles.json"
OPERATING_CONTRACT = "docs/AGENT_OPERATING_CONTRACT.md"
CORE = (
    "AGENTS.md", OPERATING_CONTRACT, "AI_ENTRYPOINT.md", "ZERO_TRUST_RULES.md",
    "docs/HOLDING_CERTIFICATION.md", "docs/USER_AUTONOMY_PROFILE.md",
    PROFILE,
)
ARCHITECTURE = (
    "docs/ARCHITECTURE_REGRESSION_GATE.md",
    ".agents/skills/architecture-impact/SKILL.md",
)
TOOLS = ("docs/TOOLCHAIN.md", "docs/LOCAL_MCP.md",
         ".agents/skills/plugin-trust/SKILL.md", "config/tool_registry.json")
ROADMAP = ("docs/ROADMAP_INTAKE.md", "docs/ONLINE_REVALIDATION.md",
           "docs/AUTOPILOT_PLAN.md")
QUALITY = (".agents/skills/evidence-driven-validation/SKILL.md",
           "docs/QUALITY_RELEASE_GATES.md", "docs/WINDOWS_LIVE_ACCEPTANCE.md")
SPECIALIZED = tuple(dict.fromkeys((*ARCHITECTURE, *TOOLS, *ROADMAP, *QUALITY)))
PROVIDERS = {"claude": "CLAUDE.md", "copilot": ".github/copilot-instructions.md"}
SHA = re.compile(r"[0-9a-f]{40}")
MAX_DOCUMENT = 256 * 1024
MAX_SCOPE_PATHS = 64
MAX_LOT_PATHS = 16
MAX_PATH_LENGTH = 8192
MAX_SECTION_RANGES = 128
MAX_HEADING_BYTES = 256
MAX_RECEIPT_BYTES = 8 * 1024 * 1024
MAX_FIRST_PATCH_BYTES = 256 * 1024
MAX_FIRST_PATCH_TARGET_BYTES = 8 * 1024 * 1024


class ReadingError(ValueError):
    """The requested reading inventory could not be established."""


@dataclass(frozen=True)
class Document:
    path: str
    sha256: str
    characters: int
    utf8_bytes: int
    git_blob_sha: str


def _git(root: Path, *args: str, stdin: bytes | None = None) -> bytes:
    # Do not let inherited repository selectors, alternate object stores or
    # injected Git configuration redirect the caller-pinned snapshot.
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.run(
            ["git", "--no-replace-objects", "--literal-pathspecs",
             "--no-optional-locks", "-c", "core.fsmonitor=false",
             "-C", str(root), *args],
            check=True, capture_output=True,
            timeout=15, input=stdin, env=env,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReadingError("Git snapshot unavailable") from exc


def _tree_blobs(root: Path, sha: str, paths: tuple[str, ...]) -> dict[str, str]:
    if not paths:
        return {}
    entry = _git(root, "ls-tree", "--full-tree", "-z", sha, "--", *paths)
    requested = {path.encode("utf-8"): path for path in paths}
    result = {}
    for record in entry.split(b"\x00"):
        match = re.fullmatch(rb"100(?:644|755) blob ([0-9a-f]{40})\t([^\x00]+)", record)
        if match and match[2] in requested:
            path = requested[match[2]]
            if path in result:
                raise ReadingError(f"Duplicate contract entry: {path}")
            result[path] = match[1].decode("ascii")
    return result


def _documents(root: Path, sha: str,
               paths: tuple[str, ...]) -> list[tuple[Document, str]]:
    """Read fixed contract paths in bounded batches, once per unique blob."""
    if not paths:
        return []

    def read(*args: str, stdin: bytes) -> bytes:
        return _git(root, *args, stdin=stdin)

    try:
        blobs = read_contract_blobs(_tree_blobs(root, sha, paths), paths, read,
                                    max_document=MAX_DOCUMENT)
    except ContractBlobError as exc:
        raise ReadingError(str(exc)) from exc
    return [(Document(blob.path, blob.digest, len(blob.text), blob.size, blob.blob_sha),
             blob.text) for blob in blobs]


def _document(root: Path, sha: str, path: str) -> tuple[Document, str]:
    return _documents(root, sha, (path,))[0]


def _exact_path(path: str) -> bool:
    if not isinstance(path, str) or not path or "\\" in path:
        return False
    if len(path) > MAX_PATH_LENGTH or any(c in path for c in "*?[]:\x00\r\n"):
        return False
    try:
        path.encode("utf-8")
    except UnicodeError:
        return False
    p = PurePosixPath(path)
    return not p.is_absolute() and p.as_posix() == path and ".." not in p.parts


def _lot_path(path: str) -> bool:
    return _exact_path(path) and (
        path == "ROADMAP.md" or (
            path.startswith("docs/roadmap/")
            and path.endswith((".md", ".plan.json"))
        )
    )


def _path_scope(path: str, task: str) -> tuple[str, ...] | None:
    # The caller has already checked that this is an exact regular Git path.
    if _lot_path(path):
        return (*SPECIALIZED, path)
    if path in PROVIDERS.values():
        return (path,) if task == "read_only" else (*SPECIALIZED, path)
    # Only direct inspection of a known contract has a narrow advisory
    # route. Source changes can have transitive effects: do not infer their
    # complete obligations from substrings of filenames.
    if task == "read_only":
        if path in CORE:
            return ()
        for group in (ARCHITECTURE, TOOLS, ROADMAP, QUALITY):
            if path in group:
                return group
    if path in (*CORE, *SPECIALIZED, *PROVIDERS.values(), "ROADMAP.md", "README.md"):
        return SPECIALIZED
    if path.startswith("docs/") and path.endswith(".md"):
        # An ordinary documentation source is a known scope, not necessarily
        # an authority to add to the mandatory contract set. Retain the full
        # specialized contracts because doc edits can change release rules.
        return SPECIALIZED
    if path.startswith(("holding/", "tests/", "tools/", "docs/roadmap/",
                        ".ai/", ".agents/", ".github/", "config/",
                        "scripts/", "examples/profiles/")):
        return SPECIALIZED
    return None


def _budget_status(characters: int) -> str:
    return "ALERT" if characters > 5000 else "ABOVE_TARGET" if characters > 3000 else "WITHIN_TARGET"


def _bootstrap(report: dict, documents: list[Document]) -> dict:
    """Render a staged reading request, not the complete initial provider prompt."""
    scope = {
        "task": report["task"], "paths": report["requested_paths"],
        "provider": report["provider"], "risk": report["advisory_risk"],
        "lots": report["lot_paths"],
    }
    text = (
        "Atlas Holding contribution — lecture préparatoire uniquement.\n"
        f"Lire intégralement AGENTS.md, {OPERATING_CONTRACT}, AI_ENTRYPOINT.md, ZERO_TRUST_RULES.md "
        "et les contrats applicables avant toute mutation. Cette liste "
        "n'est ni exhaustive par construction, ni une permission, ni une preuve. "
        "Élargir la lecture si nécessaire; les missions sur un autre projet "
        "gardent leurs règles propres.\n"
        f"Commit de référence: {report['commit']}\n"
        "Périmètre (données): " + json.dumps(scope, ensure_ascii=True) + "\n"
        "Contrats sélectionnés (empreintes dans l'inventaire):\n"
        + "".join("- " + doc.path + "\n" for doc in documents)
    )
    if not all(report[key] for key in (
        "head_matches", "worktree_clean", "scope_resolved",
    )):
        text += "État non résolu ou divergent: lecture seule, diagnostic requis.\n"
    comparison = report.get("comparison")
    if comparison is not None:
        text += (f"Commit antérieur comparé: {comparison['previous_commit']}. "
                 "Aucune lecture, permission ni preuve transférée.\n")
    provider_path = PROVIDERS.get(report["provider"])
    provider_doc = next((doc for doc in documents if doc.path == provider_path), None)
    provider_chars = provider_doc.characters if provider_doc else 0
    provider_bytes = provider_doc.utf8_bytes if provider_doc else 0
    root_entry = next(doc for doc in documents if doc.path == "AGENTS.md")
    chars = len(text)
    size = len(text.encode("utf-8"))
    # Count the declared provider entry once in the initial preview, and
    # once in the selected document set. Never infer actual injection.
    initial = chars + provider_chars
    budget = _budget_status(initial)
    active = initial + root_entry.characters
    return {
        "text": text,
        "preview_characters": chars,
        "preview_utf8_bytes": size,
        "declared_provider_entry_characters": provider_chars,
        "declared_provider_entry_utf8_bytes": provider_bytes,
        "initial_preview_with_declared_entry_characters": initial,
        "initial_preview_with_declared_entry_utf8_bytes": size + provider_bytes,
        "preview_plus_unique_contracts_characters": chars + report["selected_document_characters"],
        "preview_plus_unique_contracts_utf8_bytes": size + report["selected_document_utf8_bytes"],
        "budget": budget,
        "active_agents_characters": root_entry.characters,
        "active_agents_utf8_bytes": root_entry.utf8_bytes,
        "preview_plus_active_agents_and_declared_entry_characters": active,
        "preview_plus_active_agents_and_declared_entry_utf8_bytes": (
            size + root_entry.utf8_bytes + provider_bytes
        ),
        "active_entry_budget": _budget_status(active),
        "active_entry_measurement_kind": "STATIC_SCENARIO_NOT_OBSERVED_INJECTION",
        "active_entry_budget_reason": (
            "The preview does not replace the active AGENTS.md or required contracts."
            if active > 3000 else None
        ),
        "budget_reason": (
            "Full scope and contract references preserved; no automatic truncation."
            if budget != "WITHIN_TARGET" else None
        ),
        "measurement_kind": "RENDERED_PREVIEW_NOT_OBSERVED_PROVIDER_PROMPT",
        "provider_injection": "NOT_OBSERVED",
        "contract_coverage": "NOT_VERIFIED",
        "mutation_authorized": False,
    }


def _section_ranges(path: str, text: str) -> tuple[str, list[dict]]:
    """Index lossless byte ranges; headings are labels, not semantic policy IDs."""
    raw = text.encode("utf-8")
    boundaries = [(0, 1, None)]
    lines = raw.splitlines(keepends=True)
    offset = 0
    fence = None
    mode = "MARKDOWN_HEADINGS" if path.endswith(".md") else "WHOLE_DOCUMENT"
    if path.endswith(".md"):
        for number, line in enumerate(lines, 1):
            body = line.rstrip(b"\r\n")
            marker = re.fullmatch(rb" {0,3}(`{3,}|~{3,})(.*)", body)
            if fence is not None:
                if (marker and marker[1][:1] == fence[:1]
                        and len(marker[1]) >= len(fence) and not marker[2].strip()):
                    fence = None
            elif marker:
                fence = marker[1]
            elif re.match(rb"^#{1,6}[ \t]+", body):
                # Labels are optional metadata. Preserve the full document
                # as one hashed range rather than exporting unbounded labels
                # or silently dropping the remaining sections.
                if (len(body) > MAX_HEADING_BYTES
                        or offset != 0 and len(boundaries) >= MAX_SECTION_RANGES):
                    mode = "WHOLE_DOCUMENT_INDEX_LIMIT"
                    boundaries = [(0, 1, None)]
                    break
                label = body.decode("utf-8")
                if offset == 0:
                    boundaries[0] = (0, 1, label)
                else:
                    boundaries.append((offset, number, label))
            offset += len(line)
    sections = []
    for (start, first, label), (end, next_line, _) in zip(
        boundaries, [*boundaries[1:], (len(raw), len(lines) + 1, None)],
    ):
        sections.append({
            "heading": label, "start_byte": start, "end_byte": end,
            "first_line": first, "last_line": next_line - 1,
            "sha256": hashlib.sha256(raw[start:end]).hexdigest(),
        })
    return mode, sections


def _receipt_document(doc: Document, text: str) -> dict:
    mode, sections = _section_ranges(doc.path, text)
    return dict(asdict(doc), section_index_mode=mode, sections=sections)


def _canonical_receipt(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def _workspace_binding(root: Path, ref: bytes, locations: list[bytes]) -> dict:
    if len(locations) != 2 or (ref != b"HEAD" and not ref.startswith(b"refs/heads/")):
        raise ReadingError("Git workspace identity unavailable")
    try:
        branch = None if ref == b"HEAD" else ref.decode("utf-8")
        canonical_paths = [os.path.normcase(str(path.resolve(strict=True))) for path in (
            root, *(Path(os.fsdecode(value)) for value in locations),
        )]
    except (OSError, RuntimeError, UnicodeError) as exc:
        raise ReadingError("Git workspace identity unavailable") from exc
    digest = hashlib.sha256(_canonical_receipt({"locations": canonical_paths})).hexdigest()
    return {"branch_ref": branch, "worktree_sha256": digest}


def _workspace_state(root: Path) -> tuple[bytes, list[bytes]]:
    fields = _git(root, "rev-parse", "--symbolic-full-name", "HEAD", "--path-format=absolute",
                  "--git-dir", "--git-common-dir").splitlines()
    if len(fields) != 3:
        raise ReadingError("Git workspace identity unavailable")
    return fields[0], fields[1:]


def _receipt_workspace(root: Path) -> dict:
    ref, locations = _workspace_state(root)
    return _workspace_binding(root, ref, locations)


def _retrieval_receipt(report: dict, retrieved: list[tuple[Document, str]], workspace: dict) -> dict:
    """Describe exact retrieved bytes; not an agent assertion or execution grant."""
    receipt = {
        "schema_version": 2,
        "kind": "HOLDING_CONTRIBUTION_RETRIEVAL_ONLY",
        "workspace": workspace,
        "commit": report["commit"], "task": report["task"],
        "provider": report["provider"], "advisory_risk": report["advisory_risk"],
        "requested_paths": report["requested_paths"],
        "unresolved_paths": report["unresolved_paths"],
        "lot_paths": report["lot_paths"],
        "scope_resolved": report["scope_resolved"],
        "head_matches": report["head_matches"],
        "worktree_clean": report["worktree_clean"],
        "documents": [_receipt_document(doc, text) for doc, text in retrieved],
        "contract_coverage": "NOT_VERIFIED", "agent_reading": "NOT_VERIFIED",
        "authorization_context": "NOT_VERIFIED", "runtime_preflight": "NOT_RUN",
        "mutation_authorized": False,
    }
    canonical = _canonical_receipt(receipt)
    result = dict(receipt, receipt_sha256=hashlib.sha256(canonical).hexdigest())
    if len(_canonical_receipt(result)) > MAX_RECEIPT_BYTES:
        raise ReadingError("Retrieval receipt exceeds metadata budget")
    return result


def _verify_worktree_root(root: Path) -> None:
    # A subdirectory or a parent repository is not the selected worktree.
    try:
        actual = Path(os.fsdecode(_git(root, "rev-parse", "--show-toplevel").rstrip(b"\r\n")))
        if actual.resolve(strict=True) != root.resolve(strict=True):
            raise ReadingError("Requested root is not the Git worktree root")
    except (OSError, RuntimeError, UnicodeError) as exc:
        raise ReadingError("Git worktree root unavailable") from exc


def _verify_commit(root: Path, sha: str) -> None:
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ReadingError("Exact lowercase commit SHA required")
    if _git(root, "rev-parse", "--verify", sha + "^{commit}").strip() != sha.encode():
        raise ReadingError("Commit identity mismatch")


def _compare_contracts(root: Path, previous_sha: str,
                       current: dict[str, str]) -> dict:
    """Compare Git object identities, not readings, permissions or proofs."""
    _verify_commit(root, previous_sha)
    previous = _tree_blobs(root, previous_sha, tuple(current))
    changes = []
    for path, current_blob in current.items():
        previous_blob = previous.get(path)
        if previous_blob is None:
            status = "MISSING_OR_NONREGULAR_BEFORE"
        elif previous_blob == current_blob:
            status = "UNCHANGED_BLOB"
        else:
            status = "CHANGED_BLOB"
        changes.append({
            "path": path, "previous_blob_sha": previous_blob,
            "current_blob_sha": current_blob, "status": status,
        })
    return {
        "previous_commit": previous_sha,
        "comparison_kind": "CURRENT_SELECTION_GIT_BLOBS_ONLY",
        "contracts": changes,
        "previous_scope_verified": False,
        "previous_reading_verified": False,
        "reading_reuse_authorized": False,
        "proof_reuse_authorized": False,
    }


def _first_order_plan(root: Path, sha: str, task: str, risk: str, provider: str,
                      paths: tuple[str, ...], checked: dict[str, str],
                      selected: tuple[str, ...], unresolved_paths: list[str],
                      lot_paths: tuple[str, ...], previous_sha: str | None) -> dict:
    # Only validate paths in the committed tree. Do not fetch a source or
    # rules blob here: the first useful read belongs to the calling agent.
    available = _tree_blobs(root, sha, selected)
    missing = [path for path in selected if path not in available]
    clean = not _git(root, "status", "--porcelain", "--untracked-files=normal")
    current = _git(root, "rev-parse", "--verify", "HEAD").strip() == sha.encode()
    resolved = bool(paths) and not unresolved_paths and not missing
    exact_source = next((path for path in paths if path in checked), None)
    if not current:
        action = {"kind": "RECHECK_CANDIDATE_SHA"}
    elif not clean:
        action = {"kind": "INSPECT_WORKTREE_DIFF_READ_ONLY"}
    elif missing:
        action = {"kind": "RESOLVE_MISSING_CONTRACTS_READ_ONLY"}
    elif exact_source is not None:
        action = {"kind": "READ_EXACT_SOURCE", "path": exact_source}
    else:
        action = {"kind": "LOCATE_SCOPE_READ_ONLY"}
    plan = {
        "kind": "FIRST_ORDER_READ_ONLY",
        "commit": sha,
        "task": task,
        "advisory_risk": risk,
        "provider": provider,
        "next_action": action,
        "required_before_edit": list(selected),
        "missing_contracts": missing,
        "unresolved_paths": unresolved_paths,
        "lot_paths": list(dict.fromkeys(lot_paths)),
        "head_matches": current,
        "worktree_clean": clean,
        "scope_resolved": resolved,
        "selected_contract_texts": "NOT_RETRIEVED",
        "mutation_authorized": False,
    }
    if previous_sha is not None:
        comparison = _compare_contracts(root, previous_sha, {
            path: available[path] for path in selected if path in available
        })
        entries = comparison.pop("contracts")
        comparison.update(
            unchanged_count=sum(entry["status"] == "UNCHANGED_BLOB" for entry in entries),
            changed_paths=[entry["path"] for entry in entries if entry["status"] == "CHANGED_BLOB"],
            missing_or_nonregular_before=[entry["path"] for entry in entries
                                          if entry["status"] == "MISSING_OR_NONREGULAR_BEFORE"],
        )
        plan["comparison"] = comparison
    return plan


def inventory(root: Path, sha: str, task: str, paths: tuple[str, ...],
              provider: str = "none", *, bootstrap: bool = False,
              include_contracts: bool = False,
              previous_sha: str | None = None,
              lot_paths: tuple[str, ...] = (), receipt: bool = False,
              first_order: bool = False) -> dict:
    """Inventory a Holding contribution at an exact commit, not a target mission.

    Retrieval proves neither reading by an agent nor permission to mutate.
    No project rules, provider token telemetry, or runtime preflight is inferred.
    """
    if first_order and (bootstrap or include_contracts or receipt):
        raise ReadingError("First-order output cannot include document contents or receipts")
    if (len(paths) > MAX_SCOPE_PATHS or len(lot_paths) > MAX_LOT_PATHS
            or any(not isinstance(path, str) or len(path) > MAX_PATH_LENGTH
                   for path in (*paths, *lot_paths))):
        raise ReadingError("Scope exceeds bounded inventory limits")
    if any(not _lot_path(path) for path in lot_paths):
        raise ReadingError("Lot must be an exact versioned roadmap document")
    _verify_worktree_root(root)
    _verify_commit(root, sha)
    if provider != "none" and provider not in PROVIDERS:
        raise ReadingError("Unknown provider")
    profile_doc, profile_text = _document(root, sha, PROFILE)
    try:
        profile = json.loads(profile_text)
        tasks = profile["task_profiles"]
        risk = tasks[task]["risk"]
        if (type(profile.get("schema_version")) is not int
                or profile["schema_version"] != 1
                or profile["status"] != "advisory_only"
                or risk not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}):
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ReadingError("Unknown task or invalid advisory profile") from exc
    selected = list(CORE)
    if provider != "none":
        selected.append(PROVIDERS[provider])
    # Batch scope existence checks without reading source file contents.
    checked = _tree_blobs(root, sha, tuple(dict.fromkeys(
        path for path in (*paths, *lot_paths) if _exact_path(path)
    )))
    if any(path not in checked for path in lot_paths):
        raise ReadingError("Lot missing or not a regular Git document")
    unresolved_paths = []
    for path in paths:
        scope = _path_scope(path, task) if path in checked else None
        if scope is None:
            unresolved_paths.append(path)
        else:
            selected.extend(scope)
    unresolved = not paths or bool(unresolved_paths)
    if unresolved or risk in {"HIGH", "CRITICAL"} or lot_paths:
        selected.extend(SPECIALIZED)
    selected.extend(lot_paths)
    selected = tuple(dict.fromkeys(selected))
    if first_order:
        return _first_order_plan(root, sha, task, risk, provider, paths, checked, selected,
                                 unresolved_paths, lot_paths, previous_sha)
    retrieved_by_path = {
        doc.path: (doc, text) for doc, text in _documents(
            root, sha, tuple(path for path in selected if path != PROFILE),
        )
    }
    retrieved_by_path[PROFILE] = (profile_doc, profile_text)
    retrieved = [retrieved_by_path[path] for path in selected]
    documents = [doc for doc, _ in retrieved]
    total = sum(doc.characters for doc in documents)
    comparison = (_compare_contracts(root, previous_sha, {
        doc.path: doc.git_blob_sha for doc in documents
    }) if previous_sha is not None else None)
    clean = not _git(root, "status", "--porcelain", "--untracked-files=normal")
    current = _git(root, "rev-parse", "--verify", "HEAD").strip() == sha.encode()
    report = {
        "commit": sha, "task": task, "advisory_risk": risk, "provider": provider,
        "head_matches": current, "worktree_clean": clean,
        "scope_resolved": not unresolved,
        "requested_paths": list(paths), "unresolved_paths": unresolved_paths,
        "lot_paths": list(dict.fromkeys(lot_paths)),
        "lot_context": "EXPLICIT_DOCUMENTS" if lot_paths else "NOT_SPECIFIED",
        "contract_coverage": "NOT_VERIFIED",
        "documents": [asdict(doc) for doc in documents],
        "selected_document_characters": total,
        "selected_document_utf8_bytes": sum(doc.utf8_bytes for doc in documents),
        "measurement_kind": "STATIC_SELECTED_DOCUMENTS_NOT_TRANSMITTED_PROMPT",
        "mutation_authorized": False, "runtime_preflight": "NOT_RUN",
        "provider_tokens": None,
    }
    if comparison is not None:
        report["comparison"] = comparison
    if bootstrap:
        report["bootstrap"] = _bootstrap(report, documents)
    if include_contracts:
        report["contract_texts"] = {doc.path: content for doc, content in retrieved}
    if receipt:
        report["retrieval_receipt"] = _retrieval_receipt(report, retrieved, _receipt_workspace(root))
    return report


def _unique_receipt_fields(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReadingError("Duplicate receipt JSON field")
        result[key] = value
    return result


def verify_retrieval_receipt(root: Path, sha: str, task: str, paths: tuple[str, ...],
                             claimed: bytes, provider: str = "none", *,
                             lot_paths: tuple[str, ...] = ()) -> None:
    """Recompute against caller-pinned inputs; a matching hash is not authority.

    This is only an exact retrieval comparison for Holding contributions. It
    does not establish a trusted project, mission, agent reading or runtime
    preflight, and it cannot authorize an edit even when the comparison agrees.
    """
    _matching_retrieval_receipt(root, sha, task, paths, claimed, provider, lot_paths)


def _matching_retrieval_receipt(root: Path, sha: str, task: str, paths: tuple[str, ...],
                                claimed: bytes, provider: str,
                                lot_paths: tuple[str, ...]) -> dict:
    if not isinstance(claimed, bytes) or not 0 < len(claimed) <= MAX_RECEIPT_BYTES:
        raise ReadingError("Invalid bounded retrieval receipt")
    try:
        supplied = json.loads(claimed.decode("utf-8"), object_pairs_hook=_unique_receipt_fields)
        if not isinstance(supplied, dict):
            raise ReadingError("Invalid retrieval receipt shape")
        normalized = _canonical_receipt(supplied)
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ReadingError("Invalid retrieval receipt JSON") from exc
    expected = inventory(root, sha, task, paths, provider, lot_paths=lot_paths,
                         receipt=True)["retrieval_receipt"]
    if normalized != _canonical_receipt(expected):
        raise ReadingError("Retrieval receipt differs from pinned snapshot or scope")
    return expected


def _require_patch_workspace(root: Path, sha: str, expected_workspace: dict) -> str:
    ref, locations = _workspace_state(root)
    branch = ref.removeprefix(b"refs/heads/")
    if not ref.startswith(b"refs/heads/") or not branch or branch.lower() in {b"main", b"master"}:
        raise ReadingError("A dedicated non-main branch is required")
    if locations[0] == locations[1]:
        raise ReadingError("A linked, isolated Git worktree is required")
    if _workspace_binding(root, ref, locations) != expected_workspace:
        raise ReadingError("Receipt workspace or branch changed before first patch")
    origin = _git(root, "remote", "get-url", "origin").strip().lower()
    if origin not in {
        b"https://github.com/r9327/atlas-holding",
        b"https://github.com/r9327/atlas-holding.git",
        b"git@github.com:r9327/atlas-holding.git",
        b"ssh://git@github.com/r9327/atlas-holding.git",
    }:
        raise ReadingError("The writer is scoped to the enrolled Atlas-Holding clone")
    if _git(root, "rev-parse", "--verify", "HEAD").strip() != sha.encode("ascii"):
        raise ReadingError("Candidate HEAD changed before first patch")
    if _git(root, "status", "--porcelain", "--untracked-files=normal"):
        raise ReadingError("First patch requires a clean worktree and index")
    return os.fsdecode(branch)


def _patch_targets(root: Path, patch: bytes, paths: tuple[str, ...]) -> tuple[str, ...]:
    # Let Git parse its diff format twice: summary rejects changes to the
    # shape of the tree and numstat -z returns unquoted, exact target names.
    if _git(root, "apply", "--summary", "-", stdin=patch):
        raise ReadingError("First patch must only modify existing regular text files")
    encoded = _git(root, "apply", "--numstat", "-z", "-", stdin=patch)
    if not encoded or not encoded.endswith(b"\0"):
        raise ReadingError("First patch contains no verified text modifications")
    targets = []
    for record in encoded[:-1].split(b"\0"):
        fields = record.split(b"\t", 2)
        if len(fields) != 3 or not fields[0].isdigit() or not fields[1].isdigit():
            raise ReadingError("First patch contains binary or invalid modifications")
        try:
            path = fields[2].decode("utf-8")
        except UnicodeError as exc:
            raise ReadingError("Patch path is not UTF-8") from exc
        if not _exact_path(path) or path not in paths or path in targets:
            raise ReadingError("Patch path is outside or duplicated in the approved scope")
        targets.append(path)
    return tuple(targets)


def _require_text_patch_targets(root: Path, sha: str, targets: tuple[str, ...]) -> None:
    # A textual hunk can modify an ASCII region of a binary blob. Git's
    # numstat describes the patch, not the encoding of the committed target.
    entries = _tree_blobs(root, sha, targets)
    if set(entries) != set(targets):
        raise ReadingError("First patch target is not an existing regular Git file")
    remaining = MAX_FIRST_PATCH_TARGET_BYTES
    for blob in dict.fromkeys(entries.values()):
        size_text = _git(root, "cat-file", "-s", blob).strip()
        if not re.fullmatch(rb"[0-9]{1,9}", size_text):
            raise ReadingError("Invalid first patch target size")
        size = int(size_text)
        if size > remaining:
            raise ReadingError("First patch target content exceeds inspection budget")
        remaining -= size
        raw = _git(root, "cat-file", "blob", blob)
        if (len(raw) != size or b"\0" in raw
                or hashlib.sha1(f"blob {size}\0".encode("ascii") + raw,
                                usedforsecurity=False).hexdigest() != blob):
            raise ReadingError("First patch target is binary or inconsistent")
        try:
            raw.decode("utf-8")
        except UnicodeError as exc:
            raise ReadingError("First patch target must be UTF-8 text") from exc


def apply_first_patch(root: Path, sha: str, task: str, paths: tuple[str, ...],
                      claimed: bytes, patch: bytes, provider: str = "none", *,
                      lot_paths: tuple[str, ...] = ()) -> dict:
    """Apply and stage a text edit through this guarded local writer only."""
    if task in {"read_only", "certification"}:
        raise ReadingError("This task type does not permit a first patch")
    if (not isinstance(patch, bytes) or not 0 < len(patch) <= MAX_FIRST_PATCH_BYTES
            or b"\0" in patch):
        raise ReadingError("Expected a bounded nonempty text patch")
    try:
        patch.decode("utf-8")
    except UnicodeError as exc:
        raise ReadingError("First patch must be UTF-8 text") from exc
    checked = _matching_retrieval_receipt(root, sha, task, paths, claimed, provider, lot_paths)
    if not (checked["head_matches"] and checked["worktree_clean"] and checked["scope_resolved"]):
        raise ReadingError("Receipt requires clean exact HEAD and resolved scope")
    branch = _require_patch_workspace(root, sha, checked["workspace"])
    targets = _patch_targets(root, patch, paths)
    _require_text_patch_targets(root, sha, targets)
    _git(root, "apply", "--check", "--index", "--whitespace=error", "-", stdin=patch)
    # Recheck just before writing. A linked worktree still requires a single
    # writer; no claim is made about tools that bypass this command.
    if _require_patch_workspace(root, sha, checked["workspace"]) != branch:
        raise ReadingError("Dedicated branch changed before first patch")
    _git(root, "apply", "--index", "--whitespace=error", "-", stdin=patch)
    return {
        "kind": "FIRST_PATCH_APPLIED_AND_STAGED",
        "commit": sha, "branch": branch, "paths": list(targets),
        "receipt_sha256": checked["receipt_sha256"], "certification": "NOT_RUN",
    }


def _read_receipt_file(path: Path) -> bytes:
    try:
        # Only a plain file; do not follow a link or block on a FIFO.
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as stream:
            if path.is_symlink() or not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ReadingError("Expected a regular receipt file")
            claimed = stream.read(MAX_RECEIPT_BYTES + 2)
    except OSError as exc:
        raise ReadingError("Cannot read the receipt file") from exc
    if len(claimed) == MAX_RECEIPT_BYTES + 1 and claimed.endswith(b"\n"):
        claimed = claimed[:-1]
    return claimed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--provider", choices=("none", *PROVIDERS), default="none")
    parser.add_argument("--bootstrap", action="store_true",
                        help="Render and measure a staged reading preview")
    parser.add_argument("--include-contracts", action="store_true",
                        help="Return complete selected contract text from the same commit")
    parser.add_argument("--previous-sha",
                        help="Compare selected contract blobs with an earlier exact commit")
    parser.add_argument("--lot", action="append", default=[],
                        help="Include an exact versioned roadmap document (repeatable)")
    receipts = parser.add_mutually_exclusive_group()
    receipts.add_argument("--first-order", action="store_true",
                          help="Plan the first read without fetching all selected rule texts")
    receipts.add_argument("--receipt", action="store_true",
                          help="Include exact document and section retrieval metadata")
    receipts.add_argument("--receipt-only", action="store_true",
                          help="Emit only the compact JSON receipt for independent verification")
    receipts.add_argument("--verify-receipt", action="store_true",
                          help="Read receipt on stdin; require clean exact HEAD and resolved scope")
    receipts.add_argument("--guarded-patch", type=Path, metavar="RECEIPT",
                          help="Verify receipt, apply and stage scoped first text patch from stdin")
    args = parser.parse_args()
    if args.first_order and (args.bootstrap or args.include_contracts):
        parser.error("First-order mode cannot include document contents or bootstrap")
    if (args.receipt_only or args.verify_receipt or args.guarded_patch is not None) and (
            args.bootstrap or args.include_contracts or args.previous_sha is not None):
        parser.error("Receipt and guarded-patch modes cannot include inventory output options")
    try:
        if args.guarded_patch is not None:
            try:
                patch = sys.stdin.buffer.read(MAX_FIRST_PATCH_BYTES + 1)
            except OSError as exc:
                raise ReadingError("Could not read the patch from stdin") from exc
            result = apply_first_patch(
                ROOT, args.sha, args.task, tuple(args.path), _read_receipt_file(args.guarded_patch),
                patch, args.provider, lot_paths=tuple(args.lot))
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.verify_receipt:
            try:
                claimed = sys.stdin.buffer.read(MAX_RECEIPT_BYTES + 2)
                if len(claimed) == MAX_RECEIPT_BYTES + 1 and claimed.endswith(b"\n"):
                    claimed = claimed[:-1]
            except OSError as exc:
                raise ReadingError("Could not read receipt from stdin") from exc
            checked = _matching_retrieval_receipt(
                ROOT, args.sha, args.task, tuple(args.path), claimed,
                args.provider, tuple(args.lot))
            if not (checked["head_matches"] and checked["worktree_clean"]
                    and checked["scope_resolved"]):
                raise ReadingError("Receipt requires clean exact HEAD and resolved scope")
            print(json.dumps({"retrieval_comparison": "MATCHED",
                              "commit": checked["commit"],
                              "receipt_sha256": checked["receipt_sha256"],
                              "runtime_preflight": "NOT_RUN",
                              "mutation_authorized": False}))
            return 0
        report = inventory(ROOT, args.sha, args.task, tuple(args.path), args.provider,
                           bootstrap=args.bootstrap, include_contracts=args.include_contracts,
                           previous_sha=args.previous_sha, lot_paths=tuple(args.lot),
                           receipt=args.receipt or args.receipt_only, first_order=args.first_order)
    except ReadingError as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    if args.receipt_only:
        print(_canonical_receipt(report["retrieval_receipt"]).decode("ascii"))
    elif args.first_order:
        print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(report[key] for key in (
        "head_matches", "worktree_clean", "scope_resolved",
    )) else 2


if __name__ == "__main__":
    raise SystemExit(main())
