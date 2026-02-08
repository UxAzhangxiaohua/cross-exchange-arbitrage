from __future__ import annotations

from pathlib import Path

import yaml

from config.models import (
    AppConfig,
    ExchangeConfig,
    ExecutionConfig,
    RuntimeConfig,
    StrategyConfig,
    WsServerConfig,
)


def _merge(default: dict, override: dict) -> dict:
    merged = dict(default)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(default.get(key), dict):
            merged[key] = _merge(default[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    with config_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    defaults = {
        "ws_server": {"host": "127.0.0.1", "port": 8765},
        "runtime": {"log_level": "INFO", "auto_execute": False},
        "strategy": {
            "min_spread_bps": 8.0,
            "max_quote_age_ms": 1500,
            "default_fee_bps": 5.0,
            "slippage_bps": 1.0,
            "min_notional_usdt": 20.0,
        },
        "execution": {"mode": "paper", "order_size_usdt": 100.0},
        "exchanges": {
            "binance": {"enabled": True, "symbols": ["BTCUSDT"], "fee_bps": 5.0},
            "okx": {"enabled": True, "symbols": ["BTC-USDT"], "fee_bps": 8.0},
        },
    }
    cfg = _merge(defaults, raw)

    exchanges = {
        name: ExchangeConfig(
            enabled=bool(data.get("enabled", True)),
            symbols=list(data.get("symbols", [])),
            fee_bps=data.get("fee_bps"),
        )
        for name, data in cfg["exchanges"].items()
    }

    return AppConfig(
        ws_server=WsServerConfig(**cfg["ws_server"]),
        runtime=RuntimeConfig(**cfg["runtime"]),
        strategy=StrategyConfig(**cfg["strategy"]),
        execution=ExecutionConfig(**cfg["execution"]),
        exchanges=exchanges,
    )
