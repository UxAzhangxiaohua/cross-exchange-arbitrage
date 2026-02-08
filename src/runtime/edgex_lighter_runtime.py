from __future__ import annotations

import asyncio
import logging
import signal
import time
from decimal import Decimal

from analytics.spread_engine import EdgeXLighterSpreadEngine
from config.edgex_lighter import EdgeXLighterAppConfig
from execution.maker_taker import MakerTakerExecutor
from observability.latency import LatencyCollector
from risk.position_guard import PositionRiskGuard, PositionState
from services.ws_gateway import WsBroadcastGateway
from venues.edgex import EdgeXVenueAdapter
from venues.lighter import LighterVenueAdapter


class EdgeXLighterRuntime:
    def __init__(self, cfg: EdgeXLighterAppConfig) -> None:
        self._cfg = cfg
        self._logger = logging.getLogger(self.__class__.__name__)
        self._stop = asyncio.Event()

        self._gateway = WsBroadcastGateway(cfg.ws_gateway.host, cfg.ws_gateway.port)
        self._latency = LatencyCollector(window_size=cfg.observability.latency_window_size)

        self._edgex = EdgeXVenueAdapter(
            symbol=cfg.venues_edgex.symbol,
            contract_id=str(cfg.venues_edgex.contract_id or ""),
            tick_size=Decimal(cfg.venues_edgex.tick_size),
            base_url=cfg.venues_edgex.base_url,
            ws_url=cfg.venues_edgex.ws_url,
        )

        self._lighter = LighterVenueAdapter(
            symbol=cfg.venues_lighter.symbol,
            market_index=cfg.venues_lighter.market_index,
            stream_url=cfg.venues_lighter.stream_url,
            base_url=cfg.venues_lighter.base_url,
            base_amount_multiplier=cfg.venues_lighter.base_amount_multiplier,
            price_multiplier=cfg.venues_lighter.price_multiplier,
        )

        self._signal_engine = EdgeXLighterSpreadEngine(
            long_threshold=Decimal(cfg.analytics.long_threshold),
            short_threshold=Decimal(cfg.analytics.short_threshold),
            min_signal_interval_ms=cfg.analytics.min_signal_interval_ms,
        )

        self._risk_state = PositionState()
        self._risk_guard = PositionRiskGuard(
            max_abs_position=Decimal(cfg.risk.max_abs_position),
            max_net_exposure=Decimal(cfg.risk.max_net_exposure),
        )

        self._executor = MakerTakerExecutor(
            maker_venue=self._edgex,
            hedge_venue=self._lighter,
            risk_guard=self._risk_guard,
            position_state=self._risk_state,
            order_size=Decimal(cfg.execution.order_size),
            maker_tick_size=Decimal(cfg.venues_edgex.tick_size),
            hedge_slippage_bps=Decimal(cfg.execution.hedge_slippage_bps),
            fill_timeout_sec=cfg.execution.maker_fill_timeout_sec,
            cancel_on_timeout=cfg.execution.cancel_on_timeout,
            latency=self._latency,
        )

    async def run(self) -> None:
        await self._gateway.start()
        await self._edgex.connect()
        await self._lighter.connect()

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, self._stop.set)
            except NotImplementedError:
                pass

        self._logger.info("EdgeX-Lighter runtime started")
        latency_task = asyncio.create_task(self._latency_loop())

        try:
            await self._main_loop()
        finally:
            latency_task.cancel()
            await asyncio.gather(latency_task, return_exceptions=True)
            await self._lighter.disconnect()
            await self._edgex.disconnect()
            await self._gateway.stop()
            self._logger.info("EdgeX-Lighter runtime stopped")

    async def _main_loop(self) -> None:
        while not self._stop.is_set():
            edgex_bbo = self._edgex.latest_top_of_book()
            lighter_bbo = self._lighter.latest_top_of_book()

            if not edgex_bbo or not lighter_bbo:
                await asyncio.sleep(0.02)
                continue

            now_ms = int(time.time() * 1000)
            ws_to_parse_ms = now_ms - min(edgex_bbo.ts_local_ms, lighter_bbo.ts_local_ms)
            self._latency.observe("ws_message_to_parsed", float(ws_to_parse_ms))

            await self._gateway.broadcast("bbo.edgex", edgex_bbo.to_dict())
            await self._gateway.broadcast("bbo.lighter", lighter_bbo.to_dict())

            signal_start = int(time.time() * 1000)
            signal_obj = self._signal_engine.evaluate(edgex_bbo, lighter_bbo, now_ms)
            self._latency.observe("parsed_to_signal", float(int(time.time() * 1000) - signal_start))

            if signal_obj is None:
                await asyncio.sleep(0.01)
                continue

            await self._gateway.broadcast("signal", signal_obj.to_dict())
            outcome = await self._executor.execute(signal_obj)
            await self._gateway.broadcast("execution", outcome.to_dict())
            await self._gateway.broadcast(
                "risk.position",
                {
                    "maker_position": str(self._risk_state.maker_position),
                    "hedge_position": str(self._risk_state.hedge_position),
                    "net_position": str(self._risk_state.net_position),
                },
            )

            await asyncio.sleep(0.01)

    async def _latency_loop(self) -> None:
        while not self._stop.is_set():
            await asyncio.sleep(self._cfg.observability.emit_interval_sec)
            snapshots = self._latency.snapshot()
            for item in snapshots:
                await self._gateway.broadcast(
                    "latency",
                    {
                        "stage": item.stage,
                        "p50_ms": item.p50_ms,
                        "p95_ms": item.p95_ms,
                        "p99_ms": item.p99_ms,
                        "samples": item.samples,
                    },
                )
