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
class MonitorGeneralConfig:
    symbols: list[str]
    default_symbol: str
    snapshot_interval_ms: int


@dataclass(slots=True)
class MonitorWsGatewayConfig:
    host: str
    port: int


@dataclass(slots=True)
class MonitorHttpConfig:
    host: str
    port: int
    enabled: bool


@dataclass(slots=True)
class MonitorFeesConfig:
    taker_bps: dict[str, float]


@dataclass(slots=True)
class BinanceMonitorConfig:
    bbo_symbols: dict[str, str]
    funding_symbols: dict[str, str]


@dataclass(slots=True)
class OkxMonitorConfig:
    bbo_inst_ids: dict[str, str]
    funding_inst_ids: dict[str, str]


@dataclass(slots=True)
class EdgeXMonitorConfig:
    contract_ids: dict[str, str]


@dataclass(slots=True)
class LighterMonitorConfig:
    market_indices: dict[str, int]
    base_url: str


@dataclass(slots=True)
class MonitorExchangesConfig:
    binance: BinanceMonitorConfig
    okx: OkxMonitorConfig
    edgex: EdgeXMonitorConfig
    lighter: LighterMonitorConfig


@dataclass(slots=True)
class MonitorDashboardConfig:
    general: MonitorGeneralConfig
    fees: MonitorFeesConfig
    ws_gateway: MonitorWsGatewayConfig
    http: MonitorHttpConfig
    exchanges: MonitorExchangesConfig


def load_monitor_dashboard_config(path: str | Path) -> MonitorDashboardConfig:
    defaults = {
        "general": {
            "symbols": ["BTC", "ETH", "SOL"],
            "default_symbol": "BTC",
            "snapshot_interval_ms": 500,
        },
        "fees": {
            "taker_bps": {
                "okx": 5.0,
                "binance": 4.5,
                "edgex": 3.8,
                "lighter": 0.0,
            }
        },
        "ws_gateway": {
            "host": "127.0.0.1",
            "port": 9988,
        },
        "http": {
            "host": "127.0.0.1",
            "port": 8088,
            "enabled": True,
        },
        "exchanges": {
            "binance": {
                "bbo_symbols": {
                    "BTC": "BTCUSDT",
                    "ETH": "ETHUSDT",
                    "SOL": "SOLUSDT",
                },
                "funding_symbols": {
                    "BTC": "BTCUSDT",
                    "ETH": "ETHUSDT",
                    "SOL": "SOLUSDT",
                },
            },
            "okx": {
                "bbo_inst_ids": {
                    "BTC": "BTC-USDT-SWAP",
                    "ETH": "ETH-USDT-SWAP",
                    "SOL": "SOL-USDT-SWAP",
                },
                "funding_inst_ids": {
                    "BTC": "BTC-USDT-SWAP",
                    "ETH": "ETH-USDT-SWAP",
                    "SOL": "SOL-USDT-SWAP",
                },
            },
            "edgex": {
                "contract_ids": {
                    "BTC": "",
                    "ETH": "",
                    "SOL": "",
                },
            },
            "lighter": {
                "base_url": "https://mainnet.zklighter.elliot.ai",
                "market_indices": {
                    "BTC": 1,
                    "ETH": 2,
                    "SOL": 3,
                }
            },
        },
    }

    cfg_path = Path(path)
    with cfg_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    merged = _merge(defaults, raw)
    ex = merged["exchanges"]

    return MonitorDashboardConfig(
        general=MonitorGeneralConfig(**merged["general"]),
        fees=MonitorFeesConfig(**merged["fees"]),
        ws_gateway=MonitorWsGatewayConfig(**merged["ws_gateway"]),
        http=MonitorHttpConfig(**merged["http"]),
        exchanges=MonitorExchangesConfig(
            binance=BinanceMonitorConfig(**ex["binance"]),
            okx=OkxMonitorConfig(**ex["okx"]),
            edgex=EdgeXMonitorConfig(**ex["edgex"]),
            lighter=LighterMonitorConfig(**ex["lighter"]),
        ),
    )
