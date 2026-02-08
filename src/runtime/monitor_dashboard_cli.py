from __future__ import annotations

import argparse
import asyncio

from config.monitor_dashboard import load_monitor_dashboard_config
from logging_utils import setup_logging
from runtime.market_monitor_runtime import MarketMonitorRuntime


def run() -> None:
    parser = argparse.ArgumentParser(description="4-exchange spread/funding dashboard runtime")
    parser.add_argument(
        "-c",
        "--config",
        default="config/monitor_dashboard.yaml",
        help="Path to monitor dashboard config",
    )
    args = parser.parse_args()

    setup_logging("INFO")
    cfg = load_monitor_dashboard_config(args.config)
    runtime = MarketMonitorRuntime(cfg)
    asyncio.run(runtime.run())


if __name__ == "__main__":
    run()
