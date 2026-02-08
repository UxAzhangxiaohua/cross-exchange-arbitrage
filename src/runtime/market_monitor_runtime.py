from __future__ import annotations

import asyncio
import json
import logging
import signal
import time
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from analytics.market_view_models import FundingRate, MarketBbo
from analytics.monitor_calculators import compute_pairwise_funding_diffs, compute_pairwise_spreads
from services.static_http import StaticHttpServer
from services.ws_gateway import WsBroadcastGateway
from venues.market_collectors import (
    BinanceBboCollector,
    BinanceFundingCollector,
    EdgeXBboCollector,
    EdgeXFundingCollector,
    EdgeXTickerBboCollector,
    LighterBboCollector,
    LighterFundingCollector,
    OkxBboCollector,
    OkxFundingCollector,
)

if TYPE_CHECKING:
    from config.monitor_dashboard import MonitorDashboardConfig


def now_ms() -> int:
    return int(time.time() * 1000)


class MarketMonitorRuntime:
    def __init__(self, cfg: MonitorDashboardConfig) -> None:
        self._cfg = cfg
        self._logger = logging.getLogger(self.__class__.__name__)
        self._stop = asyncio.Event()
        self._symbols = [symbol.upper() for symbol in cfg.general.symbols]
        self._fees_taker_bps = {key.lower(): value for key, value in cfg.fees.taker_bps.items()}

        self._bbo_by_symbol_exchange: dict[str, dict[str, MarketBbo]] = {symbol: {} for symbol in self._symbols}
        self._funding_by_symbol_exchange: dict[str, dict[str, FundingRate]] = {symbol: {} for symbol in self._symbols}
        self._last_bbo_ts: dict[str, int] = {}
        self._last_funding_ts: dict[str, int] = {}

        self._gateway = WsBroadcastGateway(cfg.ws_gateway.host, cfg.ws_gateway.port)
        self._http_server: StaticHttpServer | None = None
        if cfg.http.enabled:
            web_root = Path(__file__).resolve().parents[2] / "web"
            self._http_server = StaticHttpServer(cfg.http.host, cfg.http.port, str(web_root))

        self._collectors = self._build_collectors()

    async def run(self) -> None:
        await self._gateway.start()
        if self._http_server is not None:
            self._http_server.start()

        for collector in self._collectors:
            await collector.start()

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, self._stop.set)
            except NotImplementedError:
                pass

        self._logger.info("Market monitor runtime started: symbols=%s", ",".join(self._symbols))

        try:
            while not self._stop.is_set():
                await self._publish_snapshot()
                await asyncio.sleep(self._cfg.general.snapshot_interval_ms / 1000)
        finally:
            for collector in self._collectors:
                await collector.stop()
            if self._http_server is not None:
                self._http_server.stop()
            await self._gateway.stop()
            self._logger.info("Market monitor runtime stopped")

    def _build_collectors(self) -> list:
        collectors = []
        ex = self._cfg.exchanges
        lighter_market_indices = dict(ex.lighter.market_indices)
        discovered_lighter_indices = self._discover_lighter_market_indices()

        for symbol in self._symbols:
            discovered = discovered_lighter_indices.get(symbol)
            if discovered is None:
                continue
            configured = lighter_market_indices.get(symbol)
            if configured != discovered:
                self._logger.warning(
                    "lighter market index override for %s: config=%s discovered=%s",
                    symbol,
                    configured,
                    discovered,
                )
                lighter_market_indices[symbol] = discovered

        for symbol in self._symbols:
            binance_bbo = ex.binance.bbo_symbols.get(symbol)
            binance_funding = ex.binance.funding_symbols.get(symbol)
            okx_bbo = ex.okx.bbo_inst_ids.get(symbol)
            okx_funding = ex.okx.funding_inst_ids.get(symbol)
            lighter_market_index = lighter_market_indices.get(symbol)
            edgex_contract_id = ex.edgex.contract_ids.get(symbol, "").strip()

            if binance_bbo:
                collectors.append(BinanceBboCollector(binance_bbo, symbol, self._on_bbo))
            if binance_funding:
                collectors.append(BinanceFundingCollector(binance_funding, symbol, self._on_funding))

            if okx_bbo:
                collectors.append(OkxBboCollector(okx_bbo, symbol, self._on_bbo))
            if okx_funding:
                collectors.append(OkxFundingCollector(okx_funding, symbol, self._on_funding))

            if lighter_market_index is not None:
                collectors.append(LighterBboCollector(lighter_market_index, symbol, self._on_bbo))
                collectors.append(LighterFundingCollector(lighter_market_index, symbol, self._on_funding))

            collectors.append(EdgeXFundingCollector(symbol, self._on_funding))
            if edgex_contract_id and not edgex_contract_id.upper().startswith("REPLACE"):
                collectors.append(EdgeXBboCollector(edgex_contract_id, symbol, self._on_bbo))
            else:
                collectors.append(EdgeXTickerBboCollector(symbol, self._on_bbo))
                self._logger.warning("edgeX depth BBO disabled for %s: using ticker fallback", symbol)

        return collectors

    def _discover_lighter_market_indices(self) -> dict[str, int]:
        base_url = self._cfg.exchanges.lighter.base_url.rstrip("/")
        endpoint = f"{base_url}/api/v1/orderBooks"
        try:
            request = urllib.request.Request(endpoint, headers={"accept": "application/json"})
            with urllib.request.urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            self._logger.warning("lighter market discovery failed: %s", exc)
            return {}

        discovered: dict[str, int] = {}
        for item in payload.get("order_books", []):
            symbol = str(item.get("symbol", "")).upper()
            market_id = item.get("market_id")
            if not symbol or market_id is None:
                continue
            try:
                discovered[symbol] = int(market_id)
            except Exception:
                continue
        return discovered

    async def _on_bbo(self, bbo: MarketBbo) -> None:
        symbol = bbo.symbol.upper()
        if symbol not in self._bbo_by_symbol_exchange:
            return
        self._bbo_by_symbol_exchange[symbol][bbo.exchange] = bbo
        self._last_bbo_ts[f"{symbol}:{bbo.exchange}"] = now_ms()

    async def _on_funding(self, funding: FundingRate) -> None:
        symbol = funding.symbol.upper()
        if symbol not in self._funding_by_symbol_exchange:
            return
        self._funding_by_symbol_exchange[symbol][funding.exchange] = funding
        self._last_funding_ts[f"{symbol}:{funding.exchange}"] = now_ms()

    async def _publish_snapshot(self) -> None:
        current_ts = now_ms()
        symbols_payload: dict[str, dict] = {}

        for symbol in self._symbols:
            bbo_map = self._bbo_by_symbol_exchange.get(symbol, {})
            funding_map = self._funding_by_symbol_exchange.get(symbol, {})

            spreads = compute_pairwise_spreads(bbo_map, taker_fees_bps=self._fees_taker_bps)
            funding_diffs = compute_pairwise_funding_diffs(funding_map, positive_only=True)

            stale = {}
            for exchange in sorted({*bbo_map.keys(), *funding_map.keys()}):
                stale[f"{exchange}"] = {
                    "bbo_age_ms": current_ts - self._last_bbo_ts.get(f"{symbol}:{exchange}", current_ts),
                    "funding_age_ms": current_ts - self._last_funding_ts.get(f"{symbol}:{exchange}", current_ts),
                }

            symbols_payload[symbol] = {
                "bbo": {exchange: item.to_dict() for exchange, item in bbo_map.items()},
                "funding": {exchange: item.to_dict() for exchange, item in funding_map.items()},
                "max_spread": spreads[0].to_dict() if spreads else None,
                "max_funding_diff": funding_diffs[0].to_dict() if funding_diffs else None,
                "stale": stale,
            }

        payload = {
            "ts_ms": current_ts,
            "symbols": symbols_payload,
            "default_symbol": self._cfg.general.default_symbol.upper(),
            "fees_taker_bps": self._fees_taker_bps,
            "meta": {
                "ws_url": f"ws://{self._cfg.ws_gateway.host}:{self._cfg.ws_gateway.port}",
                "http_url": (
                    f"http://{self._cfg.http.host}:{self._cfg.http.port}" if self._cfg.http.enabled else None
                ),
            },
        }

        await self._gateway.broadcast("monitor.snapshot", payload)
