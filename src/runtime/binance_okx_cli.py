from __future__ import annotations

import argparse
import asyncio
import signal

from config.loader import load_config
from connectors.factory import build_connectors
from core.models import Quote
from execution.paper import PaperExecutionEngine
from logging_utils import setup_logging
from services.arbitrage_service import ArbitrageService
from services.ws_gateway import WsBroadcastGateway
from strategy.cross_exchange_spread import CrossExchangeSpreadStrategy


async def _run_async(config_path: str) -> None:
    cfg = load_config(config_path)
    setup_logging(cfg.runtime.log_level)

    strategy = CrossExchangeSpreadStrategy(cfg)
    execution = PaperExecutionEngine(cfg.execution)
    gateway = WsBroadcastGateway(cfg.ws_server.host, cfg.ws_server.port)

    service_box: dict[str, ArbitrageService] = {}

    async def on_quote(quote: Quote) -> None:
        await service_box["service"].on_quote_from_connector(quote)

    connectors = build_connectors(cfg, on_quote)
    service = ArbitrageService(
        config=cfg,
        connectors=connectors,
        strategy=strategy,
        execution=execution,
        gateway=gateway,
    )
    service_box["service"] = service

    await service.start()

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            # Windows event loop may not support POSIX signal handlers.
            pass

    try:
        await stop_event.wait()
    finally:
        await service.stop()


def run() -> None:
    parser = argparse.ArgumentParser(description="Cross exchange arbitrage service")
    parser.add_argument(
        "-c",
        "--config",
        default="config/config.yaml",
        help="Path to YAML config",
    )
    args = parser.parse_args()

    asyncio.run(_run_async(args.config))


if __name__ == "__main__":
    run()
