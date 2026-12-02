"""Read-only machine preflight used by the future Windows setup/UI.

This entrypoint reports observations, not an installation or a verified model
choice. The provisioner can act on the result in a separate authorized phase.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from .inventory import scan
from .provision_plan import make_plan
from .mission_preflight import inspect_mission
from .state_store import StoreError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas-holding-inventory")
    parser.add_argument("--install-target", required=True, type=Path)
    parser.add_argument("--plan", action="store_true",
                        help="Include the existing read-only provisioning plan")
    parser.add_argument("--state-db", type=Path,
                        help="Existing SQLite state database (mission preflight only)")
    parser.add_argument("--mission-id",
                        help="Inspect one tracked mission with --state-db and --plan")
    parser.add_argument("--online", action="store_true",
                        help="Trusted caller assumes network availability; requires --plan")
    parser.add_argument("--llmfit-report", type=Path, help="Optional pre-captured advisor JSON; never executes llmfit")
    parser.add_argument("--llmfit-report-sha256")
    parser.add_argument("--llmfit-worker")
    parser.add_argument("--llmfit-expected-worker")
    parser.add_argument("--llmfit-observed-epoch", type=int)
    parser.add_argument("--llmfit-catalogue", type=Path, help="Operator-approved exact model mapping")
    parser.add_argument("--llmfit-catalogue-sha256")
    parser.add_argument("--model-target", type=Path, help="Explicit model storage volume for advisory comparison")
    args = parser.parse_args(argv)
    advisor_args = (args.llmfit_report, args.llmfit_report_sha256, args.llmfit_worker,
                    args.llmfit_expected_worker, args.llmfit_observed_epoch)
    if any(value is not None for value in advisor_args) and (
            not args.plan or any(value is None for value in advisor_args)):
        parser.error("Advisor import requires --plan, report, SHA-256, worker identities and observation epoch")
    catalog_args = (args.llmfit_catalogue, args.llmfit_catalogue_sha256, args.model_target)
    if any(value is not None for value in catalog_args) and (
            args.llmfit_report is None or any(value is None for value in catalog_args)
            or not args.model_target.is_absolute()):
        parser.error("Catalogue comparison requires advisor report, approved catalogue SHA and absolute model target")
    if (args.state_db is None) != (args.mission_id is None):
        parser.error("--state-db and --mission-id must be supplied together")
    if args.mission_id is not None and not args.plan:
        parser.error("Mission preflight requires --plan")
    if args.state_db is not None and not args.state_db.is_absolute():
        parser.error("--state-db must be an absolute path")
    if args.online and not args.plan:
        parser.error("--online requires --plan; it is not a network health check")
    if not args.install_target.is_absolute():
        parser.error("--install-target must be an absolute path")
    try:
        report = scan(args.install_target)
    except (ValueError, OSError) as exc:
        parser.error(f"Cannot inspect installation target: {exc}")
    payload = report.as_json()
    if args.plan:
        payload = {
            "inventory": payload,
            "provision_plan": asdict(make_plan(report, online=args.online)),
            "network_available_assumed": args.online,
            "network_verification": "NOT_RUN",
            "executes_actions": False,
        }
        if args.llmfit_report is not None:
            from .llmfit_advisor import read_advice_file
            import time
            now = int(time.time())
            volume = None
            if args.model_target is not None:
                from .model_volume import inspect_model_volume
                volume = inspect_model_volume(args.model_target)
            # When reconciling an approved catalogue, keep hints even if
            # disk is tight: already-installed matching models remain usable
            # for a benchmark. The chosen model volume gates new proposals.
            advice = read_advice_file(
                args.llmfit_report, expected_sha256=args.llmfit_report_sha256,
                worker_id=args.llmfit_worker, expected_worker_id=args.llmfit_expected_worker,
                observed_epoch=args.llmfit_observed_epoch, now_epoch=now,
                minimum_context=8192, disk_free_bytes=(500 * 1024**3 if volume is not None
                                                      else report.installation_disk_free_bytes))
            payload["llmfit_advice"] = asdict(advice)
            if args.llmfit_catalogue is not None:
                from .llmfit_advisor import (AdvisorError, ProposalReport,
                                             read_reviewed_catalogue, reconcile_advice)
                try:
                    catalogue = read_reviewed_catalogue(
                        args.llmfit_catalogue, expected_sha256=args.llmfit_catalogue_sha256)
                    proposals = reconcile_advice(advice, catalogue, inventory=report,
                        volume=volume, worker_id=args.llmfit_expected_worker, now_epoch=now)
                except (AdvisorError, OSError, ValueError):
                    proposals = ProposalReport("CATALOGUE_UNAVAILABLE", args.llmfit_expected_worker)
                payload["llmfit_proposals"] = asdict(proposals)
        if args.mission_id is not None:
            try:
                payload["mission_preflight"] = asdict(
                    inspect_mission(args.state_db, args.mission_id))
            except (StoreError, OSError, ValueError) as exc:
                parser.error(f"Cannot inspect mission: {exc}")
    print(json.dumps(payload, ensure_ascii=False,
                     sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
