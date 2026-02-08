from __future__ import annotations

import argparse
import asyncio

from config.edgex_lighter import load_edgex_lighter_config
from logging_utils import setup_logging
from runtime.edgex_lighter_runtime import EdgeXLighterRuntime


def run() -> None:
    parser = argparse.ArgumentParser(description="EdgeX + Lighter modular arbitrage runtime")
    parser.add_argument(
        "-c",
        "--config",
        default="config/edgex_lighter.yaml",
        help="Path to EdgeX-Lighter YAML config",
    )
    args = parser.parse_args()

    cfg = load_edgex_lighter_config(args.config)
    setup_logging(cfg.observability.log_level)

    contract_id = str(cfg.venues_edgex.contract_id or "").strip()
    if not contract_id or contract_id.startswith("REPLACE_"):
        raise ValueError("config requires a real venues.edgex.contract_id")

    runtime = EdgeXLighterRuntime(cfg)
    asyncio.run(runtime.run())


if __name__ == "__main__":
    run()
