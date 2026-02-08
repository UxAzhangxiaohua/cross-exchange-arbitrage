from __future__ import annotations

import abc

from core.models import ArbitrageSignal, ExecutionReport


class ExecutionEngine(abc.ABC):
    @abc.abstractmethod
    async def execute(self, signal: ArbitrageSignal) -> ExecutionReport:
        raise NotImplementedError
