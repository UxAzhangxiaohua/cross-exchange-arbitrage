from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class WsServerConfig:
    host: str = "127.0.0.1"
    port: int = 8765


@dataclass(slots=True)
class RuntimeConfig:
    log_level: str = "INFO"
    auto_execute: bool = False


@dataclass(slots=True)
class StrategyConfig:
    min_spread_bps: float = 8.0
    max_quote_age_ms: int = 1500
    default_fee_bps: float = 5.0
    slippage_bps: float = 1.0
    min_notional_usdt: float = 20.0


@dataclass(slots=True)
class ExecutionConfig:
    mode: str = "paper"
    order_size_usdt: float = 100.0


@dataclass(slots=True)
class ExchangeConfig:
    enabled: bool
    symbols: list[str]
    fee_bps: float | None = None


@dataclass(slots=True)
class AppConfig:
    ws_server: WsServerConfig
    runtime: RuntimeConfig
    strategy: StrategyConfig
    execution: ExecutionConfig
    exchanges: dict[str, ExchangeConfig]
