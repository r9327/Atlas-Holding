"""Text compatibility adapter for the canonical bounded process runner.

Read-only inventory probes keep their public exception and output contract.
The shared runner owns process containment, deadlines and byte capture.
"""
from __future__ import annotations

from pathlib import Path
import subprocess

from .bounded_process import BoundedProcessError, BoundedProcessTimeout, run_bounded


class ProbeProcessError(OSError):
    """The probe could not be completed within its verified boundary."""


def run_probe(argv: list[str], *, environment: dict[str, str],
              timeout: float, max_output_bytes: int = 32 * 1024
              ) -> subprocess.CompletedProcess[str]:
    if (type(argv) is not list or not argv or type(timeout) not in (int, float)
            or not 0.05 <= timeout <= 3600):
        raise ValueError("Invalid probe configuration")
    if type(max_output_bytes) is not int or not 1024 <= max_output_bytes <= 1024 * 1024:
        raise ValueError("Invalid maximum probe output")
    try:
        result = run_bounded(tuple(argv), cwd=Path.cwd().resolve(),
                             environment=environment, timeout_seconds=timeout,
                             stdout_limit=max_output_bytes, stderr_limit=max_output_bytes)
    except BoundedProcessTimeout as exc:
        raise subprocess.TimeoutExpired(argv, timeout) from exc
    except BoundedProcessError as exc:
        raise ProbeProcessError(str(exc)) from exc
    return subprocess.CompletedProcess(
        argv, result.returncode, result.stdout.decode("utf-8", errors="replace"),
        result.stderr.decode("utf-8", errors="replace"))
