from __future__ import annotations

import asyncio
import json
import logging

import websockets

from connectors.base import MarketDataConnector, QuoteCallback
from core.models import Quote, now_ms


class OkxWsConnector(MarketDataConnector):
    URL = "wss://ws.okx.com:8443/ws/v5/public"

    def __init__(self, symbols: list[str], on_quote: QuoteCallback) -> None:
        super().__init__(exchange="okx", symbols=symbols, on_quote=on_quote)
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
                self._logger.exception("OKX ws stream failed, reconnecting")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 20)

    async def _stream_once(self) -> None:
        args = [{"channel": "tickers", "instId": symbol} for symbol in self.symbols]
        subscribe_payload = {"op": "subscribe", "args": args}

        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))

            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)

                if "event" in msg:
                    if msg["event"] == "error":
                        self._logger.error("OKX subscription error: %s", msg)
                    continue

                data = msg.get("data")
                arg = msg.get("arg")
                if not data or not arg:
                    continue

                inst_id = arg.get("instId")
                for item in data:
                    bid_px = item.get("bidPx")
                    ask_px = item.get("askPx")
                    bid_sz = item.get("bidSz")
                    ask_sz = item.get("askSz")
                    if not bid_px or not ask_px or not bid_sz or not ask_sz:
                        continue

                    quote = Quote(
                        exchange="okx",
                        symbol=inst_id,
                        bid_price=float(bid_px),
                        bid_size=float(bid_sz),
                        ask_price=float(ask_px),
                        ask_size=float(ask_sz),
                        ts_exchange_ms=int(item.get("ts", now_ms())),
                        ts_local_ms=now_ms(),
                    )
                    await self.on_quote(quote)
