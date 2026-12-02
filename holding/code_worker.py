"""Make a code patch from a local agent, but keep Git writes in the supervisor.

Agent output is UNTRUSTED DATA, never command lines or proof of passing tests.
The configured executable must be ACL-isolated before production deployment.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from .autonomy import Mission
from dataclasses import asdict
from .executor import AuthorizedGit
from .contract_scope import ContractRoute, select_contract_paths, routes_document, parse_contract_routes
from .existing_code import inspect_existing_code, ExistingCodeError
from .github_pr_inventory import OpenPrInventory
from .github_pr_changed_paths import PrChangedPaths
from .pr_overlap import choose_relevant_pr, compare_pr_paths
from .github_full_evidence import GitHubEvidenceError
from .git_worktree import GitSafetyError
from .process_agent import LocalProcessAgent, AgentProcessError, AgentInterrupted

_SAFE_PATH = re.compile(r'^[A-Za-z0-9_./-]{1,160}$')
_FORBIDDEN_PARTS = {'.git', '.github', '.env', 'secrets', 'tokens', 'credentials'}
# Guardrails are outside model control. The coding role cannot modify
# verification, credentials, permissions, deployment gates or independent tests.
_PROTECTED_TERMS = ('doctor', 'security', 'permission', 'authorization',
                    'authentication', 'credential', 'signature', 'certif',
                    'workflow', 'policy', 'secrets', 'token', 'gate')
_PROTECTED_COMPONENTS = {'tests', 'test', '.github', 'holding', 'ci', 'certification'}
_PROTECTED_RULE_FILES = frozenset({
    'agents.md', 'ai_entrypoint.md', 'zero_trust_rules.md',
    'development_guardrails.md', 'agent_operating_contract.md',
    'claude.md', 'copilot-instructions.md', 'ai_context.md', 'graphify.md',
})


def _protected_patch_path(path: Path) -> bool:
    parts = [part.casefold() for part in path.parts]
    return (any(part in _PROTECTED_COMPONENTS or part in _PROTECTED_RULE_FILES
                for part in parts) or
            any(term in part for part in parts for term in _PROTECTED_TERMS) or
            any(part.startswith(('test_', 'ci_')) or part in ('conftest.py', 'tox.ini') for part in parts))



class CodePlanError(RuntimeError):
    pass


class LocalCodeWorker:
    """Call a preinstalled local agent, validate patch files, commit via leased Git."""

    def __init__(self, authorized_git: AuthorizedGit, agent: LocalProcessAgent,
                 *, health_directory: Path, github_pr_observer=None,
                 required_contract_paths: tuple[str, ...] | None = None,
                 contract_routes: tuple[ContractRoute, ...] = ()):
        if (github_pr_observer is not None
                and not callable(getattr(github_pr_observer, "observe_open_prs", None))):
            raise CodePlanError("Invalid trusted GitHub PR observer")
        if (required_contract_paths is not None
                and (type(required_contract_paths) is not tuple
                     or not required_contract_paths
                     or any(not isinstance(path, str) for path in required_contract_paths))):
            raise CodePlanError('Trusted explicit contract scope required')
        # The trusted project owner selects these paths; mission/model data
        # never supplies them. None is the legacy, unqualified context path.
        try:
            if type(contract_routes) is not tuple or any(type(r) is not ContractRoute
                                                         for r in contract_routes):
                raise GitSafetyError('Expected immutable trusted contract routes')
            if contract_routes:
                if required_contract_paths is None:
                    raise GitSafetyError('Trusted contract routes require baseline rules')
                if len({r.mission_id for r in contract_routes}) != len(contract_routes):
                    raise GitSafetyError('Duplicate contract route')
                contract_routes = parse_contract_routes(routes_document(contract_routes),
                                                        required_contract_paths)
        except (GitSafetyError, TypeError) as exc:
            raise CodePlanError('Invalid trusted project contract routing') from exc
        self.contract_routes = contract_routes
        self.required_contract_paths = required_contract_paths
        self.github_pr_observer = github_pr_observer
        self.git = authorized_git
        self.agent = agent
        self.health_directory = health_directory.resolve(strict=True)
        if not self.health_directory.is_dir() or self.health_directory.is_symlink():
            raise CodePlanError('Health-check directory must be a regular directory')
        self._last_health: tuple[float, bool] | None = None

    def ready(self) -> bool:
        now = time.monotonic()
        if self._last_health is not None and now-self._last_health[0] < 15:
            return self._last_health[1]
        try:
            health = self.agent.request('health', {}, cwd=self.health_directory)
            ok = (health.get('agent_ready') is True
                  and (self.required_contract_paths is None
                       or health.get('project_contracts_v1') is True))
        except (AgentProcessError, OSError):
            ok = False
        self._last_health = (now, ok)
        return ok

    @staticmethod
    def _files(plan: dict, root: Path) -> list[tuple[str, bytes]]:
        if not isinstance(plan, dict) or set(plan) != {'files', 'commit_message'}:
            raise CodePlanError('Agent patch has unknown or missing fields')
        files, message = plan['files'], plan['commit_message']
        if (not isinstance(files, list) or not 1 <= len(files) <= 12 or
                not isinstance(message, str) or not 5 <= len(message) <= 160 or
                '\n' in message or '\r' in message):
            raise CodePlanError('Invalid patch size or commit message')
        result, used = [], set()
        for change in files:
            if not isinstance(change, dict) or set(change) != {'path', 'content'}:
                raise CodePlanError('Unexpected patch format')
            filename, content = change['path'], change['content']
            if not isinstance(filename, str) or not _SAFE_PATH.fullmatch(filename):
                raise CodePlanError('Unsafe patch filename')
            path = Path(filename)
            if (path.is_absolute() or path.as_posix() != filename or
                    any(part.lower() in _FORBIDDEN_PARTS or part in ('.', '..', '') or
                        part.startswith('.') for part in path.parts)):
                raise CodePlanError('Forbidden patch path')
            if _protected_patch_path(path):
                raise CodePlanError('Agent is not authorized to edit protected test or security paths')
            if filename.lower() in used:
                raise CodePlanError('Duplicate/case-conflicting patch filename')
            used.add(filename.lower())
            if not isinstance(content, str):
                raise CodePlanError('Patch content must be UTF-8 text')
            data = content.encode('utf-8')
            if len(data) > 128 * 1024:
                raise CodePlanError('Patch file exceeds 128 KiB')
            destination = root / path
            if destination.is_symlink() or destination.is_dir():
                raise CodePlanError('Patch must target a normal file')
            for parent in destination.parents:
                if parent == root:
                    break
                if parent.is_symlink() or not parent.resolve().is_relative_to(root):
                    raise CodePlanError('Symlink escape in patch parent')
            if not destination.resolve().is_relative_to(root):
                raise CodePlanError('Patch escapes worktree')
            result.append((filename, data))
        if sum(len(data) for _, data in result) > 256 * 1024:
            raise CodePlanError('Patch exceeds total size limit')
        return result

    @staticmethod
    def _valid_context_metrics(metrics: object) -> bool:
        limits = {
            'prompt_tokens': 10_000_000,
            'server_total_ns': 86_400_000_000_000,
            'server_prompt_ns': 86_400_000_000_000,
            'message_characters': 10_000_000,
            'loopback_request_ns': 86_400_000_000_000,
        }
        optional = {'prompt_tokens', 'server_total_ns', 'server_prompt_ns'}
        return (type(metrics) is dict and set(metrics) == set(limits)
                and all((v is None and k in optional)
                        or (type(v) is int and 0 <= v <= limits[k])
                        for k, v in metrics.items()))

    def _mission_context(self, mission: Mission) -> tuple[tuple[str, ...], str | None]:
        """Recover exact persisted acceptance and global user project direction."""
        table = self.git.store.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='mission_specs'"
        ).fetchone()
        if table is None:
            raise CodePlanError('No imported roadmap specification exists')
        row = self.git.store.db.execute(
            "SELECT spec_json FROM mission_specs WHERE id=?", (mission.id,)
        ).fetchone()
        if row is None:
            raise CodePlanError('Mission lacks immutable roadmap acceptance criteria')
        try:
            spec = json.loads(row['spec_json'])
        except (ValueError, TypeError) as exc:
            raise CodePlanError('Damaged roadmap mission specification') from exc
        if not isinstance(spec, dict):
            raise CodePlanError('Invalid roadmap mission specification')
        criteria = spec.get('acceptance')
        if (spec.get('id') != mission.id or spec.get('operation') != mission.operation or
                not isinstance(criteria, list) or not criteria or
                any(not isinstance(item, str) or not item.strip() for item in criteria)):
            raise CodePlanError('Mission and roadmap specification disagree')
        goal = spec.get('project_goal')
        if goal is not None and (not isinstance(goal, str) or not goal.strip()
                                 or len(goal.encode('utf-8')) > 4096):
            raise CodePlanError('Invalid stored project direction')
        return tuple(criteria), goal

    def __call__(self, mission: Mission) -> str:
        if mission.operation != 'code':
            raise CodePlanError('This worker handles only code missions')
        criteria, project_goal = self._mission_context(mission)
        # Verify BOTH standing grants before spending CPU/VRAM on generation or
        # creating a worktree. A 'code'-only grant is never commit permission.
        self.git._require(mission.id, 'code', 'commit')
        if not self.ready():
            raise AgentProcessError('Agent health check failed')
        # Supervisor, not the model, chooses/reuses the exact worktree.
        contract_context, route = None, None
        if self.required_contract_paths is None:
            worktree = self.git.create(mission.id)
        else:
            try:
                paths, route = select_contract_paths(
                    self.required_contract_paths, self.contract_routes, mission.id)
                worktree, contract_context = self.git.create_with_contracts(mission.id, paths)
            except GitSafetyError as exc:
                raise CodePlanError('Required project context unavailable') from exc
        if self.git.git._git('status', '--porcelain', cwd=worktree.path):
            raise CodePlanError('Worktree must be clean before agent starts')
        request = {'mission_id': mission.id, 'repository': mission.repo,
                   'branch': worktree.branch, 'base_sha': worktree.base_sha,
                   'dependencies': list(mission.dependencies),
                   'acceptance': list(criteria)}
        if project_goal is not None:
            request['project_goal'] = project_goal
        # The exact baseline tree is observed BEFORE model generation. This
        # context is advisory and cannot waive independent QA or skip a task.
        if self.git.git._git('rev-parse', 'HEAD', cwd=worktree.path) != worktree.base_sha:
            raise CodePlanError('Worktree HEAD moved before existing-code discovery')
        if contract_context is not None:
            request['project_contracts'] = contract_context
            request['measure_context'] = True
        if route is not None:
            request['approved_patch_paths'] = list(route.patch_paths)
        def read_git(*args: str) -> str:
            return self.git.git._git(*args, cwd=worktree.path)
        try:
            existing = inspect_existing_code(
                read_git, repository_sha=worktree.base_sha,
                acceptance=criteria,
            )
        except ExistingCodeError as exc:
            raise CodePlanError('Cannot establish exact-SHA existing-code inventory') from exc
        request['existing_code'] = asdict(existing)
        request['github_pr_observation'] = 'NOT_CHECKED'
        if self.github_pr_observer is not None:
            try:
                report = self.github_pr_observer.observe_open_prs(mission.repo)
            except GitHubEvidenceError:
                # No network/credential verification is NOT evidence of no PRs.
                request['github_pr_observation'] = 'UNAVAILABLE'
            else:
                if (not isinstance(report, OpenPrInventory)
                        or report.repository != mission.repo
                        or report.can_certify or report.can_skip_implementation):
                    raise CodePlanError('GitHub PR observation is untrusted')
                request['github_pr_observation'] = 'OBSERVED'
                request['github_open_prs'] = asdict(report)
                request['github_pr_path_status'] = 'NOT_CHECKED'
                selected = choose_relevant_pr(
                    report, acceptance=criteria,
                    candidate_paths=tuple(c.path for c in existing.candidates))
                inspect_paths = getattr(self.github_pr_observer,
                                        'observe_pr_paths', None)
                if selected is not None and callable(inspect_paths):
                    request['github_pr_path_status'] = 'UNAVAILABLE'
                    try:
                        paths = inspect_paths(
                            mission.repo, selected.number, selected.head_sha)
                    except GitHubEvidenceError:
                        pass  # Never misrepresent an offline broker as no overlap.
                    else:
                        if (not isinstance(paths, PrChangedPaths)
                                or paths.repository != mission.repo):
                            raise CodePlanError('Untrusted GitHub PR changed-path evidence')
                        try:
                            comparison = compare_pr_paths(
                                selected, paths,
                                tuple(c.path for c in existing.candidates))
                        except ValueError as exc:
                            raise CodePlanError('PR changed-path head mismatch') from exc
                        request['github_pr_path_status'] = 'OBSERVED'
                        request['github_pr_path_overlap'] = asdict(comparison)
        # A failing independent QA SHA gives the coding agent explicit
        # correction context without passing it credentials, signatures,
        # arbitrary test commands, or a self-certification privilege.
        table = self.git.store.db.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='table' "
            "AND name='qa_repair_attempts'").fetchone()[0]
        if table:
            prior = self.git.store.db.execute(
                "SELECT failed_sha FROM qa_repair_attempts WHERE mission_id=? "
                "ORDER BY rowid DESC LIMIT 1",
                (mission.id,)).fetchone()
            if prior is not None:
                request['previous_failed_candidate_sha'] = prior['failed_sha']
                request['repair_objective'] = (
                    'Previous candidate failed independent QA; identify root '
                    'cause and deliver a new tested correction SHA')
        response = self.agent.request('plan_patch', request, cwd=worktree.path)
        peak_bytes = self.agent.last_job_peak_bytes
        if type(peak_bytes) is int and peak_bytes >= 0:
            # Advisory metrics only. The Ollama inference server, supervisor
            # and GUI are separate processes and are not included here.
            with self.git.store._transaction():
                self.git.store._assert_daemon_fence(self.git.lease.owner)
                self.git.store._event(
                    mission.id, 'CODER_ADAPTER_JOB_PEAK_BYTES', str(peak_bytes))
        # The child is not trusted to edit files directly. Any direct changes
        # are quarantined by the normal worker failure/recovery path.
        if self.git.git._git('status', '--porcelain', cwd=worktree.path):
            raise CodePlanError('Agent modified worktree instead of proposing a patch')
        self.git.git.inspect_canonical()
        if self.git.git.inspect(mission.id) != worktree:
            raise CodePlanError('Worktree identity changed during model generation')
        response_fields = {'protocol', 'action', 'status', 'plan'}
        if self.required_contract_paths is not None:
            response_fields.add('project_contracts_ack')
            context = request['project_contracts']
            expected_ack = {
                'commit': context['commit'],
                'documents': [
                    {'path': doc['path'], 'sha256': doc['sha256']}
                    for doc in context['documents']
                ],
            }
            if response.get('project_contracts_ack') != expected_ack:
                raise CodePlanError('Agent did not acknowledge the exact required project contracts')
        if request.get('measure_context') is True and 'context_metrics' in response:
            response_fields.add('context_metrics')
        if set(response) != response_fields:
            raise CodePlanError('Agent response contains unsupported actions')
        if 'context_metrics' in response:
            metrics = response['context_metrics']
            if self._valid_context_metrics(metrics):
                with self.git.store._transaction():
                    self.git.store._assert_daemon_fence(self.git.lease.owner)
                    self.git.store._event(mission.id, 'CODER_CONTEXT_MEASUREMENT',
                                          json.dumps(metrics, sort_keys=True))
        plan = response['plan']
        files = self._files(plan, worktree.path)
        if route is not None and any(not route.covers(path) for path, _ in files):
            raise CodePlanError('Agent patch leaves the enrolled mission scope')
        if self.required_contract_paths is not None:
            all_paths, _ = select_contract_paths(
                self.required_contract_paths, self.contract_routes, '')
            protected = {path.casefold() for path in all_paths}
            if any(path.casefold() in protected for path, _ in files):
                raise CodePlanError('Agent cannot change required project contracts')
        # The operator may have pressed Pause/STOP while the local model
        # generated its plan. No writes, even temporary files, after that.
        if self.git.store.background_suspended():
            raise AgentInterrupted('Controller suspended before patch application')
        self.git._require(mission.id, 'code', 'commit')
        digest = hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        # Validation finishes before the first write. Failures after writes are
        # quarantined; never reset an uncertain worktree or retry a commit blindly.
        for path, data in files:
            destination = worktree.path / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix='.holding-', dir=destination.parent)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp, destination)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        self.git.lease.assert_owned()
        return self.git.commit(mission.id, tuple(p for p, _ in files),
                               plan['commit_message'], operation_key='patch-' + digest[:32])
