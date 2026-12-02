"""Bounded local agent subprocess protocol. Never accepts a model-authored command.

Protocol v1: send one JSON request on stdin; receive one JSON response on stdout.
The OS-account/ACL sandbox is a deployment prerequisite: a subprocess is NOT a
security boundary against malicious native executables.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from typing import Callable

from .model_selection import ModelRoutingContext, ModelRuntimeObservation
from .windows_job import CREATE_SUSPENDED


HEALTH_TIMEOUT_SECONDS = 15.0
# Only the installed lightweight adapter and its descendants, NOT inference
# hosted by Ollama, share this bounded Windows Job Object during normal coding.
LOCAL_ADAPTER_JOB_LIMIT_BYTES = 256 * 1024 ** 2


class AgentProcessError(RuntimeError):
    pass


class AgentInterrupted(AgentProcessError):
    """Stop or resource preemption, not a coding failure."""


class AgentModelUnavailable(AgentProcessError):
    """A pinned model is no longer qualified; do not burn coding retries."""
    pass


@dataclass(frozen=True)
class AgentProgram:
    executable: Path
    arguments: tuple[str, ...] = ()
    timeout_seconds: float = 120.0
    output_limit: int = 512 * 1024
    pinned_executable_sha256: str | None = None
    pinned_arguments: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        if (not self.executable.is_absolute() or not self.executable.is_file() or
                self.executable.is_symlink()):
            raise ValueError('Agent executable must be a regular absolute path')
        if not 1 <= self.timeout_seconds <= 7200:
            raise ValueError('Agent timeout must be between 1 and 7200 seconds')
        if not 512 <= self.output_limit <= 4 * 1024 * 1024:
            raise ValueError('Agent output limit is invalid')
        if any(not isinstance(a, str) or '\x00' in a or len(a) > 4096 for a in self.arguments):
            raise ValueError('Invalid trusted agent arguments')
        if self.pinned_executable_sha256 is not None:
            if (len(self.pinned_executable_sha256) != 64 or
                    any(ch not in '0123456789abcdef' for ch in self.pinned_executable_sha256)):
                raise ValueError('Invalid agent executable checksum')
            if (len(self.pinned_arguments) != len(self.arguments) or
                    tuple(path for path, _ in self.pinned_arguments) != self.arguments):
                raise ValueError('Every executable argument needs an exact file pin')
        elif self.pinned_arguments:
            raise ValueError('Argument pins require a pinned executable')


class LocalProcessAgent:
    """Run the configured executable; reject command parameters from mission data."""

    def __init__(self, config: AgentProgram, *, should_stop: Callable[[], bool] = lambda: False,
                 model_routing: ModelRoutingContext | None = None,
                 observe_model: Callable[[], ModelRuntimeObservation] | None = None):
        if (model_routing is None) != (observe_model is None):
            raise ValueError("Both trusted model evidence and runtime observation are required")
        if model_routing is not None and (
                type(model_routing) is not ModelRoutingContext or not callable(observe_model)
                or config.pinned_executable_sha256 is None or not config.pinned_arguments):
            raise ValueError("Verified model routing requires a pinned local agent and model config")
        self.config = config
        self.should_stop = should_stop
        self.model_routing = model_routing
        self.observe_model = observe_model
        self.last_model_identity: tuple[str, str] | None = None
        # None = not measured (e.g. non-Windows). Never report it as zero.
        self.last_job_peak_bytes: int | None = None

    def _verify_installed_files(self) -> None:
        if self.config.pinned_executable_sha256 is None:
            return  # In-process test/trusted caller, not installer-configured.
        pins = ((str(self.config.executable), self.config.pinned_executable_sha256),
                *self.config.pinned_arguments)
        for name, expected in pins:
            path = Path(name)
            if (not path.is_absolute() or not path.is_file() or path.is_symlink() or
                    len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected)):
                raise AgentProcessError('Trusted agent file pin is invalid')
            digest = hashlib.sha256()
            try:
                with path.open('rb') as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b''):
                        digest.update(chunk)
            except OSError as exc:
                raise AgentProcessError('Trusted agent file could not be read') from exc
            if not hmac.compare_digest(digest.hexdigest(), expected):
                raise AgentProcessError('Trusted agent file changed after installation')

    def require_qualified_model(self) -> None:
        """Fresh qualification before inference; no model-supplied path or budget."""
        if self.model_routing is None:
            return
        from .ollama_protocol import decode_model_config
        self.last_model_identity = None
        try:
            path, expected = self.config.pinned_arguments[-1]
            model_path = Path(path)
            if not model_path.is_absolute() or model_path.is_symlink() or not model_path.is_file():
                raise AgentModelUnavailable("Pinned model configuration unavailable")
            with model_path.open("rb") as stream:
                raw = stream.read(8193)
            if len(raw) > 8192 or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected):
                raise AgentModelUnavailable("Pinned model configuration changed")
            config = decode_model_config(raw)
            selection = self.model_routing.qualify_pinned(
                role="CODER", model_id=config["model"], model_digest=config["digest"],
                context_tokens=config["num_ctx"], observation=self.observe_model())
            if selection.status != "SELECTED":
                raise AgentModelUnavailable(selection.reason)
            self.last_model_identity = (selection.model_id, selection.model_digest)
        except AgentModelUnavailable:
            raise
        except Exception as exc:
            # Observer failure is availability loss, not an unsuccessful
            # generation or permission to launch an unqualified model.
            raise AgentModelUnavailable("Verified model observation unavailable") from exc

    @staticmethod
    def _stop_tree(proc: subprocess.Popen) -> None:
        if proc.poll() is not None:
            return
        if os.name == 'nt':
            # Best effort only; Windows Job Objects are required for hard isolation.
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=6, check=False)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)

    @staticmethod
    def _reap_after_job_close(proc: subprocess.Popen | None) -> None:
        """Reap the root process after a Windows Job was terminated or closed.

        Closing a kill-on-close Job requests termination of its members, but it
        does not wait for the root ``Popen`` object.  Letting that object reach
        ``__del__`` while Windows is still completing termination emits a
        ResourceWarning and can retain a process handle longer than intended.
        """
        if proc is None:
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            LocalProcessAgent._stop_tree(proc)

    def request(self, action: str, payload: dict, *, cwd: Path) -> dict:
        self.last_job_peak_bytes = None
        if action not in ('health', 'plan_patch'):
            raise AgentProcessError('Unsupported agent action')
        if self.should_stop():
            raise AgentInterrupted('Agent interrupted before adapter dispatch')
        if not cwd.is_absolute() or not cwd.is_dir():
            raise AgentProcessError('Agent worktree must be an existing absolute directory')
        # Revalidate the exact benchmark context and actual installed digest at
        # the dispatch boundary, even when the previous health probe is cached.
        self.require_qualified_model()
        # Verify immediately before each process launch, not just at onboarding.
        self._verify_installed_files()
        request = json.dumps({'protocol': 1, 'action': action, 'payload': payload},
                             separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        if len(request) > 64 * 1024:
            raise AgentProcessError('Agent input too large')
        # A minimum environment. Deliberately no GitHub token, API key, profile
        # secret, or credential helper inherited from the daemon.
        environment = {k: v for k, v in os.environ.items() if k.upper() in {
            'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR',
            'LANG', 'PYTHONUTF8', 'PYTHONIOENCODING',
        }}
        # Environment redaction reduces accidental leakage but does not
        # sandbox a same-user process: Windows ACL isolation is still required.
        environment['GIT_TERMINAL_PROMPT'] = '0'
        environment['PYTHONNOUSERSITE'] = '1'
        environment['NO_PROXY'] = '127.0.0.1,localhost'
        flags = ((getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | CREATE_SUSPENDED)
                 if os.name == 'nt' else 0)
        # A large write to Popen(stdin=PIPE) can block forever if the child
        # never reads stdin: the timeout below has not started yet. Instead,
        # prepare bounded input in a regular temporary file BEFORE launching.
        # Passing its handle also works on Windows (no pipe backpressure).
        with tempfile.TemporaryFile() as input_file, tempfile.TemporaryFile() as stdout:
            input_file.write(request)
            input_file.seek(0)
            proc = None
            job = None
            try:
                if os.name == 'nt':
                    from .windows_job import WindowsJob
                    job = WindowsJob(
                        max_job_memory_bytes=LOCAL_ADAPTER_JOB_LIMIT_BYTES)
                if self.should_stop():
                    raise AgentInterrupted('Controller suspended before adapter launch')
                started = time.monotonic()
                # Inventory/health checks must never use a coding-generation
                # timeout (potentially hours). Health is an inexpensive probe.
                deadline = min(self.config.timeout_seconds, HEALTH_TIMEOUT_SECONDS) if action == 'health' else self.config.timeout_seconds
                proc = subprocess.Popen([str(self.config.executable), *self.config.arguments],
                                        stdin=input_file, stdout=stdout,
                                        stderr=subprocess.DEVNULL, cwd=cwd,
                                        env=environment, shell=False,
                                        start_new_session=(os.name != 'nt'), creationflags=flags)
                if job is not None:
                    job.attach_suspended(proc)
                while proc.poll() is None:
                    if self.should_stop():
                        raise AgentInterrupted('Agent interrupted by controller')
                    if time.monotonic() - started > deadline:
                        raise AgentProcessError('Agent execution timed out')
                    if os.fstat(stdout.fileno()).st_size > self.config.output_limit:
                        raise AgentProcessError('Agent output exceeded limit')
                    time.sleep(0.025)
                if proc.returncode:
                    raise AgentProcessError(f'Agent exited with code {proc.returncode}')
                if os.fstat(stdout.fileno()).st_size > self.config.output_limit:
                    raise AgentProcessError('Agent output exceeded limit')
                stdout.seek(0)
                raw = stdout.read(self.config.output_limit + 1)
                try:
                    response = json.loads(raw)
                except (ValueError, UnicodeDecodeError) as exc:
                    raise AgentProcessError('Invalid agent JSON response') from exc
                if (not isinstance(response, dict) or response.get('protocol') != 1 or
                        response.get('action') != action or response.get('status') != 'ok'):
                    raise AgentProcessError('Agent protocol or status mismatch')
                return response
            except BaseException:
                if job is not None:
                    try:
                        job.terminate()
                    except Exception:
                        pass
                    finally:
                        if proc is not None and proc.poll() is None:
                            self._stop_tree(proc)
                elif proc is not None:
                    self._stop_tree(proc)
                raise
            finally:
                # KILL_ON_JOB_CLOSE terminates any descendants even if the
                # original agent process exited after spawning a helper.
                if job is not None:
                    try:
                        self.last_job_peak_bytes = job.peak_job_memory_bytes()
                    except Exception:
                        # Quota enforcement remains active; lack of telemetry
                        # must never be misreported as a measured zero peak.
                        self.last_job_peak_bytes = None
                    job.close()
                    self._reap_after_job_close(proc)
                elif os.name != 'nt' and proc is not None:
                    # A parent can exit successfully after spawning helpers.
                    # Kill its original POSIX process group on every exit.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
