from __future__ import annotations

import logging

from config.models import AppConfig
from connectors.base import MarketDataConnector
from core.event_bus import AsyncEventBus
from core.models import ArbitrageSignal, ExecutionReport, Quote
from execution.base import ExecutionEngine
from services.ws_gateway import WsBroadcastGateway
from strategy.base import Strategy


class ArbitrageService:
    def __init__(
        self,
        config: AppConfig,
        connectors: list[MarketDataConnector],
        strategy: Strategy,
        execution: ExecutionEngine,
        gateway: WsBroadcastGateway,
    ) -> None:
        self._cfg = config
        self._connectors = connectors
        self._strategy = strategy
        self._execution = execution
        self._gateway = gateway
        self._bus = AsyncEventBus()
        self._logger = logging.getLogger(self.__class__.__name__)

    async def start(self) -> None:
        await self._bus.subscribe("quote", self._on_quote)
        await self._bus.subscribe("signal", self._on_signal)
        await self._bus.subscribe("report", self._on_report)

        await self._gateway.start()
        for connector in self._connectors:
            await connector.start()
        self._logger.info("Arbitrage service started with %s connectors", len(self._connectors))

    async def stop(self) -> None:
        for connector in self._connectors:
            await connector.stop()
        await self._gateway.stop()
        self._logger.info("Arbitrage service stopped")

    async def on_quote_from_connector(self, quote: Quote) -> None:
        await self._bus.publish("quote", quote)

    async def _on_quote(self, payload: object) -> None:
        quote = payload
        if not isinstance(quote, Quote):
            return

        await self._gateway.broadcast("quote", quote.to_dict())

        signals = self._strategy.on_quote(quote)
        for signal in signals:
            await self._bus.publish("signal", signal)

    async def _on_signal(self, payload: object) -> None:
        signal = payload
        if not isinstance(signal, ArbitrageSignal):
            return

        await self._gateway.broadcast("signal", signal.to_dict())

        if self._cfg.runtime.auto_execute:
            report = await self._execution.execute(signal)
            await self._bus.publish("report", report)

    async def _on_report(self, payload: object) -> None:
        report = payload
        if not isinstance(report, ExecutionReport):
            return
        await self._gateway.broadcast("report", report.to_dict())
