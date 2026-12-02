import json
import subprocess
import sys
import tempfile
from pathlib import Path
import time
import unittest

from holding.autonomy import Mission, StandingGrant
from holding.code_worker import CodePlanError, LocalCodeWorker
from holding.daemon_lease import DaemonLease
from holding.executor import AuthorizedGit
from holding.git_worktree import GitWorktrees, GitSafetyError
from holding.control import ControlPlane
from holding.project_registry import ProjectRegistry
from holding.service import HoldingService, ServiceSettings, AgentUnavailable
from holding.process_agent import AgentProgram, LocalProcessAgent
from holding.state_store import StateStore, StoreError
from holding.roadmap_import import RoadmapImporter

REPO='r9327/Dof-Atlas'

def git(root,*args):
    return subprocess.run(['git','-C',str(root),*args],text=True,capture_output=True,check=True).stdout.strip()

class CodeWorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.root=root
        self.canonical=root/'canonical';self.canonical.mkdir()
        git(self.canonical,'init','-b','main')
        git(self.canonical,'config','user.name','Runner')
        git(self.canonical,'config','user.email','runner@example.invalid')
        (self.canonical/'README.md').write_text('base')
        git(self.canonical,'add','README.md');git(self.canonical,'commit','-m','init')
        git(self.canonical,'remote','add','origin','https://github.com/r9327/Dof-Atlas.git')
        self.store=StateStore(root/'state.db');self.addCleanup(self.store.close)
        RoadmapImporter(self.store).import_text(json.dumps({
            'repo': REPO,
            'project_goal': 'Créer un assistant de gestion de quêtes respectant les joueurs.',
            'missions': [{'id': 'job', 'operation': 'code',
                          'acceptance': ['feature.py works']}],
        }), source='local-test')
        self.store.grant_for_onboarding(StandingGrant(REPO,frozenset({'code','commit'}),int(time.time())+500))
        self.lease=DaemonLease(self.store.path,heartbeat=False);self.lease.acquire();self.addCleanup(self.lease.release)
        self.git=GitWorktrees(self.canonical,root/'trees',REPO)
        self.actor=AuthorizedGit(self.store,self.git,self.lease)
        self.store.claim_next(online=False,lease_owner=self.lease.owner)
        self.agent_path=root/'fake_adapter.py'

    def worker(self, plan, *, direct_mutation=False, ready=True):
        self.agent_path.write_text('''import json,sys
from pathlib import Path
req=json.load(sys.stdin)
if req['action']=='health':
    print(json.dumps({'protocol':1,'action':'health','status':'ok','agent_ready':'''+repr(ready)+'''}))
else:
    '''+('Path("UNAUTHORIZED.py").write_text("modified")' if direct_mutation else 'pass')+'''
    print(json.dumps({'protocol':1,'action':'plan_patch','status':'ok','plan':'''+repr(plan)+'''}))
''')
        worker=LocalProcessAgent(AgentProgram(Path(sys.executable).resolve(),(str(self.agent_path),),timeout_seconds=2),should_stop=lambda:False)
        return LocalCodeWorker(self.actor,worker,health_directory=self.root)

    def plan(self, path='src/feature.py'):
        return {'files':[{'path':path,'content':'answer=42\n'}], 'commit_message':'feat: add verified patch'}

    def test_real_local_agent_creates_exact_git_commit_not_done(self):
        worker=self.worker(self.plan())
        self.assertTrue(worker.ready())
        original=git(self.canonical,'rev-parse','HEAD')
        sha=worker(Mission('job',REPO))
        self.assertNotEqual(sha,original)
        self.assertEqual(git(self.canonical,'rev-parse','HEAD'),original)
        self.assertEqual(self.store.missions()[0].state,'RUNNING')
        self.assertEqual((self.root/'trees'/'job'/'src'/'feature.py').read_text(),'answer=42\n')
        self.assertIn('Holding-Operation:',git(self.root/'trees'/'job','log','-1','--format=%B'))

    def test_verified_model_runtime_defers_on_digest_or_environment_change(self):
        import hashlib
        from holding.model_selection import (
            HardwareBudget, ModelBenchmark, ModelRoutingContext, ModelRuntimeObservation)
        from holding.process_agent import AgentModelUnavailable
        from unittest.mock import patch
        name, digest = "fixture:q4", "d" * 64
        context = ModelRoutingContext("suite-v1", "a" * 64, "b" * 40, "c" * 64, (
            ModelBenchmark(name, digest, "CODER", "suite-v1", "a" * 64, "b" * 40,
                "c" * 64, "e" * 64, 20, 20, 95, 100, 10, 10, 0, 0, 0,
                1000, 10, 10, 32768, False, True, "trusted_test_runner"),
        ))
        config = self.root / "model.json"
        config.write_text(json.dumps({"schema":1,"model":name,"digest":digest,
                                      "num_ctx":16384,"timeout":5}), encoding="utf-8")
        existing = self.worker(self.plan())
        executable = Path(sys.executable).resolve()
        program = AgentProgram(executable, (str(self.agent_path), str(config)), timeout_seconds=5,
            pinned_executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
            pinned_arguments=tuple((str(path), hashlib.sha256(path.read_bytes()).hexdigest())
                                   for path in (self.agent_path, config)))
        budget = HardwareBudget(100, 100, 8192)
        observation = ModelRuntimeObservation("b"*40, "c"*64, budget, ((name,"f"*64),))
        adapter = LocalProcessAgent(program, model_routing=context, observe_model=lambda: observation)
        worker = LocalCodeWorker(self.actor, adapter, health_directory=self.root)
        with patch.object(adapter, "_verify_installed_files", side_effect=AssertionError("Must not launch")):
            with self.assertRaises(AgentModelUnavailable):
                worker(Mission("job",REPO))
        self.assertFalse((self.root/"trees"/"job").exists())
        observation = ModelRuntimeObservation("b"*40, "0"*64, budget, ((name,digest),))
        with self.assertRaisesRegex(AgentModelUnavailable, "Stale"):
            worker(Mission("job",REPO))
        observation = ModelRuntimeObservation("b"*40, "c"*64, budget, ((name,digest),))
        result = worker(Mission("job",REPO))
        self.assertEqual(len(result), 40)
        self.assertEqual(adapter.last_model_identity, (name,digest))
        self.assertTrue(any(event["event"] == "CODER_MODEL_ROUTE"
                            for event in self.store.events()))

    def test_existing_code_hints_reach_agent_before_patch(self):
        (self.canonical / "feature.py").write_text(
            "class ExistingFeature:\n    pass\n", encoding="utf-8")
        git(self.canonical, "add", "feature.py")
        git(self.canonical, "commit", "-m", "Existing implementation")
        self.agent_path.write_text('''import json,sys
req=json.load(sys.stdin)
if req['action']=='health':
 print(json.dumps({'protocol':1,'action':'health','status':'ok','agent_ready':True}))
else:
 evidence=req['payload']['existing_code']
 assert evidence['repository_sha']==req['payload']['base_sha']
 assert evidence['github_pr_status']=='NOT_CHECKED'
 assert evidence['functionality_status']=='NOT_VERIFIED'
 assert evidence['can_skip_implementation'] is False
 assert any(x['path']=='feature.py' and 'ExistingFeature' in x['symbols']
            for x in evidence['candidates'])
 print(json.dumps({'protocol':1,'action':'plan_patch','status':'ok',
 'plan':{'files':[{'path':'safe.py','content':'ok=True\\n'}],
         'commit_message':'feat: reuse indexed module'}}))
''', encoding="utf-8")
        runner=LocalProcessAgent(AgentProgram(Path(sys.executable).resolve(),
                (str(self.agent_path),), timeout_seconds=5))
        worker=LocalCodeWorker(self.actor,runner,health_directory=self.root)
        sha=worker(Mission('job',REPO))
        self.assertEqual(len(sha),40)
        self.assertEqual((self.root/'trees'/'job'/'safe.py').read_text(),
                         'ok=True\n')

    def test_failed_exact_tree_discovery_blocks_model_patch(self):
        from unittest.mock import patch
        from holding.existing_code import ExistingCodeError
        worker=self.worker(self.plan())
        original=worker.agent.request
        calls=[]
        def guarded_request(action,payload,*,cwd):
            calls.append(action)
            return original(action,payload,cwd=cwd)
        worker.agent.request=guarded_request
        with patch("holding.code_worker.inspect_existing_code",
                   side_effect=ExistingCodeError("Git unavailable")):
            with self.assertRaisesRegex(CodePlanError, "existing-code inventory"):
                worker(Mission('job',REPO))
        self.assertEqual(calls, ["health"])
        self.assertFalse((self.root/'trees'/'job'/'src'/'feature.py').exists())

    def test_github_broker_inventory_is_present_before_local_model_patch(self):
        from holding.github_pr_inventory import OpenPrHint, OpenPrInventory

        class Broker:
            calls = []
            def observe_open_prs(self, repo):
                self.calls.append(repo)
                return OpenPrInventory(
                    repo, "OPEN_PRS_OBSERVED", 1, (
                        OpenPrHint(17, "a" * 40, "b" * 40,
                                   "holding/existing-code", True, True),))

        broker = Broker()
        worker = self.worker(self.plan())
        worker.github_pr_observer = broker
        run = worker.agent.request
        observed = []
        def capture(action, payload, *, cwd):
            if action == 'plan_patch':
                observed.append(payload)
            return run(action, payload, cwd=cwd)
        worker.agent.request = capture
        worker(Mission('job', REPO))
        self.assertEqual(broker.calls, [REPO])
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]['github_pr_observation'], 'OBSERVED')
        self.assertEqual(observed[0]['github_open_prs']['hints'][0]['number'], 17)
        self.assertFalse(observed[0]['github_open_prs']['can_skip_implementation'])

    def test_github_broker_failure_never_forges_empty_pr_inventory(self):
        from holding.github_full_evidence import GitHubEvidenceError

        class OfflineBroker:
            def observe_open_prs(self, repository):
                raise GitHubEvidenceError('Remote unavailable')

        worker = self.worker(self.plan())
        worker.github_pr_observer = OfflineBroker()
        run = worker.agent.request
        captured = []
        def capture(action, payload, *, cwd):
            if action == 'plan_patch':
                captured.append(payload)
            return run(action, payload, cwd=cwd)
        worker.agent.request = capture
        worker(Mission('job', REPO))
        self.assertEqual(captured[0]['github_pr_observation'], 'UNAVAILABLE')
        self.assertNotIn('github_open_prs', captured[0])

    def test_one_relevant_pr_path_is_checked_before_model_patch(self):
        from holding.github_pr_inventory import OpenPrHint, OpenPrInventory
        from holding.github_pr_changed_paths import PrChangedPaths

        (self.canonical / "feature.py").write_text(
            "class ExistingFeature:\n    pass\n", encoding="utf-8")
        git(self.canonical, "add", "feature.py")
        git(self.canonical, "commit", "-m", "already exists")

        class Broker:
            calls = []
            def observe_open_prs(self, repository):
                self.calls.append("list")
                return OpenPrInventory(
                    repository, "OPEN_PRS_OBSERVED", 1,
                    (OpenPrHint(17, "a"*40, "b"*40, "fix/works",
                                False, True),))
            def observe_pr_paths(self, repository, number, sha):
                self.calls.append(("paths", number, sha))
                return PrChangedPaths(
                    repository, number, sha, "PR_PATHS_BOUNDED", 1,
                    ("feature.py",))

        broker = Broker()
        worker = self.worker(self.plan())
        worker.github_pr_observer = broker
        original = worker.agent.request
        observed = []
        def capture(action, payload, *, cwd):
            if action == "plan_patch":
                observed.append(payload)
            return original(action, payload, cwd=cwd)
        worker.agent.request = capture
        worker(Mission("job", REPO))
        self.assertEqual(broker.calls, [
            "list", ("paths", 17, "a"*40)])
        self.assertEqual(observed[0]["github_pr_path_status"], "OBSERVED")
        collision = observed[0]["github_pr_path_overlap"]
        self.assertEqual(tuple(collision["matching_local_paths"]), ("feature.py",))
        self.assertEqual(collision["status"], "EXACT_PATH_OVERLAP")
        self.assertFalse(collision["can_skip_implementation"])

    def test_irrelevant_pr_branch_does_not_fetch_changed_files(self):
        from holding.github_pr_inventory import OpenPrHint, OpenPrInventory
        class Broker:
            calls = []
            def observe_open_prs(self, repository):
                self.calls.append("list")
                return OpenPrInventory(
                    repository, "OPEN_PRS_OBSERVED", 1,
                    (OpenPrHint(18, "a"*40, "b"*40,
                                "chore/unrelated", False, True),))
            def observe_pr_paths(self, *args):
                raise AssertionError("Unrelated PR file read")

        broker = Broker()
        worker = self.worker(self.plan())
        worker.github_pr_observer = broker
        original = worker.agent.request
        observed = []
        def capture(action, payload, *, cwd):
            if action == "plan_patch":
                observed.append(payload)
            return original(action, payload, cwd=cwd)
        worker.agent.request = capture
        worker(Mission("job", REPO))
        self.assertEqual(broker.calls, ["list"])
        self.assertEqual(observed[0]["github_pr_path_status"], "NOT_CHECKED")
        self.assertNotIn("github_pr_path_overlap", observed[0])

    def test_original_roadmap_acceptance_reaches_local_agent(self):
        self.agent_path.write_text('''import json,sys
req=json.load(sys.stdin)
if req['action']=='health':
 print(json.dumps({'protocol':1,'action':'health','status':'ok','agent_ready':True}))
else:
 assertion=req['payload']['acceptance'][0]
 print(json.dumps({'protocol':1,'action':'plan_patch','status':'ok',
 'plan':{'files':[{'path':'goal.py','content':repr(assertion)}],
         'commit_message':'feat: roadmap grounded code'}}))
''')
        runner = LocalProcessAgent(AgentProgram(Path(sys.executable).resolve(),
                (str(self.agent_path),), timeout_seconds=3))
        worker = LocalCodeWorker(self.actor,runner,health_directory=self.root)
        worker(Mission('job',REPO))
        self.assertEqual((self.root/'trees'/'job'/'goal.py').read_text(),"'feature.py works'")

    def test_persisted_project_goal_reaches_actual_local_agent(self):
        self.agent_path.write_text('''import json,sys
request=json.loads(sys.stdin.buffer.read().decode('utf-8'))
if request['action']=='health':
 print(json.dumps({'protocol':1,'action':'health','status':'ok','agent_ready':True}))
else:
 goal=request['payload']['project_goal']
 assert 'gestion de quêtes' in goal
 assert request['payload']['acceptance']==['feature.py works']
 print(json.dumps({'protocol':1,'action':'plan_patch','status':'ok',
 'plan':{'files':[{'path':'intent.txt','content':goal}],
         'commit_message':'feat: preserve project objective'}}))
''', encoding='utf-8')
        runner=LocalProcessAgent(AgentProgram(Path(sys.executable).resolve(),
              (str(self.agent_path),), timeout_seconds=8))
        worker=LocalCodeWorker(self.actor, runner, health_directory=self.root)
        worker(Mission('job',REPO))
        self.assertIn('gestion de quêtes',
                      (self.root/'trees'/'job'/'intent.txt').read_text(encoding='utf-8'))

    def test_corrupt_stored_project_goal_blocks_before_model(self):
        row=self.store.db.execute(
            "SELECT spec_json FROM mission_specs WHERE id='job'").fetchone()
        spec=json.loads(row[0])
        spec['project_goal']='X'*5000
        with self.store._transaction():
            self.store.db.execute("UPDATE mission_specs SET spec_json=? WHERE id='job'",
                                  (json.dumps(spec),))
        worker=self.worker(self.plan())
        from unittest.mock import patch
        with patch.object(worker.agent,'request',
                          side_effect=AssertionError('model launched')) as run:
            with self.assertRaisesRegex(CodePlanError,'Invalid stored project direction'):
                worker(Mission('job',REPO))
            run.assert_not_called()
        self.assertFalse((self.root/'trees'/'job').exists())

    def test_missing_roadmap_spec_refuses_to_start_work(self):
        with self.store._transaction():
            self.store.db.execute("DELETE FROM mission_specs WHERE id='job'")
        worker=self.worker(self.plan())
        with self.assertRaisesRegex(CodePlanError,'lacks immutable roadmap'):
            worker(Mission('job',REPO))
        self.assertFalse((self.root/'trees'/'job').exists())

    def test_model_cannot_modify_doctor_security_or_independent_tests(self):
        for path in ('app/doctor_gate.py', 'tools/DoctorAtlas/rules.py',
                     'app/authentication.py', 'docs/security_policy.md',
                     'holding/proofs.py', 'tests/test_real_doctor.py',
                     'app/permission_manager.py', 'src/ci_rules.py'):
            with self.subTest(path=path):
                worker = self.worker(self.plan(path))
                with self.assertRaisesRegex(CodePlanError, 'protected'):
                    worker(Mission('job', REPO))
                self.assertFalse((self.root/'trees'/'job'/path).exists())

    def test_protected_security_policy_path_denied(self):
        worker=self.worker(self.plan('.github/workflows/ci.yml'))
        with self.assertRaises(CodePlanError): worker(Mission('job',REPO))
        self.assertEqual(git(self.canonical,'rev-parse','HEAD'),git(self.root/'trees'/'job','rev-parse','HEAD'))

    def test_directory_escape_denied(self):
        worker=self.worker(self.plan('../escape.py'))
        with self.assertRaises(CodePlanError): worker(Mission('job',REPO))
        self.assertFalse((self.root/'escape.py').exists())

    def test_worker_cannot_write_before_supervisor_authorization(self):
        self.store.revoke(REPO)
        worker=self.worker(self.plan())
        with self.assertRaises(Exception):worker(Mission('job',REPO))
        self.assertFalse((self.root/'trees'/'job').exists())

    def test_code_only_grant_must_not_launch_model_or_create_worktree(self):
        self.store.revoke(REPO)
        self.store.grant_for_onboarding(StandingGrant(
            REPO, frozenset({'code'}), int(time.time())+500))
        worker = self.worker(self.plan())
        from unittest.mock import patch
        with patch.object(worker.agent, 'request',
                          side_effect=AssertionError('Model must not launch')) as run:
            with self.assertRaisesRegex(Exception, 'commit permission'):
                worker(Mission('job', REPO))
            run.assert_not_called()
        self.assertFalse((self.root/'trees'/'job').exists())

    def test_agent_direct_mutation_denied(self):
        worker=self.worker(self.plan(),direct_mutation=True)
        with self.assertRaisesRegex(CodePlanError,'modified worktree'):worker(Mission('job',REPO))
        self.assertFalse((self.root/'trees'/'job'/'src'/'feature.py').exists())

    def test_pause_during_model_response_prevents_any_patch_write(self):
        worker = self.worker(self.plan())
        original = worker.agent.request
        def paused_reply(action, payload, *, cwd):
            result = original(action, payload, cwd=cwd)
            if action == 'plan_patch':
                self.store.set_paused(True)
            return result
        worker.agent.request = paused_reply
        from holding.process_agent import AgentInterrupted
        with self.assertRaises(AgentInterrupted):
            worker(Mission('job', REPO))
        self.assertFalse((self.root/'trees'/'job'/'src'/'feature.py').exists())

    def test_no_healthy_worker_makes_no_git_changes(self):
        worker=self.worker(self.plan(),ready=False)
        self.assertFalse(worker.ready())
        with self.assertRaises(Exception):worker(Mission('job',REPO))
        self.assertFalse((self.root/'trees'/'job').exists())

class ScopedCodeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = ProjectRegistry(self.root / "registry")
        self.agent_path = self.root / "agent.py"
        self.agent_path.write_text(
            "import json,sys\n"
            "r=json.load(sys.stdin)\n"
            "if r['action']=='health':\n"
            " print(json.dumps({'protocol':1,'action':'health','status':'ok','agent_ready':True}))\n"
            "else:\n"
            " print(json.dumps({'protocol':1,'action':'plan_patch','status':'ok',"
            "'plan':{'files':[{'path':'feature.py','content':'answer=42\\n'}],"
            "'commit_message':'feat: scoped candidate'}}))\n", encoding="utf-8")
        self.program = AgentProgram(Path(sys.executable).resolve(), (str(self.agent_path),), timeout_seconds=5)
        self.settings = []
        self.adapters = []
        for name in ("project-one", "project-two"):
            entry = self.registry.register(json.dumps({
                "schema": "project-profile/v1", "name": name, "repository": "example/project",
                "branch": "feat/candidate", "checkout_dir": name + "-work",
                "commands": {"test": ["python", "-m", "unittest"]}, "adapters": []}))
            settings = ServiceSettings.for_project(self.registry, name, expected_digest=entry.digest)
            scope = settings.project_scope
            scope.checkout.mkdir()
            git(scope.checkout, "init", "-b", "main")
            git(scope.checkout, "config", "user.name", "Runner")
            git(scope.checkout, "config", "user.email", "runner@example.invalid")
            (scope.checkout / "README.md").write_text("base", encoding="utf-8")
            git(scope.checkout, "add", "README.md")
            git(scope.checkout, "commit", "-m", "init")
            git(scope.checkout, "remote", "add", "origin", "https://github.com/example/project.git")
            with ControlPlane.for_project(self.registry, name, expected_digest=entry.digest) as control:
                control.import_roadmap(json.dumps({
                    "repo": "example/project", "missions": [
                        {"id": "same-id", "operation": "code", "acceptance": ["feature.py works"]}]}),
                    source="operator")
                control.store.grant_for_onboarding(StandingGrant(
                    "example/project", frozenset({"code", "commit"}), int(time.time()) + 600))
            self.settings.append(settings)
            self.adapters.append(GitWorktrees.for_project(scope))

    def test_scoped_engine_runs_existing_code_worker_without_cross_project_writes(self):
        initial = [git(s.project_scope.checkout, "rev-parse", "HEAD") for s in self.settings]
        for i, (settings, adapter) in enumerate(zip(self.settings, self.adapters)):
            with HoldingService.from_local_agent(
                    settings, program=self.program, git=adapter,
                    health_directory=settings.project_scope.root, online=lambda: False) as service:
                service.start()
                outcome = service.engine.tick()
                self.assertEqual((outcome.action, outcome.mission_id), ("QA_PENDING", "same-id"))
                stored = service.engine.store.mission("same-id")
                self.assertEqual(stored.state, "QA_PENDING")
                self.assertEqual(stored.evidence_sha, "")
                self.assertNotEqual(stored.candidate_sha, initial[i])
                self.assertEqual(adapter.inspect("same-id").branch,
                                 f"feat/candidate/p-{settings.project_scope.profile.name}/same-id")
                self.assertEqual(git(settings.project_scope.checkout, "rev-parse", "HEAD"), initial[i])
                self.assertEqual((adapter.workspace / "same-id" / "feature.py").read_text(), "answer=42\n")
            if i == 0:
                with ControlPlane.for_project(self.registry, "project-two",
                        expected_digest=self.settings[1].project_scope.digest) as other:
                    self.assertEqual(other.store.mission("same-id").state, "READY")
                self.assertEqual(list(self.adapters[1].workspace.iterdir()), [])

    def test_demand_projection_and_router_do_not_probe_blocked_dependencies(self):
        from holding.worker_router import OperationWorkerRouter
        from unittest.mock import Mock
        scope = self.settings[0].project_scope
        with ControlPlane.for_project(self.registry, scope.profile.name,
                                      expected_digest=scope.digest) as control:
            control.store.add_missions([Mission("dependent", "example/project",
                dependencies=("same-id",), operation="local_test")])
            control.store.grant_for_onboarding(StandingGrant("example/project",
                frozenset({"local_test"}), int(time.time()) + 600))
            self.assertEqual(control.store.worker_demand(), frozenset({"code"}))
            with self.assertRaisesRegex(StoreError, "daemon lease"):
                control.store.claim_next(online=False)
            self.assertEqual(control.store.mission("same-id").state, "READY")
            shared = Mock(return_value="unused")
            shared.ready.return_value = True
            router = OperationWorkerRouter({"code":shared, "local_test":shared})
            self.assertEqual(router.available_operations(demand=control.store.worker_demand()),
                             frozenset({"code"}))
            shared.ready.assert_called_once()
            shared.ready.reset_mock()
            self.assertEqual(router.available_operations(),
                             frozenset({"code","local_test"}))
            shared.ready.assert_called_once()

    def test_scoped_router_probes_only_authorized_ready_demand(self):
        from unittest.mock import patch
        settings = self.settings[0]
        scope = settings.project_scope
        with ControlPlane.for_project(self.registry, scope.profile.name,
                                      expected_digest=scope.digest) as control:
            control.store.revoke("example/project")
        with HoldingService.from_local_agent(settings, program=self.program, git=self.adapters[0],
                health_directory=scope.root, online=lambda: False) as service:
            worker = service.worker._adapters["code"]
            with patch.object(worker, "ready", side_effect=AssertionError("Unnecessary model health")) as probe:
                service.start()
                self.assertEqual(service.run(max_ticks=1).action, "REQUIRES_DECISION")
                probe.assert_not_called()
            self.assertEqual(list(scope.workspace.iterdir()), [])
            with ControlPlane.for_project(self.registry, scope.profile.name,
                                          expected_digest=scope.digest) as control:
                control.store.grant_for_onboarding(StandingGrant(
                    "example/project", frozenset({"code","commit"}), int(time.time())+600))
            self.assertEqual(service.run(max_ticks=1).action, "QA_PENDING")
            with patch.object(worker, "ready", side_effect=AssertionError("No READY work")) as probe:
                self.assertEqual(service.run(max_ticks=1).action, "WAIT")
                probe.assert_not_called()

    def test_shared_model_dispatch_slot_defers_without_retry(self):
        from holding.project_registry import project_model_slot
        settings = self.settings[0]
        scope = settings.project_scope
        with HoldingService.from_local_agent(settings, program=self.program, git=self.adapters[0],
                health_directory=scope.root, online=lambda: False) as service:
            service.start()
            with project_model_slot(self.settings[1].project_scope):
                outcome = service.run(max_ticks=1)
            self.assertEqual(outcome.action, "WAIT_FOR_WORKER")
            mission = service.engine.store.mission("same-id")
            self.assertEqual((mission.state, mission.failures_without_progress), ("READY",0))
            self.assertEqual(service.run(max_ticks=1).action, "QA_PENDING")

    def test_round_robin_pool_runs_local_service_while_coder_unavailable(self):
        import hashlib
        from holding.service import ProjectServicePool
        from holding.local_service import DOCUMENT_ACCEPTANCE
        from unittest.mock import patch
        local = self.registry.register(json.dumps({"schema":"project-profile/v2","kind":"local",
            "name":"project-local","workspace_dir":"local-data"}))
        settings = ServiceSettings.for_project(self.registry, local.profile.name, expected_digest=local.digest)
        scope = settings.project_scope
        raw = b'[{"id":1,"value":"offline"}]'
        (scope.workspace/"rows.json").write_bytes(raw)
        with ControlPlane.for_project(self.registry, local.profile.name, expected_digest=local.digest) as control:
            control.import_roadmap(json.dumps({"schema":"local-service-roadmap/v1",
                "project_digest":local.digest,"missions":[{"id":"same-id","operation":"document_import",
                "acceptance":[DOCUMENT_ACCEPTANCE],
                "parameters":{"id_field":"id","sources":{"rows.json":hashlib.sha256(raw).hexdigest()}}}]}),
                source="test")
            control.store.grant_local_service(frozenset({"document_import"}), expires_epoch=int(time.time())+600)
        coder = HoldingService.from_local_agent(self.settings[0], program=self.program,
            git=self.adapters[0], health_directory=self.settings[0].project_scope.root, online=lambda: False)
        document = HoldingService.from_local_services(settings)
        with ProjectServicePool((coder,document)) as pool:
            with patch.object(coder.worker._adapters["code"], "ready", return_value=False):
                first = pool.tick()
                self.assertEqual((first.project_name,first.outcome.action), ("project-one","WAIT_FOR_WORKER"))
                second = pool.tick()
                self.assertEqual((second.project_name,second.outcome.action), ("project-local","DONE"))
            third = pool.tick()
            self.assertEqual((third.project_name,third.outcome.action), ("project-one","QA_PENDING"))
            self.assertEqual(pool.tick().outcome.action, "COMPLETE")
            self.assertEqual(document.engine.store.local_service_receipt("same-id")["project_digest"], local.digest)
        with ControlPlane.for_project(self.registry, local.profile.name, expected_digest=local.digest) as control:
            self.assertFalse(control.snapshot().lease_valid)

    def test_scoped_qa_and_research_refuse_cross_project_consumers(self):
        from holding.git_journal import GitJournal
        from holding.qa_repair import QaRepairCoordinator
        from holding.qa_dispatch import ScopedQaDispatcher
        from holding.qa_scoped import ScopedDoctorRunner
        from holding.project_chat import ProjectChatCoordinator, ProjectChatError
        from holding.research_workplan import ResearchWorkplanCoordinator, WorkplanError
        from holding.research_measurement import MeasurementComparisonService, MeasurementComparisonError
        import sys

        settings = self.settings[0]
        with ControlPlane.for_project(self.registry, "project-one",
                expected_digest=settings.project_scope.digest) as control:
            store = control.store
            foreign = self.adapters[1]
            lease = DaemonLease(store.path, heartbeat=False)
            runner = ScopedDoctorRunner(foreign, Path(sys.executable).resolve())
            for call in (
                lambda: GitJournal(store, foreign, lease_owner=lease.owner),
                lambda: QaRepairCoordinator(store, foreign, lease),
                lambda: ScopedQaDispatcher(store, runner),
                lambda: runner.run_pending(store, "same-id"),
            ):
                with self.assertRaisesRegex(StoreError, "different project scopes"):
                    call()
            for cls, error, kwargs in (
                (ProjectChatCoordinator, ProjectChatError, {"config_path": self.root / "model.json"}),
                (ResearchWorkplanCoordinator, WorkplanError, {"config_path": self.root / "model.json"}),
                (MeasurementComparisonService, MeasurementComparisonError, {}),
            ):
                with self.assertRaisesRegex(error, "Repository differs"):
                    cls(store, repository="foreign/repository", **kwargs)

    def test_legacy_proof_cannot_settle_scoped_candidate(self):
        from holding.proofs import ProofVerifier, ProofError
        import hashlib
        import hmac
        settings = self.settings[0]
        with HoldingService.from_local_agent(
                settings, program=self.program, git=self.adapters[0],
                health_directory=settings.project_scope.root, online=lambda: False) as service:
            service.start()
            self.assertEqual(service.engine.tick().action, "QA_PENDING")
            store = service.engine.store
            candidate = store.mission("same-id").candidate_sha
            evidence = self.root / "legacy-evidence"
            evidence.mkdir()
            artifact = b"legacy full certification"
            (evidence / "full.json").write_bytes(artifact)
            payload = {"schema": 1, "mission_id": "same-id", "sha": candidate,
                       "verdict": "PASS", "runner": "github_certification",
                       "artifact": "full.json", "artifact_sha256": hashlib.sha256(artifact).hexdigest()}
            key = b"x" * 32
            mac = hmac.new(key, json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                          ensure_ascii=False).encode(), hashlib.sha256).hexdigest()
            (evidence / "receipt.json").write_text(json.dumps({"payload": payload, "mac": mac}))
            verifier = ProofVerifier(evidence, key)
            self.assertEqual(verifier.verify("receipt.json", mission_id="same-id", sha=candidate).verdict, "PASS")
            with self.assertRaisesRegex(ProofError, "Project-bound signed evidence"):
                verifier.apply(store, "receipt.json", mission_id="same-id")
            self.assertEqual(store.mission("same-id").state, "QA_PENDING")
            from holding.github_full_evidence import FullEvidence
            from holding.github_proof_issuer import GitHubProofIssuer
            from holding.qa_entry import run as qa_run
            from contextlib import redirect_stdout, redirect_stderr
            from io import StringIO
            from types import SimpleNamespace
            from unittest.mock import patch
            profile = settings.project_scope.profile
            signer = GitHubProofIssuer(SimpleNamespace(repo=profile.repository), key, evidence,
                                       isolation_check=lambda: True, project=profile)
            with patch("holding.github_proof_issuer.observe_full_pr",
                       return_value=FullEvidence(profile.repository, 1, candidate, 2, 3,
                                                head_branch=profile.mission_branch("same-id"))):
                issued = signer.issue(mission_id="same-id", pr_number=1, expected_sha=candidate)
            key_path = self.root / "qa.key"
            key_path.write_bytes(key)
            key_path.chmod(0o600)
            args = ["--registry-root", str(self.registry.directory),
                    "--project", profile.name, "--expected-profile-digest", profile.digest,
                    "--evidence-dir", str(evidence), "--key-file", str(key_path), "--once"]
            bad_args = list(args)
            bad_args[bad_args.index("--expected-profile-digest") + 1] = "0" * 64
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                qa_run(bad_args)
            self.assertEqual(store.mission("same-id").state, "QA_PENDING")
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(qa_run(args), 0)
            self.assertEqual(json.loads(output.getvalue())["passed"], 1)
            self.assertEqual(store.mission("same-id").state, "DONE")
            self.assertEqual(store.mission("same-id").evidence_sha, candidate)
            other = self.settings[1].project_scope.profile
            with self.assertRaisesRegex(ProofError, "another project or branch"):
                verifier.verify(issued.receipt, mission_id="same-id", sha=candidate, project=other)

    def test_suspended_scoped_service_does_not_probe_worker(self):
        from unittest.mock import patch
        settings = self.settings[0]
        with ControlPlane.for_project(self.registry, "project-one",
                expected_digest=settings.project_scope.digest) as control:
            control.store.set_paused(True)
        with HoldingService.from_local_agent(
                settings, program=self.program, git=self.adapters[0],
                health_directory=settings.project_scope.root, online=lambda: False) as service:
            with patch.object(service, "_available_operations", side_effect=AssertionError("health probe during pause")):
                service.start()
            self.assertEqual(service.engine.store.mission("same-id").state, "READY")

    def test_scoped_adapter_refuses_checkout_identity_tampering(self):
        scope = self.settings[0].project_scope
        (scope.root / "identity").write_text("wrong", encoding="ascii")
        with self.assertRaisesRegex(GitSafetyError, "identity is unsafe"):
            self.adapters[0].inspect_canonical()
        self.assertEqual(list(self.adapters[0].workspace.iterdir()), [])

    def test_cross_scope_adapter_rejected_before_agent_launch(self):
        settings = self.settings[0]
        with self.assertRaisesRegex(AgentUnavailable, "different projects"):
            HoldingService.from_local_agent(
                settings, program=self.program, git=self.adapters[1],
                health_directory=settings.project_scope.root, online=lambda: False)
        with ControlPlane.for_project(self.registry, "project-one",
                expected_digest=settings.project_scope.digest) as control:
            lease = DaemonLease(control.store.path, heartbeat=False)
            with self.assertRaisesRegex(GitSafetyError, "different project scopes"):
                AuthorizedGit(control.store, self.adapters[1], lease)
        self.assertEqual(list(self.adapters[0].workspace.iterdir()), [])
        self.assertEqual(list(self.adapters[1].workspace.iterdir()), [])



if __name__=='__main__':unittest.main()
