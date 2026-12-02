"""Trusted installed-service entrypoint. No dynamic Python imports from roadmaps.

Install/setup must protect the JSON configuration and execute under the least
privileged OS account. A file hash detects binary changes; it is not a replacement
for Windows ACLs / AppLocker / Authenticode enforcement.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sys

from .dashboard_session import DashboardSessionError, ViewerProgram
from .contract_scope import ContractRoute, parse_contract_routes
from .git_worktree import GitSafetyError, GitWorktrees, validate_contract_paths
from .github_broker_protocol import (
    BrokerFilePin, BrokerGitPushControl, BrokerProcessConfig,
    GitHubBrokerProcessControl,
)
from .github_full_evidence import GitHubEvidenceError
from .process_agent import AgentProgram
from .service import HoldingService, ServiceSettings, termination_signals
from .mcp_local_inventory import PinnedLocalPlugin
from .mcp_package_pin import McpPackagePin, McpPackagePinError
from .embedded_python_stage import EmbeddedPythonRelease, verify_staged_embedded_python


_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ACCOUNT = re.compile(
    r"^github:[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")

def _hash_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


class BootstrapError(RuntimeError):
    pass



def _unique_installation_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate installer field")
        fields[key] = value
    return fields


@dataclass(frozen=True)
class GitHubInstallation:
    account_id: str
    policy_sha: str
    broker: BrokerProcessConfig


@dataclass(frozen=True)
class DashboardInstallation:
    program: ViewerProgram
    readonly: bool


@dataclass(frozen=True)
class McpInstallation:
    interpreter_pin: PinnedLocalPlugin
    response_timeout: float
    package_pin: McpPackagePin | None = None
    package_root: Path | None = None


@dataclass(frozen=True)
class Installation:
    database: Path
    repository: str
    canonical_root: Path
    workspace: Path
    health_directory: Path
    executable: Path
    executable_sha256: str
    arguments: tuple[str, ...]
    argument_sha256: dict[str, str]
    timeout_seconds: float
    github: GitHubInstallation | None = None
    dashboard: "DashboardInstallation | None" = None
    mcp: "McpInstallation | None" = None
    required_contract_paths: tuple[str, ...] | None = None
    contract_routes: tuple[ContractRoute, ...] = ()

    @staticmethod
    def _github_config(info: object) -> GitHubInstallation:
        expected = {
            'account_id', 'policy_sha', 'broker_command',
            'broker_file_sha256', 'broker_spool_root',
            'broker_timeout_seconds',
        }
        if not isinstance(info, dict) or set(info) != expected:
            raise BootstrapError('Invalid GitHub installation config')
        if (not isinstance(info['account_id'], str)
                or not _ACCOUNT.fullmatch(info['account_id'])
                or not isinstance(info['policy_sha'], str)
                or not _SHA.fullmatch(info['policy_sha'])):
            raise BootstrapError('Invalid pinned GitHub identity or policy')
        raw_command = info['broker_command']
        if (not isinstance(raw_command, list) or not 1 <= len(raw_command) <= 32
                or any(not isinstance(item, str) or not item
                       or len(item) > 4096 or '\x00' in item
                       for item in raw_command)):
            raise BootstrapError('Invalid privileged broker command')
        raw_pins = info['broker_file_sha256']
        if (not isinstance(raw_pins, dict) or not 1 <= len(raw_pins) <= 128):
            raise BootstrapError('Invalid privileged broker file pins')
        pins = []
        canonical_paths = {}
        seen_canonical = set()
        for raw_path, digest in raw_pins.items():
            if (not isinstance(raw_path, str) or len(raw_path) > 4096
                    or not isinstance(digest, str)
                    or not _DIGEST.fullmatch(digest)):
                raise BootstrapError('Invalid privileged broker file pin')
            path = Path(raw_path)
            if (not path.is_absolute() or '..' in path.parts or path.is_symlink()):
                raise BootstrapError('Pinned broker path is unsafe')
            try:
                canonical = path.resolve(strict=True)
            except OSError:
                raise BootstrapError('Pinned broker file is unavailable') from None
            if canonical in seen_canonical:
                raise BootstrapError('Duplicate canonical broker file pin')
            if not canonical.is_file() or canonical.is_symlink():
                raise BootstrapError('Pinned broker path is not a regular file')
            try:
                observed = _hash_file(canonical)
            except OSError:
                raise BootstrapError('Pinned broker file is unavailable') from None
            if not hmac.compare_digest(observed, digest):
                raise BootstrapError('Pinned broker file changed since onboarding')
            seen_canonical.add(canonical)
            canonical_paths[raw_path] = canonical
            pins.append(BrokerFilePin(canonical, digest))
        raw_spool = info['broker_spool_root']
        if not isinstance(raw_spool, str) or len(raw_spool) > 4096:
            raise BootstrapError('Invalid privileged broker spool path')
        spool = Path(raw_spool)
        if (not spool.is_absolute() or not spool.is_dir() or spool.is_symlink()
                or '..' in spool.parts):
            raise BootstrapError('Invalid privileged broker spool directory')
        try:
            spool = spool.resolve(strict=True)
        except OSError:
            raise BootstrapError('Invalid privileged broker spool directory') from None
        timeout = info['broker_timeout_seconds']
        if type(timeout) is not int or not 1 <= timeout <= 120:
            raise BootstrapError('Invalid privileged broker timeout')
        command = tuple(
            str(canonical_paths[item]) if item in canonical_paths else item
            for item in raw_command)
        broker = BrokerProcessConfig(command, tuple(pins), spool, timeout)
        try:
            # Constructor validation proves command/code coverage before the
            # service is built; per-call validation detects later tampering.
            GitHubBrokerProcessControl(broker)
        except GitHubEvidenceError as exc:
            raise BootstrapError('Unsafe privileged broker configuration') from exc
        return GitHubInstallation(
            info['account_id'], info['policy_sha'], broker)

    @staticmethod
    def _dashboard_config(info: object) -> DashboardInstallation:
        expected = {
            'executable', 'executable_sha256',
            'script', 'script_sha256', 'readonly',
        }
        if not isinstance(info, dict) or set(info) != expected:
            raise BootstrapError('Invalid installed dashboard contract')
        if type(info['readonly']) is not bool:
            raise BootstrapError('Invalid dashboard read permission')
        executable = info['executable']
        script = info['script']
        if (not isinstance(executable, str) or len(executable) > 4096
                or not executable or '\x00' in executable
                or script is not None and (
                    not isinstance(script, str) or not script
                    or len(script) > 4096 or '\x00' in script)):
            raise BootstrapError('Invalid dashboard executable path')
        if (not isinstance(info['executable_sha256'], str)
                or not _DIGEST.fullmatch(info['executable_sha256'])
                or script is None and info['script_sha256'] is not None
                or script is not None and (
                    not isinstance(info['script_sha256'], str)
                    or not _DIGEST.fullmatch(info['script_sha256']))):
            raise BootstrapError('Invalid dashboard executable pin')
        viewer = ViewerProgram(
            Path(executable), info['executable_sha256'],
            Path(script) if script is not None else None,
            info['script_sha256'],
        )
        try:
            viewer.verify()
        except DashboardSessionError as exc:
            raise BootstrapError('Installed dashboard binary is not verified') from exc
        return DashboardInstallation(viewer, info['readonly'])

    @staticmethod
    def _mcp_config(info: object, *, require_package_pin: bool = False,
                    installed_companion: bool = False,
                    install_root: Path | None = None) -> McpInstallation:
        # A PyInstaller frozen EXE is not the embeddable CPython interpreter
        # needed by "python -B -m holding.mcp_entry". Fail during setup
        # rather than silently advertising a usable local MCP runtime.
        if getattr(sys, "frozen", False) and not installed_companion:
            raise BootstrapError("MCP requires an explicitly bundled Python interpreter, not a frozen app EXE")
        required = {"interpreter", "interpreter_sha256", "response_timeout"}
        if require_package_pin:
            required.add("module_sha256")
        if installed_companion:
            required.update({"package_root", "source_release_zip_sha256", "python_minor"})
        if type(info) is not dict or set(info) != required:
            raise BootstrapError("Invalid pinned MCP installation")
        raw, digest, timeout = (
            info["interpreter"], info["interpreter_sha256"],
            info["response_timeout"])
        if (type(raw) is not str or not 1 <= len(raw) <= 4096
                or type(digest) is not str or not _DIGEST.fullmatch(digest)
                or type(timeout) not in (int, float)
                or not .25 <= timeout <= 10):
            raise BootstrapError("Invalid pinned MCP interpreter settings")
        binary = Path(raw)
        try:
            canonical = binary.resolve(strict=True)
            running = Path(sys.executable).resolve(strict=True)
        except OSError as exc:
            raise BootstrapError("Installed MCP interpreter unavailable") from exc
        if (not binary.is_absolute() or '..' in binary.parts or binary.is_symlink()
                or not canonical.is_file()
                or (not installed_companion and canonical != running)):
            raise BootstrapError("MCP interpreter must match installed runtime")
        try:
            observed = _hash_file(canonical)
        except OSError as exc:
            raise BootstrapError("Installed MCP interpreter unavailable") from exc
        if not hmac.compare_digest(observed, digest):
            raise BootstrapError("MCP interpreter changed since onboarding")
        package_root = Path(__file__).resolve().parent.parent
        if installed_companion:
            raw_root = info["package_root"]
            archive_hash = info["source_release_zip_sha256"]
            minor = info["python_minor"]
            if (type(raw_root) is not str or not 1 <= len(raw_root) <= 4096
                    or type(archive_hash) is not str or not _DIGEST.fullmatch(archive_hash)
                    or type(minor) is not int or not 13 <= minor <= 19
                    or install_root is None):
                raise BootstrapError("Invalid installed MCP companion identity")
            package_root = Path(raw_root)
            expected = (
                install_root / "mcp-python" /
                ("python-embedded-" + archive_hash[:16]))
            if (not package_root.is_absolute() or package_root != expected
                    or package_root.is_symlink()
                    or not package_root.is_dir()
                    or canonical.parent != package_root
                    or canonical.name.lower() != "python.exe"):
                raise BootstrapError("Installed MCP companion outside approved root")
        package_pin = None
        if require_package_pin:
            try:
                package_pin = McpPackagePin.from_manifest(info["module_sha256"])
                if not package_pin.verify(package_root):
                    raise McpPackagePinError("Installed package digest mismatch")
            except (McpPackagePinError, OSError) as exc:
                raise BootstrapError("MCP package code changed since onboarding") from exc
        if installed_companion:
            try:
                release = EmbeddedPythonRelease(
                    python_minor=minor, zip_sha256=archive_hash,
                    module_sha256=info["module_sha256"])
                staged = verify_staged_embedded_python(
                    directory=package_root, pin=release)
                if staged.interpreter_sha256 != digest:
                    raise BootstrapError("Installed MCP interpreter release pin changed")
            except (OSError, ValueError) as exc:
                raise BootstrapError("Pinned MCP companion receipt invalid") from exc
        return McpInstallation(
            PinnedLocalPlugin("atlas-holding-internal", "1.0", canonical, digest),
            float(timeout), package_pin,
            package_root if installed_companion else None)

    @classmethod
    def load(cls, filename: Path) -> 'Installation':
        if not filename.is_absolute() or not filename.is_file() or filename.is_symlink():
            raise BootstrapError('Trusted config must be a regular absolute file')
        if filename.stat().st_size > 32 * 1024:
            raise BootstrapError('Oversized installation config')
        try:
            info = json.loads(filename.read_text(encoding='utf-8'),
                              object_pairs_hook=_unique_installation_fields)
        except (ValueError, UnicodeError, OSError, RecursionError) as exc:
            raise BootstrapError('Invalid installer config') from exc
        base = {'schema','database','repository','canonical_root','workspace',
                'health_directory','executable','executable_sha256','arguments',
                'argument_sha256','timeout_seconds'}
        extensions = {
            1: set(),
            2: {'github'},
            3: {'github', 'dashboard'},
            4: {'github', 'dashboard', 'mcp'},
            5: {'github', 'dashboard', 'mcp'},
            6: {'github', 'dashboard', 'mcp'},
            7: {'github', 'dashboard', 'mcp', 'required_contract_paths'},
        }
        if (not isinstance(info, dict) or type(info.get('schema')) is not int
                or info['schema'] not in extensions):
            raise BootstrapError('Unknown installer schema or keys')
        schema = info['schema']
        expected = base | extensions[schema]
        if schema == 7 and 'contract_routes' in info:
            expected.add('contract_routes')
        if set(info) != expected:
            raise BootstrapError('Unknown installer schema or keys')
        contract_paths, routes = None, ()
        if schema == 7:
            raw_paths = info['required_contract_paths']
            if type(raw_paths) is not list:
                raise BootstrapError('Trusted contract paths must be an explicit list')
            contract_paths = tuple(raw_paths)
            try:
                validate_contract_paths(contract_paths)
                if 'contract_routes' in info:
                    routes = parse_contract_routes(info['contract_routes'], contract_paths)
            except GitSafetyError as exc:
                raise BootstrapError('Invalid trusted project contract scope') from exc
        locations = {}
        for field in ('database','canonical_root','workspace','health_directory','executable'):
            raw = info[field]
            if not isinstance(raw,str) or len(raw) > 4096:
                raise BootstrapError('Invalid path in installer config')
            value = Path(raw)
            if not value.is_absolute() or value.is_symlink() or '..' in value.parts:
                raise BootstrapError('Expected absolute, non-symlinked trusted paths')
            locations[field] = value
        if (not isinstance(info['repository'], str)
                or not _REPOSITORY.fullmatch(info['repository'])
                or any(part in {'.', '..'} for part in info['repository'].split('/'))):
            raise BootstrapError('Invalid repository')
        checksum = info['executable_sha256']
        if not isinstance(checksum,str) or len(checksum) != 64 or any(c not in '0123456789abcdef' for c in checksum):
            raise BootstrapError('Expected a SHA-256 binary pin')
        args = info['arguments']
        if not isinstance(args,list) or any(not isinstance(a,str) or len(a)>4096 or '\x00' in a for a in args):
            raise BootstrapError('Invalid trusted executable arguments')
        pins = info['argument_sha256']
        if not isinstance(pins, dict) or set(pins) != set(args) or len(args) > 8:
            raise BootstrapError('Every trusted agent argument requires an immutable file pin')
        for argument in args:
            file = Path(argument)
            if not file.is_absolute() or not file.is_file() or file.is_symlink():
                raise BootstrapError('Unpinned argument or executable CLI code refused')
            digest = pins.get(argument)
            if (not isinstance(digest, str) or len(digest) != 64 or
                    any(c not in '0123456789abcdef' for c in digest) or
                    _hash_file(file) != digest):
                raise BootstrapError('Trusted agent argument changed since onboarding')
        if type(info['timeout_seconds']) not in (int,float):
            raise BootstrapError('Invalid timeout')
        exe = locations['executable']
        if not exe.is_file() or exe.is_symlink():
            raise BootstrapError('Agent executable is missing')
        digest = _hash_file(exe)
        if digest != checksum:
            raise BootstrapError('Agent executable changed since onboarding')
        github = (
            cls._github_config(info['github'])
            if schema >= 2 and info['github'] is not None else None
        )
        # Schema v2 is GitHub-enabled only; schema v3 permits a local-only
        # viewer when no account is configured, without inventing authority.
        if schema == 2 and github is None:
            raise BootstrapError('GitHub schema requires configured broker')
        dashboard = (cls._dashboard_config(info['dashboard'])
                     if schema >= 3 else None)
        mcp = (cls._mcp_config(
                    info["mcp"],
                    require_package_pin=schema >= 5,
                    installed_companion=schema >= 6,
                    install_root=locations["database"].parent.parent)
               if schema >= 4 and info["mcp"] is not None else None)
        return cls(locations['database'],info['repository'],locations['canonical_root'],
                   locations['workspace'],locations['health_directory'],exe,checksum,
                   tuple(args),pins,float(info['timeout_seconds']),github,dashboard,mcp,
                   contract_paths, routes)

    def build_service(self) -> HoldingService:
        git = GitWorktrees(self.canonical_root,self.workspace,self.repository)
        git.inspect_canonical()
        program = AgentProgram(self.executable, self.arguments,
            timeout_seconds=self.timeout_seconds,
            pinned_executable_sha256=self.executable_sha256,
            pinned_arguments=tuple((arg, self.argument_sha256[arg]) for arg in self.arguments))
        # One existing credential-isolated broker serves both read-only PR
        # discovery and privileged push observation; never create a second
        # network client or move the token into the code worker.
        control = (GitHubBrokerProcessControl(self.github.broker)
                   if self.github is not None else None)
        service = HoldingService.from_local_agent(
            ServiceSettings(self.database), program=program, git=git,
            health_directory=self.health_directory, online=lambda: False,
            github_pr_observer=control,
            required_contract_paths=self.required_contract_paths,
            contract_routes=self.contract_routes)
        if control is not None:
            service.enable_git_push(
                expected_account_id=self.github.account_id,
                expected_policy_sha=self.github.policy_sha,
                control_factory=lambda source_id: BrokerGitPushControl(
                    control, source_id),
                health_probe=control)
        if self.mcp is not None:
            service.enable_local_mcp(
                interpreter_pin=self.mcp.interpreter_pin,
                package_root=(self.mcp.package_root
                              or Path(__file__).resolve().parent.parent),
                response_timeout=self.mcp.response_timeout,
                package_pin=self.mcp.package_pin)
        return service


def _is_interactive_windows_session() -> bool:
    """Reject Windows service Session 0 and unknown process session contexts."""
    if os.name != 'nt':
        return True
    try:
        import ctypes
        session = ctypes.c_ulong()
        query = ctypes.windll.kernel32.ProcessIdToSessionId
        query.argtypes = (ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong))
        query.restype = ctypes.c_int
        return bool(query(os.getpid(), ctypes.byref(session))) and session.value != 0
    except (OSError, ValueError, AttributeError):
        return False


def _self_test() -> int:
    """Exercise bundled engine + durable storage offline, without credentials."""
    import tempfile
    from .state_store import StateStore
    with tempfile.TemporaryDirectory(prefix="atlas-engine-self-test-") as root:
        with StateStore(Path(root) / "selftest.sqlite") as store:
            if store.missions() or store.background_suspended():
                return 2
    return 0


def _native_ipc_smoke(input_stream=None, *, output_stream=None) -> int:
    """Native frozen-engine proof; disposable DB, read-only key from stdin.

    The test host supplies exactly one private capability over a pipe. Nothing
    from this diagnostic entrypoint can start a mission, modify a repository,
    touch an installed config, or create a durable authorization.
    """
    import os
    import sys
    import tempfile
    import time
    from .dashboard_ipc import DashboardIpcServer
    from .state_store import StateStore

    if os.name != 'nt':
        return 2
    incoming = sys.stdin.buffer if input_stream is None else input_stream
    outgoing = sys.stdout if output_stream is None else output_stream
    if incoming is None or outgoing is None or incoming.isatty():
        return 2
    try:
        key = incoming.read(33)
    except (OSError, ValueError, AttributeError):
        return 2
    if type(key) is not bytes or len(key) != 32:
        return 2
    with tempfile.TemporaryDirectory(prefix='atlas-frozen-engine-ipc-') as tmp:
        database = Path(tmp) / 'actual-engine.sqlite'
        with StateStore(database):
            pass
        with DashboardIpcServer.for_database(
                database, engine_id='frozen-engine-smoke-v1',
                secret=key) as server:
            import json
            outgoing.write(json.dumps({
                'engine_id': 'frozen-engine-smoke-v1',
                'port': server.port,
                'schema': 1,
            }, sort_keys=True) + '\n')
            outgoing.flush()
            # Set only after the engine has emitted a complete authenticated
            # snapshot on the wire; a forged request or failed projection
            # cannot satisfy this native diagnostic proof.
            return 0 if server._server.valid_read_replied.wait(timeout=18) else 2


def _verify_installed_config(filename: Path) -> int:
    """Validate pinned config and canonical Git without starting the service."""
    try:
        installation = Installation.load(filename)
        GitWorktrees(
            installation.canonical_root,
            installation.workspace,
            installation.repository,
        ).inspect_canonical()
    except (BootstrapError, GitSafetyError, OSError, ValueError):
        print(json.dumps({"installation": "REJECTED"}, sort_keys=True))
        return 2
    print(json.dumps({
        "installation": "CONFIG_AND_GIT_VERIFIED",
        "ollama_inference": "NOT_TESTED",
        "doctor_qa": "NOT_EXECUTED",
        "github_push": "NOT_PERMITTED",
    }, sort_keys=True))
    return 0


def _verify_installed_model_health(filename: Path) -> int:
    """Probe the exact pinned adapter/model without creating a mission."""
    from .process_agent import AgentProcessError, LocalProcessAgent
    try:
        installation = Installation.load(filename)
        GitWorktrees(
            installation.canonical_root,
            installation.workspace,
            installation.repository,
        ).inspect_canonical()
        if len(installation.arguments) != 1:
            raise BootstrapError("Exactly one pinned local model config required")
        agent = AgentProgram(
            installation.executable,
            installation.arguments,
            timeout_seconds=installation.timeout_seconds,
            pinned_executable_sha256=installation.executable_sha256,
            pinned_arguments=tuple(
                (arg, installation.argument_sha256[arg])
                for arg in installation.arguments
            ),
        )
        response = LocalProcessAgent(agent).request(
            "health", {}, cwd=installation.canonical_root,
        )
        legacy_health = {
            "protocol": 1, "action": "health", "status": "ok", "agent_ready": True,
        }
        contract_health = {**legacy_health, "project_contracts_v1": True}
        if (response.get("agent_ready") is not True
                or ("project_contracts_v1" in response
                    and response["project_contracts_v1"] is not True)
                or (response != contract_health
                    and (installation.required_contract_paths is not None
                         or response != legacy_health))):
            raise BootstrapError("Pinned model agent did not report exact health")
    except (BootstrapError, GitSafetyError, AgentProcessError, OSError,
            ValueError, TypeError):
        print(json.dumps({"local_model_health": "REJECTED"}, sort_keys=True))
        return 2
    print(json.dumps({
        "installation": "CONFIG_AND_GIT_VERIFIED",
        "local_model_health": "PINNED_AGENT_AND_LOCAL_TAGS_VERIFIED",
        "ollama_inference": "NOT_TESTED",
        "doctor_qa": "NOT_EXECUTED",
        "github_push": "NOT_PERMITTED",
    }, sort_keys=True))
    return 0


def _enable_update_health_ipc(
    service, input_stream=None, *, output_stream=None,
) -> tuple[int, str]:
    """Enroll one read-only updater health capability from a private pipe.

    Unlike ``_native_ipc_smoke`` this exposes the installed engine's real
    durable SQLite projection. The parent must close stdin after exactly 32
    random bytes. No control capability or filesystem authority is returned.
    """
    import secrets
    import sys

    if os.name != "nt":
        raise BootstrapError("Installed update health requires native Windows")
    incoming = sys.stdin.buffer if input_stream is None else input_stream
    outgoing = sys.stdout if output_stream is None else output_stream
    if incoming is None or outgoing is None:
        raise BootstrapError("Private update health pipe unavailable")
    try:
        if incoming.isatty():
            raise BootstrapError("Interactive input cannot enroll update health")
        key = incoming.read(33)
    except BootstrapError:
        raise
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise BootstrapError("Private update health pipe unavailable") from exc
    if type(key) is not bytes or len(key) != 32:
        raise BootstrapError("Invalid update health capability frame")
    engine_id = "update-engine-" + secrets.token_hex(16)
    try:
        port = service.enable_dashboard_ipc(
            secret=key, control_secret=None, engine_id=engine_id,
        )
        outgoing.write(json.dumps({
            "engine_id": engine_id,
            "port": port,
            "schema": 1,
        }, sort_keys=True) + "\n")
        outgoing.flush()
    except BaseException:
        service.disable_dashboard_ipc()
        raise
    return port, engine_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='atlas-holding-daemon')
    parser.add_argument('--config',type=Path)
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--native-ipc-smoke',action='store_true')
    parser.add_argument('--update-health-handshake',action='store_true')
    parser.add_argument('--verify-installation', action='store_true')
    parser.add_argument('--check-model-health', action='store_true')
    args=parser.parse_args(argv)
    if sum((args.self_test, args.native_ipc_smoke,
            args.update_health_handshake, args.verify_installation,
            args.check_model_health)) > 1:
        return 2
    if args.verify_installation:
        if args.config is None:
            return 2
        return _verify_installed_config(args.config)
    if args.check_model_health:
        if args.config is None:
            return 2
        return _verify_installed_model_health(args.config)
    if args.native_ipc_smoke:
        if args.config is not None:
            return 2
        return _native_ipc_smoke()
    if args.self_test:
        if args.config is not None:
            return 2
        return _self_test()
    if args.update_health_handshake and os.name != "nt":
        return 2
    if args.config is None:
        parser.error('--config required outside self-test')
    config=Installation.load(args.config)
    with config.build_service() as service:
        with termination_signals(service):
            service.start()
            if args.update_health_handshake:
                _enable_update_health_ipc(service)
            elif config.dashboard is not None:
                # Windows Session 0 cannot host an interactive Qt desktop.
                # Installer must invoke this under the selected signed-in user.
                if os.name == 'nt' and not _is_interactive_windows_session():
                    raise BootstrapError('Dashboard needs a trusted interactive Windows session')
                service.launch_dashboard(
                    config.dashboard.program, readonly=config.dashboard.readonly,
                    # The installed configuration already pins this root for
                    # local companion enrollment. Qt receives it for observation
                    # only, never as permission to update a running EXE.
                    update_root=config.database.parent.parent,
                )
            result=service.run()
            return 0 if result.action == 'STOPPED' else 2


if __name__ == '__main__':
    raise SystemExit(main())
