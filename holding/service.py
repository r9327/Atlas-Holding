"""Headless Atlas Holding host, independent from the graphical Control Center.

A trusted agent adapter is mandatory. In particular, the service never treats
lack of an agent as a successful (or even attempted) code-writing operation.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import signal
import threading
import time
from typing import Callable, Protocol, TYPE_CHECKING

from .autonomy import Mission
from .engine import HoldingEngine, Tick
from .git_worktree import GitWorktrees
from .recovery import RecoveryCoordinator, RecoveryOutcome
from .resource_guard import ResourceGuard
from .daemon_lease import LeaseError
from .state_store import StoreError
from .worker_router import OperationWorkerRouter

if TYPE_CHECKING:
    from .project_registry import ProjectRegistry, ProjectScope


class AgentUnavailable(RuntimeError):
    """No healthy, trusted coding adapter is installed."""


class TrustedWorker(Protocol):
    def ready(self) -> bool: ...
    def __call__(self, mission: Mission) -> str: ...


@dataclass(frozen=True)
class ServiceSettings:
    database: Path
    idle_seconds: float = 2.0
    project_scope: ProjectScope | None = None

    @classmethod
    def for_project(cls, registry: ProjectRegistry, name: str, *, expected_digest: str,
                    idle_seconds: float = 2.0) -> ServiceSettings:
        scope = registry.open_scope(name, expected_digest=expected_digest)
        return cls(scope.database, idle_seconds, scope)

    def __post_init__(self):
        if not self.database.is_absolute():
            raise ValueError("The service database path must be absolute")
        if self.project_scope is not None:
            self.project_scope.verify()
            if self.database != self.project_scope.database:
                raise ValueError("Service requires a matching project scope")
        if not 0.05 <= self.idle_seconds <= 3600:
            raise ValueError("The polling interval must be between 0.05 and 3600 seconds")


def default_database() -> Path:
    """Persist outside executable/install folders for normal Windows upgrades."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state"))
    return (base / "AtlasHolding" / "holding.sqlite").resolve()


class HoldingService:
    """Own one daemon lease and honor persistent UI control operations.

    The adapter is instantiated by a trusted bootstrap, never from a roadmap,
    environment-provided Python expression, or arbitrary LLM shell command.
    """

    def __init__(self, settings: ServiceSettings, worker: TrustedWorker,
                 *, online: Callable[[], bool], recovery_git: GitWorktrees | None = None):
        if not callable(worker) or not callable(getattr(worker, "ready", None)):
            raise AgentUnavailable("A trusted worker with a health check is mandatory")
        if settings.project_scope is not None:
            if settings.project_scope.profile.kind == "git" and (
                    recovery_git is None or recovery_git.project_scope != settings.project_scope):
                raise AgentUnavailable("Scoped service requires a matching Git adapter")
            if settings.project_scope.profile.kind == "local" and recovery_git is not None:
                raise AgentUnavailable("Local service cannot enroll a Git adapter")
        self.settings = settings
        self.worker = worker
        self.engine = (HoldingEngine(settings.database, worker, online=online)
                       if settings.project_scope is None else
                       HoldingEngine(settings.database, worker, online=online,
                                     _project_scope=settings.project_scope))
        self._stop = threading.Event()
        self._started = False
        self._recovery_git = recovery_git
        self.resource_guard = ResourceGuard(settings.database.parent)
        self.last_recovery: tuple[RecoveryOutcome, ...] = ()
        self._recovery_seen: dict[str, int] = {}
        self._qa_repair = None
        self._git = recovery_git
        self._github_health = None
        self._dashboard_ipc = None
        self._dashboard_session = None
        self._mcp_supervisor = None
        self._mcp_last_refresh = 0.0
        self._mcp_blocked = False
        self.last_mcp_error: str | None = None

    @classmethod
    def from_local_services(cls, settings: ServiceSettings) -> HoldingService:
        """Enroll the fixed offline service adapter, with no model or network."""
        if settings.project_scope is None or settings.project_scope.profile.kind != "local":
            raise AgentUnavailable("Explicit local project required")
        from .local_service import LocalDocumentWorker

        class _Unbound:
            def ready(self):
                return False
            def __call__(self, mission):
                raise AgentUnavailable("Worker not bound")

        service = cls(settings, _Unbound(), online=lambda: False)
        worker = LocalDocumentWorker(
            service.engine.store, service.engine.lease,
            should_stop=lambda: service._stop.is_set() or not service.resource_guard.check().safe)
        router = OperationWorkerRouter({"document_import": worker})
        service.worker = service.engine.worker = router
        service.engine.supported_operations = frozenset({"document_import"})
        return service

    @classmethod
    def from_local_agent(cls, settings: ServiceSettings, *, program,
                         git: GitWorktrees, health_directory: Path,
                         online: Callable[[], bool], github_pr_observer=None,
                         model_routing=None, observe_model=None) -> "HoldingService":
        """Trusted setup only: bind the fixed local binary to leased Git writes.

        The user-onboarded config must choose the binary and repository. A
        roadmap must never choose a process, arguments, or executable path.
        """
        if git.project_scope != settings.project_scope:
            raise AgentUnavailable("Git adapter and service settings belong to different projects")
        if settings.project_scope is not None and health_directory.resolve() != settings.project_scope.root:
            raise AgentUnavailable("Scoped health directory must be the project root")
        from .executor import AuthorizedGit
        from .process_agent import LocalProcessAgent
        from .code_worker import LocalCodeWorker

        class _Unbound:
            def ready(self) -> bool:
                return False
            def __call__(self, mission: Mission) -> str:
                raise AgentUnavailable('Worker not bound')

        service = cls(settings, _Unbound(), online=online, recovery_git=git)
        authenticated_git = AuthorizedGit(service.engine.store, git, service.engine.lease)
        last_fence_check = [0.0]
        last_resource_check = [0.0]
        def should_stop_agent() -> bool:
            if service._stop.is_set() or service.engine.store.background_suspended():
                return True
            # Health probes run before acquiring the daemon lease. Once
            # started, revoke execution quickly if another daemon takes over.
            now = time.monotonic()
            if service._started and now - last_fence_check[0] >= 1.0:
                last_fence_check[0] = now
                try:
                    service.engine.lease.assert_owned()
                except LeaseError:
                    return True
            # Resource pressure may appear AFTER the initial dispatch check.
            # Poll at most once per second; never sample disk/RAM every 25 ms.
            if service._started and now - last_resource_check[0] >= 1.0:
                last_resource_check[0] = now
                if not service.resource_guard.check().safe:
                    return True
            return False

        try:
            routing_args = ({} if model_routing is None and observe_model is None else
                            {"model_routing": model_routing, "observe_model": observe_model})
            adapter = LocalProcessAgent(program, should_stop=should_stop_agent, **routing_args)
        except BaseException:
            service.close()
            raise
        worker = LocalCodeWorker(authenticated_git, adapter,
                                 health_directory=health_directory,
                                 github_pr_observer=github_pr_observer)
        router = OperationWorkerRouter({'code': worker})
        service.worker = router
        service.engine.worker = router
        # The currently implemented local adapter edits code only. Other
        # roadmap operations await separately authenticated role adapters.
        service.engine.supported_operations = frozenset({'code'})
        from .qa_repair import QaRepairCoordinator
        service._qa_repair = QaRepairCoordinator(
            service.engine.store, git, service.engine.lease)
        return service

    def enable_local_mcp(self, *, interpreter_pin, package_root: Path,
                         response_timeout: float = 3.0,
                         package_pin=None) -> None:
        """Explicit trusted installer hook. Never accepted from a roadmap."""
        if self.settings.project_scope is not None:
            raise RuntimeError("Scoped MCP supervision requires project-specific enrollment")
        if self._started or self._mcp_supervisor is not None:
            raise RuntimeError("MCP supervisor must be enrolled before daemon start")
        from .mcp_local_inventory import PinnedLocalPlugin
        from .mcp_supervisor import InternalMcpSupervisor
        if type(interpreter_pin) is not PinnedLocalPlugin:
            raise ValueError("MCP interpreter requires an enrolled immutable binary pin")
        self._mcp_supervisor = InternalMcpSupervisor(
            database=self.settings.database,
            interpreter_pin=interpreter_pin, package_root=package_root,
            response_timeout=response_timeout, package_pin=package_pin,
        )

    def _refresh_local_mcp(self, *, allowed: bool, resources_safe: bool) -> None:
        """Bounded optional observation, never a work authorization grant."""
        supervisor = self._mcp_supervisor
        if supervisor is None:
            return
        when = time.monotonic()
        if not allowed or not resources_safe:
            # A paused daemon must not write SQLite 20 times/sec. Record one
            # durable CLOSED transition; STOP and pressure remain fail-closed.
            if self._mcp_blocked:
                return
            self._mcp_blocked = True
            self._mcp_last_refresh = 0.0
        else:
            self._mcp_blocked = False
            if 0 < self._mcp_last_refresh and when - self._mcp_last_refresh < 15:
                return  # Hub observation refreshed before 30s expiry.
            self._mcp_last_refresh = when
        try:
            supervisor.step(
                background_allowed=allowed, resources_safe=resources_safe,
                now_epoch=int(time.time()),
            )
            self.last_mcp_error = None
        except Exception:
            self.last_mcp_error = "Local MCP supervisor unavailable"
            # A failed optional MCP recorder cannot run in parallel to an
            # unverified daemon state. Stop the child, retain code worker.
            try:
                supervisor.close(now_epoch=int(time.time()))
            except Exception:
                pass
            self._mcp_supervisor = None

    def enable_git_push(
        self, *, expected_account_id: str, expected_policy_sha: str,
        control_factory=None, health_probe=None,
    ) -> None:
        """Trusted bootstrap hook; never callable from roadmap/model content."""
        if self.settings.project_scope is not None:
            raise RuntimeError("Scoped external Git mutations require project-specific authorization")
        if self._started or self._git is None:
            raise RuntimeError("Git push role must be configured before service start")
        from .sync_worker import GitPushMissionWorker

        if not isinstance(self.worker, OperationWorkerRouter):
            raise RuntimeError("Service worker router is unavailable")
        adapter = GitPushMissionWorker(
            self.engine.store, self._git, self.engine.lease,
            expected_account_id=expected_account_id,
            expected_policy_sha=expected_policy_sha,
            control_factory=control_factory)
        self.worker.add('push', adapter)
        self.engine.supported_operations = frozenset({'code', 'push'})
        if health_probe is not None:
            from .github_health import GitHubHealthMonitor
            self._github_health = GitHubHealthMonitor(
                self.engine.store, self.engine.lease, health_probe,
                expected_account_id=expected_account_id)
            self.engine.online = self._github_health.online

    def _demand_routing(self) -> bool:
        return (self.settings.project_scope is not None
                and isinstance(self.worker, OperationWorkerRouter))

    def _available_operations(self) -> frozenset[str] | None:
        if self._demand_routing():
            return self.worker.available_operations(demand=self.engine.store.worker_demand())
        provider = getattr(self.worker, 'available_operations', None)
        if not callable(provider):
            return self.engine.supported_operations
        return provider()

    def _worker_ready(self, available: frozenset[str] | None) -> bool:
        if callable(getattr(self.worker, 'available_operations', None)):
            return bool(available)
        return self.worker.ready()

    def _recovery_generations(self) -> dict[str, int]:
        """A quarantined task is inspected once per interruption/operator request."""
        if self._recovery_git is None:
            return {}
        rows = self.engine.store.db.execute("""
            SELECT m.id, COALESCE(MAX(e.seq), 0) AS generation
            FROM missions m
            LEFT JOIN events e ON e.mission_id=m.id
              AND e.event IN ('RUNNING_TO_RECOVERY_REQUIRED',
                              'RECOVERY_SCAN_REQUESTED')
            WHERE m.state='RECOVERY_REQUIRED' AND m.repo=?
            GROUP BY m.id
        """, (self._recovery_git.repository,))
        return {row['id']: int(row['generation']) for row in rows}

    def _recover_new_interruptions(self) -> None:
        current = self._recovery_generations()
        self._recovery_seen = {
            mission_id: gen for mission_id, gen in self._recovery_seen.items()
            if mission_id in current
        }
        if any(self._recovery_seen.get(mid) != gen for mid, gen in current.items()):
            self.last_recovery = RecoveryCoordinator(
                self.engine.store, self._recovery_git, self.engine.lease
            ).recover_all()
            self._recovery_seen.update(current)
            # Missions recovered to READY or QA_PENDING must not remain cached.
            active = self._recovery_generations()
            self._recovery_seen = {
                mid: gen for mid, gen in self._recovery_seen.items() if mid in active
            }

    def start(self) -> tuple[str, ...]:
        if self._started:
            raise RuntimeError("Service has already started")
        # Persisted Pause/STOP must survive reboot without launching even
        # a health subprocess. The supervisor may boot suspended so its
        # Control Center can later issue Resume without requiring model access.
        suspended = self.engine.store.background_suspended()
        # Scoped supervisors can remain available with no healthy model:
        # only a claimed, authorized mission requires that role.
        if not suspended and not self._demand_routing():
            available = self._available_operations()
            if (available is not None and not available
                    or not self._worker_ready(available)):
                raise AgentUnavailable("Coding agent unavailable; refusing to claim tasks")
        quarantined = self.engine.start()
        self._started = True
        # Onboarding provides the exact canonical Git checkout; without it,
        # recovery remains quarantined rather than making assumptions.
        if self._recovery_git is not None and not suspended:
            self.last_recovery = RecoveryCoordinator(
                self.engine.store, self._recovery_git, self.engine.lease
            ).recover_all()
            self._recovery_seen = self._recovery_generations()
        elif suspended:
            # Keep interrupted jobs quarantined until the operator resumes.
            # The first healthy run tick will inspect them, not blindly replay.
            self.last_recovery = ()
            self._recovery_seen = {}
        return quarantined

    def enable_dashboard_ipc(self, *, secret: bytes, engine_id: str,
                             control_secret: bytes | None = None) -> int:
        """Trusted host only: expose sanitised state, never engine commands.

        The installation supervisor owns and provisions the secret. It MUST
        enforce native Windows ACLs before passing a key to this method.
        """
        if self.engine.store.local_resource is not None:
            raise RuntimeError("Local artifact evidence dashboard contract is not yet available")
        if not self._started or self._dashboard_ipc is not None:
            raise RuntimeError("Dashboard may be enabled once after service start")
        from .dashboard_ipc import DashboardIpcServer
        scope_args = ({"project_scope": self.settings.project_scope}
                      if self.settings.project_scope is not None else {})
        server = DashboardIpcServer.for_database(
            self.settings.database, secret=secret, engine_id=engine_id,
            control_secret=control_secret, **scope_args,
        )
        try:
            server.start()
        except BaseException:
            server.close()
            raise
        self._dashboard_ipc = server
        return server.port

    def disable_dashboard_ipc(self) -> None:
        """Close the dashboard listener; never touch work or durable STOP."""
        if self._dashboard_ipc is not None:
            self._dashboard_ipc.close()
            self._dashboard_ipc = None

    def launch_dashboard(self, program, *, readonly: bool = False,
                         update_root: Path | None = None) -> int:
        """Trusted UI host startup, independent of daemon work loop."""
        if self._dashboard_session is not None:
            if self._dashboard_session.is_running():
                raise RuntimeError("Dashboard viewer already launched")
            # A user may close the window while the engine keeps running.
            # Retire the old listener and both keys before re-enrollment.
            try:
                self._dashboard_session.close()
            finally:
                self._dashboard_session = None
                self.disable_dashboard_ipc()
        from .dashboard_session import start_dashboard_session
        session = start_dashboard_session(
            self, program, readonly=readonly, update_root=update_root,
        )
        self._dashboard_session = session
        return session.pid

    def request_shutdown(self) -> None:
        """Cooperative shutdown: no DB operations inside a signal handler."""
        self._stop.set()

    def _maintain_queue(self) -> Tick | None:
        """Recover/repair on the owning lease without needing an idle model."""
        try:
            if self._recovery_git is not None:
                self._recover_new_interruptions()
            if self._qa_repair is not None:
                self._qa_repair.requeue_one()
            if self.engine.store.local_resource is not None:
                self.engine.store.recover_local_services(lease_owner=self.engine.lease.owner)
        except (LeaseError, StoreError) as failure:
            if isinstance(failure, StoreError) and str(failure) != "DAEMON_LEASE_LOST":
                raise
            self._refresh_local_mcp(allowed=False, resources_safe=False)
            return Tick("LEASE_LOST", None, "Lease lost during recovery or QA repair")
        return None

    def run(self, *, max_ticks: int | None = None) -> Tick:
        if not self._started:
            raise RuntimeError("Call start() before run()")
        if max_ticks is not None and max_ticks < 1:
            raise ValueError("max_ticks must be >= 1")
        iterations = 0
        while not self._stop.is_set():
            mcp_allowed = False
            mcp_resources_safe = False
            # Do not claim new work without a healthy agent. The daemon keeps its
            # lease and may resume once the adapter passes its real health check.
            # Persistent STOP is never delayed by resource pressure or a dead model.
            if self.engine._stop_requested():
                result = Tick("STOPPED", None, "Stop requested")
            elif self.engine.store.background_suspended():
                # Do not probe a paused, stopped or migration-pending project.
                result = Tick("WAIT", None, "Holding paused or migration pending")
            else:
                if self._github_health is not None:
                    try:
                        self._github_health.refresh()
                    except (LeaseError, StoreError) as failure:
                        if (isinstance(failure, StoreError)
                                and str(failure) != 'DAEMON_LEASE_LOST'):
                            raise
                        self._refresh_local_mcp(
                            allowed=False, resources_safe=False)
                        return Tick(
                            'LEASE_LOST', None,
                            'Lease lost during GitHub health probe')
                resources = self.resource_guard.check()
                mcp_resources_safe = resources.safe
                if not resources.safe:
                    result = Tick("RESOURCE_PRESSURE", None, resources.reason)
                else:
                    demand_routing = self._demand_routing()
                    if demand_routing:
                        maintenance = self._maintain_queue()
                        if maintenance is not None:
                            return maintenance
                    available = self._available_operations()
                    if available is not None:
                        self.engine.supported_operations = available
                    if demand_routing or ((available is None or available)
                                          and self._worker_ready(available)):
                        if not demand_routing:
                            maintenance = self._maintain_queue()
                            if maintenance is not None:
                                return maintenance
                        result = self.engine.tick()
                    else:
                        result = Tick("AGENT_UNAVAILABLE", None,
                                      "No trusted role adapter is ready")
            mcp_allowed = (
                mcp_resources_safe
                and not self.engine.store.background_suspended()
                and result.action not in {
                    "STOPPED", "LEASE_LOST", "RESOURCE_PRESSURE", "AGENT_UNAVAILABLE"
                }
            )
            self._refresh_local_mcp(
                allowed=mcp_allowed, resources_safe=mcp_resources_safe,
            )
            iterations += 1
            if result.action in {"STOPPED", "LEASE_LOST"}:
                return result
            if max_ticks is not None and iterations >= max_ticks:
                return result
            # COMPLETE is an idle queue, NOT permission to exit forever. The
            # Control Center may import new roadmap missions while we are idle.
            if result.action != "QA_PENDING":
                self._stop.wait(self.settings.idle_seconds)
        # Shutdown persists a STOP command for a deterministic next boot.
        self.engine.stop()
        self._refresh_local_mcp(allowed=False, resources_safe=False)
        return Tick("STOPPED", None, "Shutdown requested")

    def close(self) -> None:
        # Viewer teardown can fail independently of the coding engine.
        # Always close the IPC and release the durable writer lease, even
        # when a GUI process refuses to terminate.
        try:
            if self._dashboard_session is not None:
                self._dashboard_session.close()
        finally:
            self._dashboard_session = None
            try:
                self.disable_dashboard_ipc()
            finally:
                try:
                    if self._mcp_supervisor is not None:
                        try:
                            self._mcp_supervisor.close(now_epoch=int(time.time()))
                        finally:
                            self._mcp_supervisor = None
                finally:
                    try:
                        self.engine.close()
                    finally:
                        self._started = False

    def __enter__(self) -> "HoldingService":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


@dataclass(frozen=True)
class ProjectTick:
    project_name: str
    project_digest: str
    outcome: Tick


class ProjectServicePool:
    """Fair host-side multiplexing of existing scoped service loops.

    No shared mission DB, grants, worker or second engine. One synchronous
    tick per project in rotation; local priorities remain the engine's job.
    The host owns pacing and must close the pool on shutdown.
    """

    def __init__(self, services: tuple[HoldingService, ...]):
        if (type(services) is not tuple or not 1 <= len(services) <= 16
                or any(not isinstance(service, HoldingService) or service._started
                       or service.settings.project_scope is None for service in services)):
            raise ValueError("Pool requires 1..16 distinct unstarted scoped services")
        scopes = tuple(service.settings.project_scope for service in services)
        if (len({scope.digest for scope in scopes}) != len(scopes)
                or len({scope.root.parent for scope in scopes}) != 1):
            raise ValueError("Pool must use one registry with unique project identities")
        for scope in scopes:
            scope.verify()
        self._services = services
        self._cursor = 0
        self._blocked: dict[int, Tick] = {}
        self._closed: set[int] = set()
        self._lock = threading.Lock()
        self._stopped = False

    def tick(self) -> ProjectTick:
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("Project pool already dispatching")
        try:
            if self._stopped:
                raise RuntimeError("Project pool is closed")
            index = self._cursor
            self._cursor = (index + 1) % len(self._services)
            service = self._services[index]
            scope = service.settings.project_scope
            result = self._blocked.get(index)
            if result is None:
                try:
                    if not service._started:
                        service.start()
                    result = service.run(max_ticks=1)
                    if result.action == "LEASE_LOST":
                        self._blocked[index] = result
                        self._retire(index)
                except LeaseError:
                    # Before startup this is a transient busy writer. Once
                    # started, losing the lease means retirement, not replay.
                    if service._started:
                        result = Tick("LEASE_LOST", None, "Project writer lost")
                        self._blocked[index] = result
                        self._retire(index)
                    else:
                        result = Tick("WAIT_FOR_LEASE", None, "Project writer unavailable")
                except Exception as exc:
                    # Fail closed for this service, retain its durable state.
                    result = Tick("BLOCKED", None, "Project runtime: " + type(exc).__name__)
                    self._blocked[index] = result
                    self._retire(index)
            return ProjectTick(scope.profile.name, scope.digest, self._blocked.get(index, result))
        finally:
            self._lock.release()

    def _retire(self, index: int) -> None:
        if index not in self._closed:
            self._closed.add(index)
            try:
                self._services[index].close()
            except Exception:
                # No new dispatch on a retired service. A failed teardown
                # is visible instead of masking the first runtime failure.
                self._blocked[index] = Tick("BLOCKED", None, "Project runtime teardown failed")

    def close(self) -> None:
        with self._lock:
            self._stopped = True
            for index in range(len(self._services)):
                self._retire(index)

    def __enter__(self) -> ProjectServicePool:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


@contextmanager
def termination_signals(service: HoldingService):
    """SIGINT/SIGTERM on main thread; restore previous handlers on exit."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    old_handlers = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            old_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, lambda _signum, _frame: service.request_shutdown())
        yield
    finally:
        for sig, previous in old_handlers.items():
            signal.signal(sig, previous)
