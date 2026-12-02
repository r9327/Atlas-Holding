"""Read-only contribution document selection; never an execution or QA gate."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ".ai/task_profiles.json"
CORE = (
    "AGENTS.md", "AI_ENTRYPOINT.md", "ZERO_TRUST_RULES.md",
    "docs/HOLDING_CERTIFICATION.md", "docs/USER_AUTONOMY_PROFILE.md",
    PROFILE,
)
ARCHITECTURE = (
    "docs/ARCHITECTURE_REGRESSION_GATE.md",
    ".agents/skills/architecture-impact/SKILL.md",
)
TOOLS = ("docs/TOOLCHAIN.md", "docs/LOCAL_MCP.md",
         ".agents/skills/plugin-trust/SKILL.md", "config/tool_registry.json")
ROADMAP = ("docs/ROADMAP_INTAKE.md", "docs/ONLINE_REVALIDATION.md")
QUALITY = (".agents/skills/evidence-driven-validation/SKILL.md",
           "docs/QUALITY_RELEASE_GATES.md", "docs/WINDOWS_LIVE_ACCEPTANCE.md")
SPECIALIZED = tuple(dict.fromkeys((*ARCHITECTURE, *TOOLS, *ROADMAP, *QUALITY)))
PROVIDERS = {"claude": "CLAUDE.md", "copilot": ".github/copilot-instructions.md"}
SHA = re.compile(r"[0-9a-f]{40}")
MAX_DOCUMENT = 256 * 1024


class ReadingError(ValueError):
    """The requested reading inventory could not be established."""


@dataclass(frozen=True)
class Document:
    path: str
    sha256: str
    characters: int
    utf8_bytes: int


def _git(root: Path, *args: str) -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True,
            timeout=15,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReadingError("Git snapshot unavailable") from exc


def _document(root: Path, sha: str, path: str) -> tuple[Document, str]:
    # Only paths from this tool's fixed catalogue are passed here. Read Git
    # objects rather than a mutable checkout, rejecting symlink/tree entries.
    entry = _git(root, "ls-tree", "-z", sha, "--", path)
    match = re.fullmatch(rb"100(?:644|755) blob ([0-9a-f]{40})\t([^\x00]+)\x00", entry)
    if not match or match[2] != path.encode("utf-8"):
        raise ReadingError(f"Missing regular contract: {path}")
    blob = match[1].decode("ascii")
    size = int(_git(root, "cat-file", "-s", blob))
    if not 0 < size <= MAX_DOCUMENT:
        raise ReadingError(f"Invalid contract size: {path}")
    raw = _git(root, "cat-file", "blob", blob)
    if len(raw) != size:
        raise ReadingError(f"Contract size changed: {path}")
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise ReadingError(f"Invalid UTF-8 contract: {path}") from exc
    if not text.strip():
        raise ReadingError(f"Empty contract: {path}")
    return Document(path, hashlib.sha256(raw).hexdigest(), len(text), len(raw)), text


def _path_scope(path: str) -> tuple[str, ...] | None:
    # Explicit repository-relative paths only. Unknown, glob and ambiguous
    # paths expand the advisory route instead of silently narrowing it.
    if not isinstance(path, str) or not path or "\\" in path:
        return None
    if any(c in path for c in "*?[]:\x00\r\n"):
        return None
    p = PurePosixPath(path)
    if p.is_absolute() or p.as_posix() != path or ".." in p.parts:
        return None
    if path in (*CORE, *SPECIALIZED, *PROVIDERS.values()) or path.startswith(
        (".ai/", ".agents/", ".github/", "config/")
    ):
        return SPECIALIZED
    if path.startswith("tools/"):
        return (*ARCHITECTURE, *QUALITY, *TOOLS)
    if path.startswith("holding/") or path.startswith("tests/"):
        name = p.name.casefold()
        docs = [*ARCHITECTURE, *QUALITY]
        if any(word in name for word in (
            "agent", "mcp", "tool", "model", "ollama", "inventory", "provision",
            "worker", "resource", "protocol", "opencode", "process",
        )):
            docs.extend(TOOLS)
        if any(word in name for word in (
            "mission", "roadmap", "engine", "autonomy", "state", "recovery",
            "sync", "github", "project", "service", "journal", "grant",
        )):
            docs.extend(ROADMAP)
        return tuple(docs)
    if path == "ROADMAP.md" or path.startswith("docs/roadmap/"):
        return (*ROADMAP, *ARCHITECTURE, *QUALITY)
    return None


def inventory(root: Path, sha: str, task: str, paths: tuple[str, ...],
              provider: str = "none") -> dict:
    """Inventory a Holding contribution at an exact commit, not a target mission.

    Retrieval proves neither reading by an agent nor permission to mutate.
    No project rules, provider token telemetry, or runtime preflight is inferred.
    """
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ReadingError("Exact lowercase commit SHA required")
    if _git(root, "rev-parse", "--verify", sha + "^{commit}").strip() != sha.encode():
        raise ReadingError("Commit identity mismatch")
    if provider != "none" and provider not in PROVIDERS:
        raise ReadingError("Unknown provider")
    profile_doc, profile_text = _document(root, sha, PROFILE)
    try:
        profile = json.loads(profile_text)
        tasks = profile["task_profiles"]
        risk = tasks[task]["risk"]
        if profile["status"] != "advisory_only" or risk not in {
            "LOW", "MEDIUM", "HIGH", "CRITICAL",
        }:
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ReadingError("Unknown task or invalid advisory profile") from exc
    selected = list(CORE)
    if provider != "none":
        selected.append(PROVIDERS[provider])
    unresolved = not paths
    for path in paths:
        scope = _path_scope(path)
        if scope is None:
            unresolved = True
        else:
            selected.extend(scope)
    if unresolved or risk in {"HIGH", "CRITICAL"}:
        selected.extend(SPECIALIZED)
    documents = [
        profile_doc if path == PROFILE else _document(root, sha, path)[0]
        for path in dict.fromkeys(selected)
    ]
    total = sum(doc.characters for doc in documents)
    current = _git(root, "rev-parse", "--verify", "HEAD").strip() == sha.encode()
    return {
        "commit": sha, "task": task, "advisory_risk": risk, "provider": provider,
        "head_matches": current, "scope_resolved": not unresolved,
        "documents": [asdict(doc) for doc in documents],
        "selected_document_characters": total,
        "selected_document_utf8_bytes": sum(doc.utf8_bytes for doc in documents),
        "measurement_kind": "STATIC_SELECTED_DOCUMENTS_NOT_TRANSMITTED_PROMPT",
        "mutation_authorized": False, "runtime_preflight": "NOT_RUN",
        "provider_tokens": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--provider", choices=("none", *PROVIDERS), default="none")
    args = parser.parse_args()
    try:
        report = inventory(ROOT, args.sha, args.task, tuple(args.path), args.provider)
    except ReadingError as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["head_matches"] and report["scope_resolved"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
