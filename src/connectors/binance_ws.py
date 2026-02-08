from __future__ import annotations

import asyncio
import json
import logging

import websockets

from connectors.base import MarketDataConnector, QuoteCallback
from core.models import Quote, now_ms


class BinanceWsConnector(MarketDataConnector):
    URL = "wss://stream.binance.com:9443/ws"

    def __init__(self, symbols: list[str], on_quote: QuoteCallback) -> None:
        super().__init__(exchange="binance", symbols=symbols, on_quote=on_quote)
        self._logger = logging.getLogger(self.__class__.__name__)
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _run(self) -> None:
        backoff = 1.0
        while self._running:
            try:
                await self._stream_once()
                backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception:
                self._logger.exception("Binance ws stream failed, reconnecting")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 20)

    async def _stream_once(self) -> None:
        streams = [f"{symbol.lower()}@bookTicker" for symbol in self.symbols]
        subscribe_payload = {
            "method": "SUBSCRIBE",
            "params": streams,
            "id": 1,
        }

        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))

            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                if "e" not in msg or msg.get("e") != "bookTicker":
                    continue

                quote = Quote(
                    exchange="binance",
                    symbol=msg["s"],
                    bid_price=float(msg["b"]),
                    bid_size=float(msg["B"]),
                    ask_price=float(msg["a"]),
                    ask_size=float(msg["A"]),
                    ts_exchange_ms=int(msg.get("E", now_ms())),
                    ts_local_ms=now_ms(),
                )
                await self.on_quote(quote)
