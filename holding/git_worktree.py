"""Fail-closed Git worktree controller. No arbitrary shell/LLM commands."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

_REPO = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')
_SHA = re.compile(r'^[0-9a-f]{40}$')
_PROTECTED = frozenset({'main', 'master'})


class GitSafetyError(RuntimeError):
    pass


def validate_contract_paths(paths: tuple[str, ...]) -> None:
    """Validate trusted scope before any Git read or model dispatch."""
    if type(paths) is not tuple or not 1 <= len(paths) <= 32:
        raise GitSafetyError('Explicit contract paths required')
    private = ('secret', 'token', 'credential', 'password', 'private',
               'apikey', 'api_key', '.env', '.pem', '.key', '.p12',
               'id_rsa', 'id_ed25519')
    for path in paths:
        if (not isinstance(path, str) or not 1 <= len(path) <= 240
                or not re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*', path)
                or any(part.casefold() in ('', '.', '..', '.git') or part.startswith('-')
                       or any(word in part.casefold() for word in private)
                       for part in path.split('/'))
                or Path(path).suffix.casefold() not in
                {'.md', '.json', '.txt', '.toml', '.yaml', '.yml'}):
            raise GitSafetyError('Unsafe explicit contract path')
    if len(set(path.casefold() for path in paths)) != len(paths):
        raise GitSafetyError('Duplicate contract paths')


@dataclass(frozen=True)
class Worktree:
    path: Path
    branch: str
    base_sha: str


class GitWorktrees:
    def __init__(self, canonical_root: str | Path, workspace: str | Path,
                 repository: str, *, git_executable: str | Path | None = None):
        if not _REPO.fullmatch(repository) or any(part in ('.', '..') for part in repository.split('/')):
            raise GitSafetyError('Expected explicit owner/repo')
        self.root = Path(canonical_root).resolve(strict=True)
        self.workspace = Path(workspace).resolve()
        self.repository = repository
        # Freeze the executable path at supervisor initialization: a later
        # untrusted PATH change must never swap Git for an arbitrary program.
        candidate = git_executable if git_executable is not None else shutil.which('git')
        if not candidate:
            raise GitSafetyError('Trusted Git executable is not installed')
        executable = Path(candidate)
        if not executable.is_absolute():
            raise GitSafetyError('Git executable path must be absolute')
        try:
            resolved = executable.resolve(strict=True)
        except OSError as exc:
            raise GitSafetyError('Trusted Git executable cannot be resolved') from exc
        if not resolved.is_file():
            raise GitSafetyError('Trusted Git executable must be a regular file')
        self.git_executable = resolved
        if self.root == self.workspace or self.root in self.workspace.parents or self.workspace in self.root.parents:
            raise GitSafetyError('Workspace must be isolated from the canonical checkout')

    def _git(self, *args: str, cwd: Path | None = None, timeout: int = 30) -> str:
        return self._git_bytes(*args, cwd=cwd, timeout=timeout).decode(
            'utf-8', errors='surrogateescape').strip()

    def _git_bytes(self, *args: str, cwd: Path | None = None, timeout: int = 30,
                   local_only: bool = False) -> bytes:
        """Fixed Git argv, bounded output and a terminated process tree on failure.

        A subprocess.run(timeout=...) kills only the direct Git process, while
        helpers can survive. This routine owns and closes every descendant.
        """
        import time

        if not args or not 1 <= timeout <= 300:
            raise GitSafetyError('Git operation must have bounded arguments and timeout')
        environment = {key: value for key, value in os.environ.items()
                       if not key.upper().startswith('GIT_')}
        environment.update(GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1',
                           GIT_PAGER='cat', GIT_OPTIONAL_LOCKS='0',
                           GIT_LFS_SKIP_SMUDGE='1')
        environment.pop('GIT_CONFIG_COUNT', None)
        if local_only:
            environment.update(GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='')
        output_cap, error_cap = 4 * 1024 * 1024, 256 * 1024
        process = job = None
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            try:
                if os.name == 'nt':
                    from .windows_job import WindowsJob, CREATE_SUSPENDED
                    job = WindowsJob()
                started = time.monotonic()
                process = subprocess.Popen(
                    [str(self.git_executable), '-C', str(cwd or self.root), *args],
                    stdout=output, stderr=errors, stdin=subprocess.DEVNULL,
                    env=environment, shell=False,
                    start_new_session=(os.name != 'nt'),
                    creationflags=((getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
                                    | CREATE_SUSPENDED) if os.name == 'nt' else 0))
                if job is not None:
                    # Even fast Git commands must be contained BEFORE they
                    # execute. A running git.exe can exit before attach().
                    job.attach_suspended(process)
                while process.poll() is None:
                    if time.monotonic() - started >= timeout:
                        raise GitSafetyError('Git timed out')
                    if (os.fstat(output.fileno()).st_size > output_cap or
                            os.fstat(errors.fileno()).st_size > error_cap):
                        raise GitSafetyError('Git output exceeded configured limit')
                    time.sleep(0.05)
                if (os.fstat(output.fileno()).st_size > output_cap or
                        os.fstat(errors.fileno()).st_size > error_cap):
                    raise GitSafetyError('Git output exceeded configured limit')
                output.seek(0)
                stdout = output.read(output_cap + 1)
                errors.seek(0)
                error = errors.read(error_cap).decode(
                    'utf-8', errors='replace')[-300:]
                if process.returncode:
                    raise GitSafetyError(f'Git {args[0]} failed: {error}')
                return stdout
            except (OSError, subprocess.SubprocessError) as exc:
                raise GitSafetyError('Git unavailable or failed to start') from exc
            finally:
                if job is not None:
                    # Kill descendants even if the parent exited successfully.
                    try:
                        job.terminate()
                    except Exception:
                        if process is not None:
                            from .process_agent import LocalProcessAgent
                            LocalProcessAgent._stop_tree(process)
                    finally:
                        job.close()
                        # A failed AssignProcessToJobObject leaves an unassigned
                        # suspended Git child outside the Job. Never leak it.
                        if process is not None and process.poll() is None:
                            from .process_agent import LocalProcessAgent
                            LocalProcessAgent._stop_tree(process)
                elif process is not None:
                    if os.name != 'nt':
                        import signal
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    if process.poll() is None:
                        from .process_agent import LocalProcessAgent
                        LocalProcessAgent._stop_tree(process)

    def inspect_canonical(self) -> None:
        root = Path(self._git('rev-parse', '--show-toplevel')).resolve(strict=True)
        if root != self.root:
            raise GitSafetyError('Canonical root mismatch')
        remote = self._git('remote', 'get-url', 'origin')
        expected = self.repository.lower()
        matches = {f'https://github.com/{expected}', f'https://github.com/{expected}.git',
                   f'git@github.com:{expected}.git', f'ssh://git@github.com/{expected}.git'}
        if remote.lower() not in matches:
            raise GitSafetyError('Origin is not the explicitly allowed repository')
        if self._git('status', '--porcelain', '--untracked-files=normal'):
            raise GitSafetyError('Refusing a dirty canonical checkout')

    def _branch(self, mission_id: str) -> str:
        if not _ID.fullmatch(mission_id):
            raise GitSafetyError('Unsafe mission name')
        return f'holding/{mission_id}'

    def create(self, mission_id: str, *, base: str = 'main',
               expected_sha: str | None = None) -> Worktree:
        if base not in _PROTECTED:
            raise GitSafetyError('Base must be an explicitly allowed protected branch')
        self.inspect_canonical()
        branch = self._branch(mission_id)
        dest = self.workspace / mission_id
        if dest.exists() or dest.is_symlink() or self._git('branch', '--list', branch):
            raise GitSafetyError('Existing worktree or branch: recovery required')
        sha = self._git('rev-parse', '--verify', f'refs/heads/{base}^{{commit}}').lower()
        if not _SHA.fullmatch(sha):
            raise GitSafetyError('Invalid starting commit')
        if expected_sha is not None and sha != expected_sha:
            raise GitSafetyError('Base moved after contract preflight')
        self.workspace.mkdir(parents=True, exist_ok=True)
        if self.workspace.is_symlink() or dest.parent.resolve() != self.workspace.resolve():
            raise GitSafetyError('Unsafe workspace path')
        # Real Atlas contains thousands of files; a bounded 30s lightweight
        # Git deadline is not appropriate for the one-time full worktree add.
        # Keep Windows Job containment and output limits, but allow up to 180s.
        self._git('worktree','add','-b',branch,str(dest),sha,timeout=180)
        self.inspect(mission_id)
        return Worktree(dest, branch, sha)

    def inspect(self, mission_id: str) -> Worktree:
        branch = self._branch(mission_id)
        dest = self.workspace / mission_id
        if dest.is_symlink() or not dest.is_dir() or dest.resolve() != dest:
            raise GitSafetyError('Worktree missing or unsafe')
        if Path(self._git('rev-parse','--show-toplevel',cwd=dest)).resolve() != dest:
            raise GitSafetyError('Unexpected Git worktree')
        if self._git('branch','--show-current',cwd=dest) != branch:
            raise GitSafetyError('Wrong branch')
        common = Path(self._git('rev-parse','--path-format=absolute','--git-common-dir',cwd=dest)).resolve()
        expected_common = Path(self._git('rev-parse','--path-format=absolute','--git-common-dir')).resolve()
        if common != expected_common:
            raise GitSafetyError('Foreign worktree is not linked to canonical repo')
        ref = self._git('rev-parse','--verify','HEAD',cwd=dest).lower()
        if not _SHA.fullmatch(ref):
            raise GitSafetyError('Invalid worktree HEAD')
        return Worktree(dest, branch, ref)

    def read_contract_context(self, mission_id: str, expected_sha: str,
                              paths: tuple[str, ...]) -> dict:
        """Retrieve explicitly selected project contracts, never choose their scope.

        The trusted project/profile/Doctor owner supplies the full applicable
        paths. This method only binds their exact Git bytes to the mission tree.
        Missing, nonregular, oversized or non-UTF-8 documents block retrieval.
        """
        if not isinstance(expected_sha, str) or not _SHA.fullmatch(expected_sha):
            raise GitSafetyError('Exact candidate SHA required')
        validate_contract_paths(paths)
        work = self.inspect(mission_id)
        if (work.base_sha != expected_sha
                or self._git('status', '--porcelain', cwd=work.path)):
            raise GitSafetyError('Contract retrieval requires a clean exact worktree')
        context = self._contract_context(work.path, expected_sha, paths)
        if (self.inspect(mission_id) != work
                or self._git('status', '--porcelain', cwd=work.path)):
            raise GitSafetyError('Worktree changed during contract retrieval')
        return context

    def read_starting_contract_context(self, expected_sha: str,
                                       paths: tuple[str, ...]) -> dict:
        """Check exact starting rules in the canonical repository before creating a worktree."""
        if not isinstance(expected_sha, str) or not _SHA.fullmatch(expected_sha):
            raise GitSafetyError('Exact candidate SHA required')
        validate_contract_paths(paths)
        return self._contract_context(self.root, expected_sha, paths)

    def _contract_context(self, root: Path, expected_sha: str,
                          paths: tuple[str, ...]) -> dict:
        tree = self._git_bytes('--literal-pathspecs', 'ls-tree', '--full-tree', '-z',
                               expected_sha, '--', *paths, cwd=root, local_only=True)
        requested = {path.encode('ascii'): path for path in paths}
        blobs = {}
        for record in tree.split(b'\0'):
            match = re.fullmatch(rb'100(?:644|755) blob ([a-f0-9]{40})\t([^\0]+)', record)
            if match and match[2] in requested:
                path = requested[match[2]]
                if path in blobs:
                    raise GitSafetyError('Duplicate Git contract entry')
                blobs[path] = match[1].decode('ascii')
        if set(blobs) != set(paths):
            raise GitSafetyError('Required regular contract missing')
        # Keep the existing agent request and source-context bounds. The
        # complete serialized request is independently bounded by its owner.
        limit = 64 * 1024
        contents = {}
        total = 0
        documents = []
        for path in paths:
            blob = blobs[path]
            if blob not in contents:
                size_text = self._git_bytes('cat-file', '-s', blob,
                                            cwd=root, local_only=True).strip()
                if not re.fullmatch(rb'[0-9]{1,9}', size_text):
                    raise GitSafetyError('Invalid contract size metadata')
                size = int(size_text)
                if not 0 < size <= limit - total:
                    raise GitSafetyError('Required contracts exceed context budget')
                raw = self._git_bytes('cat-file', 'blob', blob,
                                      cwd=root, local_only=True)
                if (len(raw) != size or hashlib.sha1(
                        f'blob {size}\0'.encode('ascii') + raw,
                        usedforsecurity=False).hexdigest() != blob):
                    raise GitSafetyError('Required contract object mismatch')
                try:
                    text = raw.decode('utf-8')
                except UnicodeError as exc:
                    raise GitSafetyError('Required contract is not UTF-8') from exc
                if not text.strip():
                    raise GitSafetyError('Required contract is empty')
                contents[blob] = (text, hashlib.sha256(raw).hexdigest(), size)
            text, digest, size = contents[blob]
            total += size
            if total > limit:
                raise GitSafetyError('Required contracts exceed context budget')
            documents.append({'path': path, 'git_blob_sha': blob, 'sha256': digest,
                              'utf8_bytes': size, 'content': text})
        return {'repository': self.repository, 'commit': expected_sha,
                'coverage': 'EXPLICIT_PATHS_ONLY', 'documents': documents,
                'utf8_bytes': total, 'mutation_authorized': False}

    def inspect_recovery(self, mission_id: str) -> bool:
        """Only a clean, unchanged worktree is eligible for manual retry.

        Returns false when there is any local work or uncertainty. Does not
        discard changes, delete files, or claim a task has succeeded.
        """
        try:
            tree = self.inspect(mission_id)
            return not bool(self._git('status','--porcelain','--untracked-files=normal',cwd=tree.path))
        except GitSafetyError:
            return False

    def _sync_trusted_atlas_context_index(self, root: Path) -> str | None:
        """Regenerate the canonical index using Git objects, NOT Atlas hooks.

        Only the actual Dof-Atlas repository with its scope map is eligible.
        No model-controlled path, imported target module, shell or hook can
        influence which generated file is permitted.
        """
        if self.repository.casefold() != 'r9327/dof-atlas':
            return None
        from .atlas_context_index import (
            AtlasContextIndexError, INDEX_PATH, render_atlas_context_index,
        )
        source_map = self.root / '.ai/context-map.yaml'
        if not source_map.exists():
            # Older/test repositories without AI Context need no auto-sync.
            return None
        scope_map = root / '.ai/context-map.yaml'
        target = root / INDEX_PATH
        if (source_map.is_symlink() or not source_map.is_file()
                or scope_map.is_symlink() or not scope_map.is_file()
                or target.parent.is_symlink() or target.is_symlink()
                or not target.is_file()
                or not target.resolve(strict=True).is_relative_to(root)
                or target.stat().st_size > 512 * 1024):
            raise GitSafetyError('Invalid canonical Atlas AI Context metadata')
        if self._git('ls-files', '--error-unmatch', '--', INDEX_PATH,
                     cwd=root, timeout=10) != INDEX_PATH:
            raise GitSafetyError('AI Context index is not tracked')
        staged_sha = self._git('write-tree', cwd=root, timeout=20)
        if not _SHA.fullmatch(staged_sha):
            raise GitSafetyError('Invalid staged Git tree before AI Context sync')
        try:
            expected = render_atlas_context_index(
                self._git('ls-tree', staged_sha, cwd=root, timeout=20))
        except AtlasContextIndexError as exc:
            raise GitSafetyError('Invalid Git tree for Atlas context index') from exc
        with target.open('w', encoding='utf-8', newline='\n') as output:
            output.write(expected)
            output.flush()
            os.fsync(output.fileno())
        self._git('add', '--', INDEX_PATH, cwd=root, timeout=20)
        return expected

    def commit(self, mission_id: str, paths: tuple[str, ...], message: str) -> str:
        tree = self.inspect(mission_id)
        if '.ai/context_index.json' in paths:
            raise GitSafetyError('Generated AI Context index is supervisor-owned')
        if not paths or len(message.strip()) < 5 or len(set(paths)) != len(paths):
            raise GitSafetyError('Explicit unique files and meaningful commit message required')
        if self._git('diff', '--cached', '--name-only', '-z', cwd=tree.path):
            raise GitSafetyError('Refusing to commit with pre-staged changes')
        for p in paths:
            norm = Path(p)
            parts = norm.parts
            if (not p or norm.is_absolute() or not parts or
                p != norm.as_posix() or p in ('.', '..') or
                any(x in ('', '.', '..', '.git') for x in parts) or
                parts[0] in {'.github', '.env'} or
                any(x.lower() in {'secrets', 'tokens', 'credentials'} for x in parts) or
                any(ord(c) < 32 or c in '*?[]:' for c in p)):
                raise GitSafetyError('Sensitive, ambiguous or unsafe path')
            location = tree.path / norm
            if location.is_dir() or location.is_symlink() or not location.resolve().is_relative_to(tree.path):
                raise GitSafetyError('Only regular files or tracked deletions are permitted')
            if not location.is_file() and self._git('ls-files', '--error-unmatch', '--', p,
                                                   cwd=tree.path, timeout=10) != p:
                raise GitSafetyError('Untracked deleted path is not allowed')
        self._git('add', '--', *paths, cwd=tree.path)
        staged = self._git('diff', '--cached', '--name-only', '-z', cwd=tree.path)
        actual = {item for item in staged.split('\0') if item}
        if not actual or actual - set(paths):
            raise GitSafetyError('Unexpected staged file (possible pathspec injection)')
        canonical_index = self._sync_trusted_atlas_context_index(tree.path)
        owned_paths = set(paths)
        if canonical_index is not None:
            owned_paths.add('.ai/context_index.json')
            staged_after = self._git('diff', '--cached', '--name-only', '-z',
                                     cwd=tree.path)
            actual_after = {item for item in staged_after.split('\0') if item}
            if not actual_after or actual_after - owned_paths:
                raise GitSafetyError('Unexpected file staged with Atlas context index')
        self._git('diff', '--cached', '--check', cwd=tree.path)
        # --only restricts the commit to the exact chosen paths even if the
        # index were modified after the safety check by another process.
        # Never run a repository/user-provided pre-commit hook or a global GPG
        # signing command from a generated-code checkout. An ephemeral empty
        # hooks directory is selected through trusted Git CLI config.
        with tempfile.TemporaryDirectory(prefix='atlas-holding-empty-hooks-') as hooks:
            self._git('-c', f'core.hooksPath={hooks}', '-c', 'commit.gpgsign=false',
                      'commit', '--only', '-m', message, '--', *sorted(owned_paths),
                      cwd=tree.path, timeout=120)
        sha = self._git('rev-parse', 'HEAD', cwd=tree.path).lower()
        if not _SHA.fullmatch(sha):
            raise GitSafetyError('Invalid commit')
        committed = {item for item in self._git('diff-tree', '--no-commit-id', '--name-only',
                                                '-r', '-z', 'HEAD', cwd=tree.path).split('\0') if item}
        if not committed or committed - owned_paths:
            raise GitSafetyError('Committed path set was unexpected: quarantine worktree')
        if canonical_index is not None:
            observed = self._git('show', 'HEAD:.ai/context_index.json',
                                 cwd=tree.path, timeout=20)
            if observed != canonical_index.strip():
                raise GitSafetyError('Committed Atlas context index does not match staged tree')
        return sha
