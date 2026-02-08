from __future__ import annotations

import uuid

from config.models import ExecutionConfig
from core.models import ArbitrageSignal, ExecutionReport, now_ms
from execution.base import ExecutionEngine


class PaperExecutionEngine(ExecutionEngine):
    def __init__(self, cfg: ExecutionConfig) -> None:
        self._order_size_usdt = cfg.order_size_usdt

    async def execute(self, signal: ArbitrageSignal) -> ExecutionReport:
        size = min(self._order_size_usdt, signal.executable_notional_usdt)
        virtual_id = uuid.uuid4().hex[:10]
        detail = (
            f"paper_order={virtual_id} buy@{signal.buy_exchange} "
            f"sell@{signal.sell_exchange} est_spread={signal.expected_spread_bps:.2f}bps"
        )
        return ExecutionReport(
            signal_symbol=signal.symbol,
            buy_exchange=signal.buy_exchange,
            sell_exchange=signal.sell_exchange,
            order_size_usdt=size,
            status="FILLED",
            detail=detail,
            ts_ms=now_ms(),
        )
