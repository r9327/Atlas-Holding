"""Trusted operation router with dynamic per-adapter readiness."""
from __future__ import annotations

from .autonomy import MISSION_OPERATIONS, Mission
from .engine import WorkerUnavailable


class OperationWorkerRouter:
    def __init__(self, adapters: dict[str, object]):
        if not adapters:
            raise ValueError("At least one trusted worker adapter is required")
        self._adapters: dict[str, object] = {}
        for operation, adapter in adapters.items():
            self.add(operation, adapter)

    @staticmethod
    def _valid(operation: str, adapter: object) -> bool:
        return (operation in MISSION_OPERATIONS and callable(adapter)
                and callable(getattr(adapter, "ready", None)))

    def add(self, operation: str, adapter: object) -> None:
        if not self._valid(operation, adapter) or operation in self._adapters:
            raise ValueError("Invalid or duplicate trusted worker adapter")
        self._adapters[operation] = adapter

    def available_operations(self, *, demand: frozenset[str] | None = None) -> frozenset[str]:
        if demand is not None and (type(demand) is not frozenset
                                   or not demand <= MISSION_OPERATIONS):
            raise ValueError("Invalid trusted operation demand")
        available = set()
        observed: dict[int, bool] = {}
        for operation, adapter in self._adapters.items():
            if demand is not None and operation not in demand:
                continue
            try:
                # The same adapter may implement multiple capabilities.
                key = id(adapter)
                if key not in observed:
                    observed[key] = adapter.ready() is True
                if observed[key]:
                    available.add(operation)
            except Exception:
                observed[id(adapter)] = False
        return frozenset(available)

    def ready(self) -> bool:
        return bool(self.available_operations())

    def __call__(self, mission: Mission) -> object:
        if not isinstance(mission, Mission):
            raise TypeError("Expected a persisted mission")
        adapter = self._adapters.get(mission.operation)
        if adapter is None:
            raise WorkerUnavailable("TRUSTED_ROLE_UNAVAILABLE")
        try:
            ready = adapter.ready() is True
        except Exception:
            ready = False
        if not ready:
            raise WorkerUnavailable("TRUSTED_ROLE_NOT_READY")
        return adapter(mission)
