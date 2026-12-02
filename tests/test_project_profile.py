import copy
import json
import unittest

from holding.project_profile import InvalidProjectProfile, ProjectProfile, load_profile


BASE = {
    "schema": "project-profile/v1",
    "name": "example-python",
    "repository": "example/python-project",
    "branch": "feature/candidate-1",
    "checkout_dir": "project-worktree",
    "commands": {"test": ["python", "-m", "unittest", "discover", "-s", "tests"]},
    "adapters": ["doctor", "graphify"],
}


class ProjectProfileTests(unittest.TestCase):
    def test_roundtrip_canonical_and_digest(self):
        profile = load_profile(json.dumps(BASE))
        self.assertEqual(profile.repository, BASE["repository"])
        self.assertEqual(profile.digest, ProjectProfile.parse(profile.canonical_dict()).digest)
        clone = copy.deepcopy(BASE)
        clone["adapters"] = ["graphify", "doctor"]
        self.assertEqual(profile.digest, ProjectProfile.parse(clone).digest)

    def test_refuse_bad_schema_and_extra_field(self):
        for change in ({"schema": "other"}, {"surprise": 1}):
            with self.subTest(change=change):
                with self.assertRaises(InvalidProjectProfile):
                    ProjectProfile.parse({**BASE, **change})

    def test_refuse_unsafe_branches(self):
        for branch in ("main", "master", "../../x", "a//b", "a.lock", "a@{b", "bad\\ref"):
            with self.subTest(branch=branch):
                with self.assertRaises(InvalidProjectProfile):
                    ProjectProfile.parse({**BASE, "branch": branch})

    def test_refuse_directory_traversal_and_bad_repository(self):
        for path in ("../other", "C:\\temp", "folder/other", "..", "_bad"):
            with self.subTest(path=path):
                with self.assertRaises(InvalidProjectProfile):
                    ProjectProfile.parse({**BASE, "checkout_dir": path})
        with self.assertRaises(InvalidProjectProfile):
            ProjectProfile.parse({**BASE, "repository": "../../other"})

    def test_refuse_command_shell_string_and_control_characters(self):
        for command in ("python -m unittest", ["python", "-c", "print(1)\nshutdown"], []):
            with self.subTest(command=command):
                with self.assertRaises(InvalidProjectProfile):
                    ProjectProfile.parse({**BASE, "commands": {"test": command}})

    def test_refuse_unknown_or_repeated_adapter(self):
        for adapters in (["other"], ["doctor", "doctor"]):
            with self.assertRaises(InvalidProjectProfile):
                ProjectProfile.parse({**BASE, "adapters": adapters})

    def test_refuse_too_large_or_invalid_json(self):
        for data in ("not json", "{" * 70_000):
            with self.assertRaises(InvalidProjectProfile):
                load_profile(data)

    def test_parse_never_executes_command(self):
        profile = ProjectProfile.parse({**BASE, "commands": {"build": ["this-does-not-exist", "--flag"]}})
        self.assertEqual(dict(profile.commands)["build"][0], "this-does-not-exist")

    def test_local_profile_roundtrip_without_git_authority(self):
        raw = {"schema": "project-profile/v2", "kind": "local",
               "name": "research-lab", "workspace_dir": "lab-data"}
        profile = load_profile(json.dumps(raw))
        self.assertEqual(profile.kind, "local")
        self.assertIsNone(profile.repository)
        self.assertIsNone(profile.branch)
        self.assertEqual(profile.commands, ())
        self.assertEqual(profile.adapters, ())
        self.assertEqual(profile.canonical_dict(), raw)
        self.assertEqual(profile.digest, ProjectProfile.parse(raw).digest)
        for changes in ({"repository": "example/fake"}, {"commands": {}},
                        {"workspace_dir": "../other"}, {"workspace_dir": "nul"},
                        {"kind": "git"}, {"adapters": []}):
            with self.subTest(changes=changes):
                with self.assertRaises(InvalidProjectProfile):
                    ProjectProfile.parse({**raw, **changes})

    def test_duplicate_json_keys_and_utf8_budget_are_rejected(self):
        with self.assertRaisesRegex(InvalidProjectProfile, "duplicate"):
            load_profile(json.dumps(BASE).replace('"name":', '"name": "other", "name":', 1))
        oversized = dict(BASE, commands={"test": ["é" * 4096] * 16})
        with self.assertRaisesRegex(InvalidProjectProfile, "not bounded"):
            load_profile(json.dumps(oversized, ensure_ascii=False))


class GenericCertificationTests(unittest.TestCase):
    def setUp(self):
        from datetime import datetime, timezone
        self.raw = {**BASE, "schema": "project-profile/v3", "adapters": [],
                    "certification": {
                        "workflow": ".github/workflows/full.yml",
                        "job": "Full validation",
                        "required_steps": ["Checkout exact SHA", "Run trusted gate"],
                        "required_checks": {"Policy validation": ".github/workflows/policy.yml"},
                        "protected_blobs": {".github/workflows/full.yml": "1" * 40,
                                            "tools/gate.py": "2" * 40,
                                            ".github/workflows/policy.yml": "3" * 40},
                    }}
        self.profile = ProjectProfile.parse(self.raw)
        self.sha = "a" * 40
        self.branch = self.profile.mission_branch("task")
        self.now = datetime.now(timezone.utc)
        self.stamp = self.now.isoformat()
        repo = self.profile.repository
        self.pull = {"number": 7, "state": "open", "draft": False, "merged": False,
                     "head": {"sha": self.sha, "ref": self.branch, "repo": {"full_name": repo}},
                     "base": {"ref": "main", "repo": {"full_name": repo}}}
        self.run = {"id": 8, "head_sha": self.sha, "head_branch": self.branch,
                    "event": "pull_request", "status": "completed", "conclusion": "success",
                    "repository": {"full_name": repo}, "path": self.profile.certification.workflow,
                    "created_at": self.stamp, "updated_at": self.stamp}
        self.jobs = [{"id": 9, "run_id": 8, "head_sha": self.sha, "name": "Full validation",
                      "status": "completed", "conclusion": "success",
                      "steps": [{"name": name, "status": "completed", "conclusion": "success"}
                                for name in self.profile.certification.required_steps]}]
        self.checks = [{"id": 20, "name": "Policy validation", "head_sha": self.sha, "status": "completed",
                        "conclusion": "success", "app": {"slug": "github-actions"},
                        "details_url": f"https://github.com/{repo}/actions/runs/21/job/22",
                        "completed_at": self.stamp}]
        self.check_run = {**self.run, "id": 21, "run_attempt": 1,
                          "path": ".github/workflows/policy.yml"}
        self.check_job = {**self.jobs[0], "id": 22, "run_id": 21, "run_attempt": 1,
                          "name": "Policy validation",
                          "check_run_url": f"https://api.github.com/repos/{repo}/check-runs/20"}
        self.pins = dict(self.profile.certification.protected_blobs)

    def test_roundtrip_and_atlas_cannot_downgrade(self):
        self.assertEqual(self.profile, ProjectProfile.parse(self.profile.canonical_dict()))
        self.assertNotEqual(self.profile.digest, ProjectProfile.parse(BASE).digest)
        for changes in ({"repository": "r9327/Dof-Atlas"}, {"adapters": ["doctor"]},
                        {"commands": {"build": ["python"]}}):
            with self.assertRaises(InvalidProjectProfile):
                ProjectProfile.parse({**self.raw, **changes})
        for changes in ({"required_steps": []}, {"required_checks": ["Full validation"]},
                        {"protected_blobs": {"tools/gate.py": "2" * 40}},
                        {"workflow": "../full.yml"}):
            with self.assertRaises(InvalidProjectProfile):
                ProjectProfile.parse({**self.raw, "certification": {
                    **self.raw["certification"], **changes}})

    def client(self, *, extra_runs=(), moved=False, altered=False):
        case = self
        class Client:
            repo = case.profile.repository
            reads = 0

            def get(self, route):
                if route == "pulls/7":
                    self.reads += 1
                    pull = copy.deepcopy(case.pull)
                    if moved and self.reads > 1:
                        pull["head"]["sha"] = "b" * 40
                    return pull
                if route.startswith("contents/"):
                    path, ref = route[len("contents/"):].split("?ref=")
                    return {"sha": "3" * 40 if altered and ref == "main" else case.pins[path]}
                if route.startswith("actions/workflows/full.yml/runs?"):
                    rows = [case.run, *extra_runs]
                    return {"total_count": len(rows), "workflow_runs": rows}
                if route.startswith("commits/"):
                    return {"total_count": len(case.checks), "check_runs": case.checks}
                if route == "actions/runs/21":
                    return case.check_run
                if route == "actions/jobs/22":
                    return case.check_job
                if route.startswith("actions/runs/8/jobs?"):
                    return {"total_count": len(case.jobs), "jobs": case.jobs}
                raise AssertionError(route)
        return Client()

    def test_generic_observation_to_signed_receipt(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from holding.github_proof_issuer import GitHubProofIssuer
        from holding.proofs import ProofVerifier, ProofError
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            key = b"k" * 32
            issued = GitHubProofIssuer(self.client(), key, root, isolation_check=lambda: True,
                                      project=self.profile).issue(
                mission_id="task", pr_number=7, expected_sha=self.sha)
            payload = json.loads((root / issued.receipt).read_text())["payload"]
            self.assertEqual(payload["certification_digest"], self.profile.certification.digest)
            verifier = ProofVerifier(root, key)
            self.assertEqual(verifier.verify(issued.receipt, mission_id="task",
                                            sha=self.sha, project=self.profile).verdict, "PASS")
            with self.assertRaises(ProofError):
                verifier.verify(issued.receipt, mission_id="task", sha=self.sha,
                                project=ProjectProfile.parse({**BASE, "adapters": []}))

    def test_observation_rejects_stale_or_incomplete_evidence(self):
        from holding.github_full_evidence import GitHubEvidenceError, observe_full_pr
        def observe(client):
            return observe_full_pr(client, 7, now=self.now, contract=self.profile.certification)
        self.assertEqual(observe(self.client()).contract_digest, self.profile.certification.digest)
        for client in (self.client(moved=True), self.client(altered=True),
                       self.client(extra_runs=({**self.run, "id": 10, "conclusion": "failure"},))):
            with self.assertRaises(GitHubEvidenceError):
                observe(client)
        self.jobs[0]["steps"][1]["conclusion"] = "skipped"
        with self.assertRaises(GitHubEvidenceError):
            observe(self.client())
        self.jobs[0]["steps"][1]["conclusion"] = "success"
        self.checks.append(dict(self.checks[0]))
        with self.assertRaises(GitHubEvidenceError):
            observe(self.client())
        self.checks.pop()
        self.check_run["path"] = ".github/workflows/forged.yml"
        with self.assertRaises(GitHubEvidenceError):
            observe(self.client())


if __name__ == "__main__":
    unittest.main()
