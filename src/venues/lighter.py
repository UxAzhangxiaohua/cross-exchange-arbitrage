from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from decimal import Decimal
from typing import Any

import websockets

from venues.models import TopOfBook, VenueFillEvent, VenueOrderAck


class LighterVenueAdapter:
    exchange = "lighter"

    def __init__(
        self,
        symbol: str,
        market_index: int,
        stream_url: str,
        base_url: str,
        base_amount_multiplier: int,
        price_multiplier: int,
    ) -> None:
        self.symbol = symbol
        self._market_index = market_index
        self._stream_url = stream_url
        self._base_url = base_url
        self._base_amount_multiplier = base_amount_multiplier
        self._price_multiplier = price_multiplier

        self._logger = logging.getLogger(self.__class__.__name__)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ws_task: asyncio.Task | None = None
        self._stop = asyncio.Event()

        self._order_book = {"bids": {}, "asks": {}}
        self._latest_bbo: TopOfBook | None = None

        self._fill_queues: dict[str, asyncio.Queue[VenueFillEvent]] = {}
        self._client: Any = None
        self._account_index = 0
        self._api_key_index = 0

    async def connect(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._init_client()
        self._stop.clear()
        self._ws_task = asyncio.create_task(self._ws_loop())
        await asyncio.sleep(0.2)

    async def disconnect(self) -> None:
        self._stop.set()
        if self._ws_task:
            self._ws_task.cancel()
            await asyncio.gather(self._ws_task, return_exceptions=True)

    def latest_top_of_book(self) -> TopOfBook | None:
        return self._latest_bbo

    async def place_aggressive_limit(self, side: str, size: Decimal, reference_price: Decimal) -> VenueOrderAck:
        if self._client is None:
            raise RuntimeError("Lighter signer client not initialized")

        is_ask = side.lower() == "sell"
        client_order_index = int(time.time() * 1000)

        tx_info, err = self._client.sign_create_order(
            market_index=self._market_index,
            client_order_index=client_order_index,
            base_amount=int(size * self._base_amount_multiplier),
            price=int(reference_price * self._price_multiplier),
            is_ask=is_ask,
            order_type=self._client.ORDER_TYPE_LIMIT,
            time_in_force=self._client.ORDER_TIME_IN_FORCE_GOOD_TILL_TIME,
            reduce_only=False,
            trigger_price=0,
        )
        if err is not None:
            raise RuntimeError(f"Lighter sign_create_order failed: {err}")

        await self._client.send_tx(
            tx_type=self._client.TX_TYPE_CREATE_ORDER,
            tx_info=tx_info,
        )

        return VenueOrderAck(
            exchange=self.exchange,
            symbol=self.symbol,
            order_id=str(client_order_index),
            side=side.lower(),
            size=size,
            price=reference_price,
            ts_ms=int(time.time() * 1000),
        )

    async def wait_fill(self, order_id: str, timeout_sec: float) -> VenueFillEvent | None:
        q = self._fill_queues.setdefault(order_id, asyncio.Queue())
        try:
            return await asyncio.wait_for(q.get(), timeout=timeout_sec)
        except asyncio.TimeoutError:
            return None

    def _init_client(self) -> None:
        try:
            from lighter import SignerClient
        except Exception as exc:
            raise RuntimeError(
                "lighter-python is not installed. Install from upstream repo dependency first."
            ) from exc

        private_key = os.getenv("API_KEY_PRIVATE_KEY")
        self._account_index = int(os.getenv("LIGHTER_ACCOUNT_INDEX", "0"))
        self._api_key_index = int(os.getenv("LIGHTER_API_KEY_INDEX", "0"))
        if not private_key:
            raise ValueError("API_KEY_PRIVATE_KEY is required")

        self._client = SignerClient(
            url=self._base_url,
            private_key=private_key,
            account_index=self._account_index,
            api_key_index=self._api_key_index,
        )
        err = self._client.check_client()
        if err is not None:
            raise RuntimeError(f"Lighter check_client failed: {err}")

    async def _ws_loop(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                await self._ws_once()
                backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception:
                self._logger.exception("Lighter ws loop failed, reconnecting")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 20)

    async def _ws_once(self) -> None:
        async with websockets.connect(self._stream_url, ping_interval=20, ping_timeout=10) as ws:
            await ws.send(
                json.dumps({
                    "type": "subscribe",
                    "channel": f"order_book/{self._market_index}",
                })
            )

            try:
                deadline = int(time.time() + 600)
                auth_token, err = self._client.create_auth_token_with_expiry(deadline)
                if err is None:
                    await ws.send(
                        json.dumps(
                            {
                                "type": "subscribe",
                                "channel": f"account_orders/{self._market_index}/{self._account_index}",
                                "auth": auth_token,
                            }
                        )
                    )
            except Exception:
                self._logger.exception("Lighter account_orders auth subscription failed")

            async for raw in ws:
                if self._stop.is_set():
                    break
                msg = json.loads(raw)
                self._handle_ws_message(msg)

    def _handle_ws_message(self, msg: dict[str, Any]) -> None:
        msg_type = msg.get("type", "")
        if msg_type == "ping":
            return

        if msg_type in {"subscribed/order_book", "update/order_book"}:
            order_book = msg.get("order_book", {})
            bids = order_book.get("bids", [])
            asks = order_book.get("asks", [])

            self._update_book("bids", bids)
            self._update_book("asks", asks)
            self._refresh_top_of_book()
            return

        if msg_type == "update/account_orders":
            by_market = msg.get("orders", {})
            orders = by_market.get(str(self._market_index), [])
            for order in orders:
                status = str(order.get("status", "")).lower()
                if status != "filled":
                    continue

                order_id = str(order.get("client_order_id") or order.get("order_index") or "")
                if not order_id:
                    continue

                is_ask = bool(order.get("is_ask"))
                side = "sell" if is_ask else "buy"
                filled_size = Decimal(str(order.get("filled_base_amount", "0")))
                if filled_size <= 0:
                    continue

                avg_price = Decimal(str(order.get("price", "0")))
                if order.get("filled_quote_amount") and filled_size > 0:
                    try:
                        avg_price = Decimal(str(order["filled_quote_amount"])) / filled_size
                    except Exception:
                        pass

                event = VenueFillEvent(
                    exchange=self.exchange,
                    symbol=self.symbol,
                    order_id=order_id,
                    side=side,
                    filled_size=filled_size,
                    avg_price=avg_price,
                    ts_ms=int(time.time() * 1000),
                    raw_status="FILLED",
                )
                self._publish_fill(order_id, event)

    def _publish_fill(self, order_id: str, event: VenueFillEvent) -> None:
        q = self._fill_queues.setdefault(order_id, asyncio.Queue())
        if self._loop is None:
            return
        self._loop.call_soon_threadsafe(q.put_nowait, event)

    def _update_book(self, side: str, levels: list[Any]) -> None:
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
                self._order_book[side].pop(price, None)
            else:
                self._order_book[side][price] = size

    def _refresh_top_of_book(self) -> None:
        if not self._order_book["bids"] or not self._order_book["asks"]:
            return

        best_bid = max(self._order_book["bids"].keys())
        best_ask = min(self._order_book["asks"].keys())

        self._latest_bbo = TopOfBook(
            exchange=self.exchange,
            symbol=self.symbol,
            bid=best_bid,
            ask=best_ask,
            bid_size=self._order_book["bids"][best_bid],
            ask_size=self._order_book["asks"][best_ask],
            ts_exchange_ms=int(time.time() * 1000),
            ts_local_ms=int(time.time() * 1000),
        )
