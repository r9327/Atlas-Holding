"""The installer can query an inventory without modifying the target."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from holding import inventory as inv
from holding.inventory_cli import main


class InventoryCliTests(unittest.TestCase):
    def test_json_preflight_exposes_real_statuses(self):
        snapshot = inv.Inventory(
            os_name="Windows", os_architecture="AMD64", cpu_threads=16,
            ram_total_bytes=32 * 1024**3, installation_disk_free_bytes=100 * 1024**3,
            git=inv.Component("FOUND_VALID", "C:/Git/git.exe", "git version 2"),
            python=inv.Component("FOUND_VALID", "C:/Holding/python.exe", "3.13"),
            ollama=inv.Component("NOT_FOUND"), opencode=inv.Component("NOT_FOUND"),
            models=(), gpu="RTX 3060 Ti", vram_total_bytes=8 * 1024**3,
            vram_free_bytes=6 * 1024**3,
        )
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "next-volume"
            output = StringIO()
            with patch("holding.inventory_cli.scan", return_value=snapshot) as detector:
                with redirect_stdout(output):
                    self.assertEqual(main(["--install-target", str(target)]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["ollama"]["status"], "NOT_FOUND")
        self.assertEqual(result["gpu"], "RTX 3060 Ti")
        self.assertEqual(result["models"], [])
        detector.assert_called_once_with(target)

    def test_relative_path_rejected_before_probe(self):
        with patch("holding.inventory_cli.scan") as detector:
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(["--install-target", "relative/path"])
            detector.assert_not_called()

    def test_plan_explains_stopped_service_without_reinstalling(self):
        snapshot = inv.Inventory(
            os_name="Windows", os_architecture="AMD64", cpu_threads=16,
            ram_total_bytes=32 * 1024**3, installation_disk_free_bytes=100 * 1024**3,
            git=inv.Component("FOUND_VALID"), python=inv.Component("FOUND_VALID"),
            ollama=inv.Component(
                "FOUND_BROKEN", reason="Ollama installed but local API is not healthy"),
            opencode=inv.Component("FOUND_VALID"), models=(), gpu="",
            vram_total_bytes=None, vram_free_bytes=None,
        )
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "unused-target"
            with patch("holding.inventory_cli.scan", return_value=snapshot):
                output = StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(["--install-target", str(target), "--plan"]), 0)
                self.assertFalse(target.exists())
        result = json.loads(output.getvalue())
        self.assertEqual(result["provision_plan"]["state"], "SERVICE_START_REQUIRED")
        actions = {item["name"]: item["action"]
                   for item in result["provision_plan"]["actions"]}
        self.assertEqual(actions["ollama"], "START_SERVICE")
        self.assertEqual(actions["coding_model"], "INVENTORY_PENDING_SERVICE")
        self.assertEqual(result["network_verification"], "NOT_RUN")
        self.assertFalse(result["executes_actions"])
        self.assertTrue(result["provision_plan"]["model_validation_required"])

    def test_online_assumption_is_not_a_connectivity_or_model_certificate(self):
        snapshot = inv.Inventory(
            "Windows", "AMD64", 16, 32 * 1024**3, 100 * 1024**3,
            inv.Component("FOUND_VALID"), inv.Component("FOUND_VALID"),
            inv.Component("NOT_FOUND"), inv.Component("FOUND_VALID"), (), "", None, None,
        )
        with tempfile.TemporaryDirectory() as folder, \
             patch("holding.inventory_cli.scan", return_value=snapshot):
            for flags, expected in (([], "BLOCKED"), (["--online"], "PROVISIONING_REQUIRED")):
                with self.subTest(flags=flags):
                    output = StringIO()
                    with redirect_stdout(output):
                        main(["--install-target", folder, "--plan", *flags])
                    result = json.loads(output.getvalue())
                    self.assertEqual(result["provision_plan"]["state"], expected)
                    self.assertEqual(result["network_verification"], "NOT_RUN")
                    self.assertTrue(result["provision_plan"]["model_validation_required"])

    def test_optional_llmfit_report_does_not_change_provisioning(self):
        import hashlib
        import time
        snapshot = inv.Inventory(
            "Windows", "AMD64", 16, 32 * 1024**3, 100 * 1024**3,
            inv.Component("FOUND_VALID"), inv.Component("FOUND_VALID"),
            inv.Component("NOT_FOUND"), inv.Component("FOUND_VALID"), (), "", None, None)
        with tempfile.TemporaryDirectory() as folder, patch(
                "holding.inventory_cli.scan", return_value=snapshot):
            path = Path(folder) / "advisor.json"
            raw = json.dumps({
                "system":{"total_ram_gb":32,"available_ram_gb":24,"cpu_cores":8,
                          "gpu_vram_gb":8,"gpu_available_gb":6},
                "models":[{"name":"Qwen/Example","best_quant":"Q4_K_M","fit_level":"good",
                           "effective_context_length":16384,"disk_size_gb":5,"score":80,
                           "memory_required_gb":6,"memory_available_gb":8,
                           "verify_command":"never execute this"}]}).encode()
            path.write_bytes(raw)
            flags = ["--llmfit-report",str(path),"--llmfit-report-sha256",hashlib.sha256(raw).hexdigest(),
                     "--llmfit-worker","pc-one","--llmfit-expected-worker","pc-one",
                     "--llmfit-observed-epoch",str(int(time.time()))]
            def invoke(extra):
                output = StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(["--install-target",folder,"--plan",*extra]),0)
                return json.loads(output.getvalue())
            original = invoke([])
            advice = invoke(flags)
            self.assertEqual(advice.pop("llmfit_advice")["hints"][0]["catalog_name"],"Qwen/Example")
            self.assertEqual(advice,original)
            flags[7] = "pc-two"
            self.assertEqual(invoke(flags)["llmfit_advice"]["status"],"ADVISOR_UNAVAILABLE")

    def test_llmfit_rejects_bad_json_and_excludes_unsafe_estimates(self):
        from holding.llmfit_advisor import parse_advice, AdvisorError
        system = {"total_ram_gb":32,"available_ram_gb":24,"cpu_cores":8}
        model = {"name":"Qwen/Example","best_quant":"Q4_K_M","fit_level":"good",
                 "effective_context_length":16384,"disk_size_gb":5,"score":80,
                 "memory_required_gb":6,"memory_available_gb":8}
        context = dict(worker_id="pc-one",expected_worker_id="pc-one",observed_epoch=100,
                       now_epoch=101,minimum_context=8192,disk_free_bytes=10_000_000_000)
        def parse(rows, **changes):
            return parse_advice(json.dumps({"system":system,"models":rows}).encode(),**{**context,**changes})
        self.assertEqual(len(parse([model]).hints),1)
        for changes in ({"fit_level":"too_tight"},{"effective_context_length":4096},
                        {"disk_size_gb":20},{"memory_required_gb":9},{"best_quant":None}):
            self.assertEqual(parse([{**model,**changes}]).hints,())
        for changes in ({"score":float("nan")},{"fit_level":"unknown"},{"name":"../escape"}):
            with self.assertRaises(AdvisorError):
                parse([{**model,**changes}])
        with self.assertRaises(AdvisorError):
            parse([model],now_epoch=1000)
        with self.assertRaises(AdvisorError):
            parse([model],expected_worker_id="pc-two")

    def test_llmfit_runner_requires_isolation_and_pins(self):
        from holding.llmfit_advisor import run_advisor, VERSION
        from holding.mcp_local_inventory import PinnedLocalPlugin
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            path = root / "llmfit.exe"
            path.write_bytes(b"fixture")
            pin = PinnedLocalPlugin("llmfit",VERSION,path,hashlib.sha256(b"fixture").hexdigest())
            with patch("holding.llmfit_advisor.run_bounded") as runner:
                denied = run_advisor(pin,worker_id="pc-one",cwd=root,minimum_context=8192,
                                     disk_free_bytes=10**10,isolation_check=lambda:False)
                self.assertEqual(denied.status,"ADVISOR_UNAVAILABLE")
                runner.assert_not_called()
                path.write_bytes(b"changed")
                result = run_advisor(pin,worker_id="pc-one",cwd=root,minimum_context=8192,
                                     disk_free_bytes=10**10,isolation_check=lambda:True)
                self.assertEqual(result.status,"ADVISOR_UNAVAILABLE")
                runner.assert_not_called()
                path.write_bytes(b"fixture")
                from holding.bounded_process import ProcessResult
                runner.return_value = ProcessResult(0,json.dumps({
                    "system":{"total_ram_gb":32,"available_ram_gb":24,"cpu_cores":8},
                    "models":[{"name":"Qwen/Example","best_quant":"Q4_K_M",
                              "fit_level":"good","effective_context_length":16384,
                              "disk_size_gb":5,"score":80,"memory_required_gb":6,
                              "memory_available_gb":8,"verify_command":"untrusted"}]}).encode(),
                    b"secret stderr")
                with patch.dict("os.environ",{"GITHUB_TOKEN":"sensitive","HF_TOKEN":"sensitive"}):
                    report = run_advisor(pin,worker_id="pc-one",cwd=root,minimum_context=8192,
                                         disk_free_bytes=10**10,isolation_check=lambda:True)
                self.assertEqual(report.status,"ADVISORY_ONLY")
                self.assertFalse(report.can_select or report.can_provision)
                argv = runner.call_args.args[0]
                self.assertEqual(argv,(str(path),"--no-dashboard","--json","recommend",
                                       "--codes","--use-case","coding","--limit","5"))
                self.assertNotIn("GITHUB_TOKEN",runner.call_args.kwargs["environment"])
                self.assertNotIn("HF_TOKEN",runner.call_args.kwargs["environment"])
                self.assertNotIn("secret",repr(report))
                self.assertNotIn("untrusted",repr(report))

    def test_online_without_plan_rejected_before_probe(self):
        with patch("holding.inventory_cli.scan") as detector:
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(["--install-target", str(Path.cwd()), "--online"])
            detector.assert_not_called()


if __name__ == "__main__":
    unittest.main()
