from __future__ import annotations

from config.models import AppConfig
from connectors.base import MarketDataConnector, QuoteCallback
from connectors.binance_ws import BinanceWsConnector
from connectors.okx_ws import OkxWsConnector


def build_connectors(config: AppConfig, on_quote: QuoteCallback) -> list[MarketDataConnector]:
    connectors: list[MarketDataConnector] = []

    for exchange, exchange_cfg in config.exchanges.items():
        if not exchange_cfg.enabled:
            continue

        if exchange == "binance":
            connectors.append(BinanceWsConnector(symbols=exchange_cfg.symbols, on_quote=on_quote))
        elif exchange == "okx":
            connectors.append(OkxWsConnector(symbols=exchange_cfg.symbols, on_quote=on_quote))

    return connectors
