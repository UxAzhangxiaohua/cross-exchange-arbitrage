from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merged[key] = _merge(base[key], value)
        else:
            merged[key] = value
    return merged


@dataclass(slots=True)
class EdgeXVenueConfig:
    enabled: bool = True
    symbol: str = "BTC"
    contract_id: str | None = None
    tick_size: str = "0.5"
    ws_url: str = "wss://quote.edgex.exchange"
    base_url: str = "https://pro.edgex.exchange"


@dataclass(slots=True)
class LighterVenueConfig:
    enabled: bool = True
    symbol: str = "BTC"
    market_index: int = 1
    stream_url: str = "wss://mainnet.zklighter.elliot.ai/stream"
    base_url: str = "https://mainnet.zklighter.elliot.ai"
    price_multiplier: int = 10
    base_amount_multiplier: int = 1000


@dataclass(slots=True)
class SpreadAnalyticsConfig:
    long_threshold: str = "10"
    short_threshold: str = "10"
    min_signal_interval_ms: int = 120


@dataclass(slots=True)
class ExecutionRuntimeConfig:
    order_size: str = "0.002"
    maker_fill_timeout_sec: float = 5.0
    hedge_slippage_bps: str = "20"
    cancel_on_timeout: bool = True


@dataclass(slots=True)
class RiskRuntimeConfig:
    max_abs_position: str = "0.1"
    max_net_exposure: str = "0.02"


@dataclass(slots=True)
class ObservabilityConfig:
    latency_window_size: int = 5000
    log_level: str = "INFO"
    emit_interval_sec: float = 10.0


@dataclass(slots=True)
class ClientWsGatewayConfig:
    host: str = "127.0.0.1"
    port: int = 9876


@dataclass(slots=True)
class EdgeXLighterAppConfig:
    venues_edgex: EdgeXVenueConfig
    venues_lighter: LighterVenueConfig
    analytics: SpreadAnalyticsConfig
    execution: ExecutionRuntimeConfig
    risk: RiskRuntimeConfig
    observability: ObservabilityConfig
    ws_gateway: ClientWsGatewayConfig


def load_edgex_lighter_config(path: str | Path) -> EdgeXLighterAppConfig:
    cfg_path = Path(path)
    with cfg_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    defaults = {
        "venues": {
            "edgex": {
                "enabled": True,
                "symbol": "BTC",
                "contract_id": None,
                "tick_size": "0.5",
                "ws_url": "wss://quote.edgex.exchange",
                "base_url": "https://pro.edgex.exchange",
            },
            "lighter": {
                "enabled": True,
                "symbol": "BTC",
                "market_index": 1,
                "stream_url": "wss://mainnet.zklighter.elliot.ai/stream",
                "base_url": "https://mainnet.zklighter.elliot.ai",
                "price_multiplier": 10,
                "base_amount_multiplier": 1000,
            },
        },
        "analytics": {
            "long_threshold": "10",
            "short_threshold": "10",
            "min_signal_interval_ms": 120,
        },
        "execution": {
            "order_size": "0.002",
            "maker_fill_timeout_sec": 5.0,
            "hedge_slippage_bps": "20",
            "cancel_on_timeout": True,
        },
        "risk": {
            "max_abs_position": "0.1",
            "max_net_exposure": "0.02",
        },
        "observability": {
            "latency_window_size": 5000,
            "log_level": "INFO",
            "emit_interval_sec": 10.0,
        },
        "ws_gateway": {
            "host": "127.0.0.1",
            "port": 9876,
        },
    }

    merged = _merge(defaults, raw)
    venues = merged["venues"]

    return EdgeXLighterAppConfig(
        venues_edgex=EdgeXVenueConfig(**venues["edgex"]),
        venues_lighter=LighterVenueConfig(**venues["lighter"]),
        analytics=SpreadAnalyticsConfig(**merged["analytics"]),
        execution=ExecutionRuntimeConfig(**merged["execution"]),
        risk=RiskRuntimeConfig(**merged["risk"]),
        observability=ObservabilityConfig(**merged["observability"]),
        ws_gateway=ClientWsGatewayConfig(**merged["ws_gateway"]),
    )
