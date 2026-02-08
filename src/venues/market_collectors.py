from __future__ import annotations

import asyncio
import json
import logging
import time
from decimal import Decimal
from typing import Any, Awaitable, Callable

import websockets

from analytics.market_view_models import FundingRate, MarketBbo

BboCallback = Callable[[MarketBbo], Awaitable[None]]
FundingCallback = Callable[[FundingRate], Awaitable[None]]


def now_ms() -> int:
    return int(time.time() * 1000)


class BaseWsCollector:
    def __init__(self, name: str) -> None:
        self._name = name
        self._logger = logging.getLogger(name)
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _run_loop(self) -> None:
        backoff = 1.0
        while self._running:
            try:
                await self._stream_once()
                backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception:
                self._logger.exception("%s stream failed, reconnecting", self._name)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 20)

    async def _stream_once(self) -> None:
        raise NotImplementedError


class BinanceBboCollector(BaseWsCollector):
    URL = "wss://fstream.binance.com/ws"

    def __init__(self, instrument_symbol: str, canonical_symbol: str, on_bbo: BboCallback) -> None:
        super().__init__(f"BinanceBboCollector:{canonical_symbol}")
        self._instrument_symbol = instrument_symbol.upper()
        self._symbol = canonical_symbol.upper()
        self._on_bbo = on_bbo

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "method": "SUBSCRIBE",
            "params": [f"{self._instrument_symbol.lower()}@bookTicker"],
            "id": 1,
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                if msg.get("e") != "bookTicker":
                    continue

                bbo = MarketBbo(
                    exchange="binance",
                    symbol=self._symbol,
                    bid=Decimal(str(msg["b"])),
                    ask=Decimal(str(msg["a"])),
                    bid_size=Decimal(str(msg["B"])),
                    ask_size=Decimal(str(msg["A"])),
                    ts_ms=int(msg.get("E", now_ms())),
                )
                await self._on_bbo(bbo)


class BinanceFundingCollector(BaseWsCollector):
    URL = "wss://fstream.binance.com/ws"

    def __init__(self, instrument_symbol: str, canonical_symbol: str, on_funding: FundingCallback) -> None:
        super().__init__(f"BinanceFundingCollector:{canonical_symbol}")
        self._instrument_symbol = instrument_symbol.upper()
        self._symbol = canonical_symbol.upper()
        self._on_funding = on_funding

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "method": "SUBSCRIBE",
            "params": [f"{self._instrument_symbol.lower()}@markPrice@1s"],
            "id": 1,
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                if msg.get("e") != "markPriceUpdate":
                    continue
                if "r" not in msg:
                    continue

                rate = FundingRate(
                    exchange="binance",
                    symbol=self._symbol,
                    rate=Decimal(str(msg["r"])),
                    next_funding_ms=int(msg["T"]) if msg.get("T") is not None else None,
                    ts_ms=int(msg.get("E", now_ms())),
                )
                await self._on_funding(rate)


class OkxBboCollector(BaseWsCollector):
    URL = "wss://ws.okx.com:8443/ws/v5/public"

    def __init__(self, inst_id: str, canonical_symbol: str, on_bbo: BboCallback) -> None:
        super().__init__(f"OkxBboCollector:{canonical_symbol}")
        self._inst_id = inst_id
        self._symbol = canonical_symbol.upper()
        self._on_bbo = on_bbo

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "op": "subscribe",
            "args": [{"channel": "tickers", "instId": self._inst_id}],
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                data = msg.get("data")
                if not data:
                    continue
                item = data[0]
                bid = item.get("bidPx")
                ask = item.get("askPx")
                if not bid or not ask:
                    continue

                bbo = MarketBbo(
                    exchange="okx",
                    symbol=self._symbol,
                    bid=Decimal(str(bid)),
                    ask=Decimal(str(ask)),
                    bid_size=Decimal(str(item.get("bidSz", "0"))),
                    ask_size=Decimal(str(item.get("askSz", "0"))),
                    ts_ms=int(item.get("ts", now_ms())),
                )
                await self._on_bbo(bbo)


class OkxFundingCollector(BaseWsCollector):
    URL = "wss://ws.okx.com:8443/ws/v5/public"

    def __init__(self, inst_id: str, canonical_symbol: str, on_funding: FundingCallback) -> None:
        super().__init__(f"OkxFundingCollector:{canonical_symbol}")
        self._inst_id = inst_id
        self._symbol = canonical_symbol.upper()
        self._on_funding = on_funding

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "op": "subscribe",
            "args": [{"channel": "funding-rate", "instId": self._inst_id}],
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                data = msg.get("data")
                if not data:
                    continue

                item = data[0]
                rate_raw = item.get("fundingRate")
                if rate_raw is None:
                    continue

                rate = FundingRate(
                    exchange="okx",
                    symbol=self._symbol,
                    rate=Decimal(str(rate_raw)),
                    next_funding_ms=int(item["nextFundingTime"]) if item.get("nextFundingTime") else None,
                    ts_ms=int(item.get("fundingTime") or now_ms()),
                )
                await self._on_funding(rate)


class EdgeXBboCollector(BaseWsCollector):
    URL = "wss://quote.edgex.exchange/api/v1/public/ws"

    def __init__(self, contract_id: str, canonical_symbol: str, on_bbo: BboCallback) -> None:
        super().__init__(f"EdgeXBboCollector:{canonical_symbol}")
        self._contract_id = contract_id
        self._symbol = canonical_symbol.upper()
        self._on_bbo = on_bbo
        self._book = {"bids": {}, "asks": {}}

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "type": "subscribe",
            "channel": f"depth.{self._contract_id}.15",
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                if msg.get("type") != "quote-event":
                    continue
                content = msg.get("content", {})
                data = content.get("data") or []
                if not data:
                    continue

                book_data = data[0]
                self._update_book_side("bids", book_data.get("bids", []))
                self._update_book_side("asks", book_data.get("asks", []))
                if not self._book["bids"] or not self._book["asks"]:
                    continue

                best_bid = max(self._book["bids"].keys())
                best_ask = min(self._book["asks"].keys())

                bbo = MarketBbo(
                    exchange="edgex",
                    symbol=self._symbol,
                    bid=best_bid,
                    ask=best_ask,
                    bid_size=self._book["bids"][best_bid],
                    ask_size=self._book["asks"][best_ask],
                    ts_ms=now_ms(),
                )
                await self._on_bbo(bbo)

    def _update_book_side(self, side: str, levels: list[dict[str, Any]]) -> None:
        for level in levels:
            price = Decimal(str(level.get("price", "0")))
            size = Decimal(str(level.get("size", "0")))
            if price <= 0:
                continue
            if size <= 0:
                self._book[side].pop(price, None)
            else:
                self._book[side][price] = size


class EdgeXTickerBboCollector(BaseWsCollector):
    URL = "wss://quote.edgex.exchange/api/v1/public/ws"

    def __init__(self, canonical_symbol: str, on_bbo: BboCallback) -> None:
        super().__init__(f"EdgeXTickerBboCollector:{canonical_symbol}")
        self._symbol = canonical_symbol.upper()
        self._on_bbo = on_bbo

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "type": "subscribe",
            "channel": "ticker.all.1s",
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                if msg.get("type") != "quote-event":
                    continue

                tickers = msg.get("content", {}).get("data") or []
                ticker = self._find_symbol_ticker(tickers)
                if ticker is None:
                    continue

                bid = self._to_decimal(ticker.get("bestBidPrice") or ticker.get("bid1") or ticker.get("bidPrice"))
                ask = self._to_decimal(ticker.get("bestAskPrice") or ticker.get("ask1") or ticker.get("askPrice"))
                if bid is None or ask is None:
                    last = self._to_decimal(ticker.get("lastPrice") or ticker.get("markPrice"))
                    if last is None:
                        continue
                    bid = last
                    ask = last

                bbo = MarketBbo(
                    exchange="edgex",
                    symbol=self._symbol,
                    bid=bid,
                    ask=ask,
                    bid_size=Decimal("0"),
                    ask_size=Decimal("0"),
                    ts_ms=now_ms(),
                )
                await self._on_bbo(bbo)

    def _find_symbol_ticker(self, tickers: list[dict[str, Any]]) -> dict[str, Any] | None:
        for item in tickers:
            contract_name = str(item.get("contractName", "")).upper()
            if contract_name.startswith(self._symbol):
                return item
        return None

    def _to_decimal(self, value: Any) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except Exception:
            return None


class EdgeXFundingCollector(BaseWsCollector):
    URL = "wss://quote.edgex.exchange/api/v1/public/ws"

    def __init__(self, canonical_symbol: str, on_funding: FundingCallback) -> None:
        super().__init__(f"EdgeXFundingCollector:{canonical_symbol}")
        self._symbol = canonical_symbol.upper()
        self._on_funding = on_funding

    async def _stream_once(self) -> None:
        subscribe_payload = {
            "type": "subscribe",
            "channel": "ticker.all.1s",
        }
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(json.dumps(subscribe_payload))
            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                if msg.get("type") != "quote-event":
                    continue

                content = msg.get("content", {})
                data = content.get("data") or []
                if not data:
                    continue

                matched = self._find_symbol_ticker(data)
                if matched is None:
                    continue

                rate = self._extract_funding_rate(matched)
                if rate is None:
                    continue

                event = FundingRate(
                    exchange="edgex",
                    symbol=self._symbol,
                    rate=rate,
                    next_funding_ms=self._extract_next_funding_ts(matched),
                    ts_ms=now_ms(),
                )
                await self._on_funding(event)

    def _find_symbol_ticker(self, tickers: list[dict[str, Any]]) -> dict[str, Any] | None:
        for item in tickers:
            contract_name = str(item.get("contractName", "")).upper()
            if contract_name.startswith(self._symbol):
                return item
        return None

    def _extract_funding_rate(self, ticker: dict[str, Any]) -> Decimal | None:
        keys = [
            "fundingRate",
            "funding_rate",
            "predictedFundingRate",
            "predFundingRate",
            "nextFundingRate",
        ]
        for key in keys:
            value = ticker.get(key)
            if value is None:
                continue
            try:
                return Decimal(str(value))
            except Exception:
                continue
        return None

    def _extract_next_funding_ts(self, ticker: dict[str, Any]) -> int | None:
        keys = ["nextFundingTime", "nextFundingTs", "fundingTime"]
        for key in keys:
            value = ticker.get(key)
            if value is None:
                continue
            try:
                return int(value)
            except Exception:
                continue
        return None


class LighterBboCollector(BaseWsCollector):
    URL = "wss://mainnet.zklighter.elliot.ai/stream"

    def __init__(self, market_index: int, canonical_symbol: str, on_bbo: BboCallback) -> None:
        super().__init__(f"LighterBboCollector:{canonical_symbol}")
        self._market_index = market_index
        self._symbol = canonical_symbol.upper()
        self._on_bbo = on_bbo
        self._book = {"bids": {}, "asks": {}}

    async def _stream_once(self) -> None:
        self._book = {"bids": {}, "asks": {}}
        last_nonce: int | None = None
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "subscribe",
                        "channel": f"order_book/{self._market_index}",
                    }
                )
            )

            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)
                msg_type = msg.get("type")
                if msg_type not in {"subscribed/order_book", "update/order_book"}:
                    continue

                order_book = msg.get("order_book", {})
                if msg_type == "subscribed/order_book":
                    self._book = {"bids": {}, "asks": {}}
                else:
                    begin_nonce = order_book.get("begin_nonce")
                    if begin_nonce is not None and last_nonce is not None and begin_nonce != last_nonce:
                        raise RuntimeError(
                            f"lighter nonce gap: begin_nonce={begin_nonce} last_nonce={last_nonce}"
                        )

                self._update_book_side("bids", order_book.get("bids", []))
                self._update_book_side("asks", order_book.get("asks", []))
                if not self._book["bids"] or not self._book["asks"]:
                    continue

                nonce = order_book.get("nonce")
                if nonce is not None:
                    try:
                        last_nonce = int(nonce)
                    except Exception:
                        pass

                best_bid = max(self._book["bids"].keys())
                best_ask = min(self._book["asks"].keys())
                if best_ask < best_bid:
                    raise RuntimeError(f"lighter crossed book: bid={best_bid} ask={best_ask}")
                bbo = MarketBbo(
                    exchange="lighter",
                    symbol=self._symbol,
                    bid=best_bid,
                    ask=best_ask,
                    bid_size=self._book["bids"][best_bid],
                    ask_size=self._book["asks"][best_ask],
                    ts_ms=now_ms(),
                )
                await self._on_bbo(bbo)

    def _update_book_side(self, side: str, levels: list[Any]) -> None:
        for level in levels:
            if isinstance(level, dict):
                price = Decimal(str(level.get("price", "0")))
                size = Decimal(str(level.get("size", "0")))
            elif isinstance(level, list) and len(level) >= 2:
                price = Decimal(str(level[0]))
                size = Decimal(str(level[1]))
            else:
                continue
            if price <= 0:
                continue
            if size <= 0:
                self._book[side].pop(price, None)
            else:
                self._book[side][price] = size


class LighterFundingCollector(BaseWsCollector):
    URL = "wss://mainnet.zklighter.elliot.ai/stream"

    def __init__(self, market_index: int, canonical_symbol: str, on_funding: FundingCallback) -> None:
        super().__init__(f"LighterFundingCollector:{canonical_symbol}")
        self._market_index = market_index
        self._symbol = canonical_symbol.upper()
        self._on_funding = on_funding

    async def _stream_once(self) -> None:
        async with websockets.connect(self.URL, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "subscribe",
                        "channel": f"market_stats/{self._market_index}",
                    }
                )
            )
            await ws.send(json.dumps({"type": "subscribe", "channel": "all_mids"}))

            async for raw in ws:
                if not self._running:
                    break
                msg = json.loads(raw)

                rate = self._extract_rate(msg)
                if rate is None:
                    continue

                event = FundingRate(
                    exchange="lighter",
                    symbol=self._symbol,
                    rate=rate,
                    next_funding_ms=self._extract_next_funding_ts(msg),
                    ts_ms=now_ms(),
                )
                await self._on_funding(event)

    def _extract_rate(self, msg: dict[str, Any]) -> Decimal | None:
        if isinstance(msg.get("funding"), dict):
            funding_dict = msg["funding"]
            for key in (self._symbol, self._symbol + "USD", self._symbol + "USDT"):
                value = funding_dict.get(key)
                if value is not None:
                    try:
                        return Decimal(str(value))
                    except Exception:
                        pass

        candidates = [
            msg.get("funding"),
            msg.get("funding_rate"),
            msg.get("fundingRate"),
            msg.get("predicted_funding"),
            msg.get("predictedFunding"),
        ]
        for value in candidates:
            if value is None:
                continue
            try:
                return Decimal(str(value))
            except Exception:
                continue
        return None

    def _extract_next_funding_ts(self, msg: dict[str, Any]) -> int | None:
        for key in ("nextFundingTime", "next_funding_time", "fundingTime"):
            value = msg.get(key)
            if value is None:
                continue
            try:
                return int(value)
            except Exception:
                continue
        return None
