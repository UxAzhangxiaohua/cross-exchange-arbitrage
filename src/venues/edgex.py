from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from decimal import Decimal
from typing import Any

from venues.models import TopOfBook, VenueFillEvent, VenueOrderAck


class EdgeXVenueAdapter:
    exchange = "edgex"

    def __init__(
        self,
        symbol: str,
        contract_id: str,
        tick_size: Decimal,
        base_url: str,
        ws_url: str,
    ) -> None:
        self.symbol = symbol
        self._contract_id = contract_id
        self._tick_size = tick_size
        self._base_url = base_url
        self._ws_url = ws_url
        self._logger = logging.getLogger(self.__class__.__name__)

        self._order_book = {"bids": {}, "asks": {}}
        self._latest_bbo: TopOfBook | None = None
        self._fill_queues: dict[str, asyncio.Queue[VenueFillEvent]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

        self._client: Any = None
        self._ws_manager: Any = None
        self._order_side_buy: Any = None
        self._order_side_sell: Any = None
        self._cancel_order_params: Any = None

    async def connect(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._init_sdk_clients()
        self._setup_handlers()

        self._ws_manager.connect_public()
        self._ws_manager.connect_private()

        public_client = self._ws_manager.get_public_client()
        public_client.subscribe(f"depth.{self._contract_id}.15")
        self._logger.info("EdgeX WS connected and subscribed: depth.%s.15", self._contract_id)

    async def disconnect(self) -> None:
        if self._ws_manager is not None:
            try:
                self._ws_manager.disconnect_all()
            except Exception:
                self._logger.exception("Failed to disconnect EdgeX WS")

        if self._client is not None:
            try:
                await self._client.close()
            except Exception:
                self._logger.exception("Failed to close EdgeX client")

    def latest_top_of_book(self) -> TopOfBook | None:
        return self._latest_bbo

    async def place_post_only_limit(self, side: str, size: Decimal, price: Decimal) -> VenueOrderAck:
        side_norm = side.lower()
        order_side = self._order_side_buy if side_norm == "buy" else self._order_side_sell
        client_order_id = str(int(time.time() * 1000))

        result = await self._client.create_limit_order(
            contract_id=self._contract_id,
            size=str(size),
            price=str(price),
            side=order_side,
            post_only=True,
            client_order_id=client_order_id,
        )
        order_id = result.get("data", {}).get("orderId")
        if not order_id:
            raise RuntimeError(f"EdgeX place order failed: {result}")

        return VenueOrderAck(
            exchange=self.exchange,
            symbol=self.symbol,
            order_id=str(order_id),
            side=side_norm,
            size=size,
            price=price,
            ts_ms=int(time.time() * 1000),
        )

    async def cancel_order(self, order_id: str) -> None:
        params = self._cancel_order_params(order_id=order_id)
        await self._client.cancel_order(params)

    async def wait_fill(self, order_id: str, timeout_sec: float) -> VenueFillEvent | None:
        q = self._fill_queues.setdefault(order_id, asyncio.Queue())
        try:
            return await asyncio.wait_for(q.get(), timeout=timeout_sec)
        except asyncio.TimeoutError:
            return None

    def _init_sdk_clients(self) -> None:
        try:
            from edgex_sdk import CancelOrderParams, Client, OrderSide, WebSocketManager
        except Exception as exc:
            raise RuntimeError(
                "edgex_sdk is not installed. Install from upstream repo dependency first."
            ) from exc

        account_id = os.getenv("EDGEX_ACCOUNT_ID")
        stark_private_key = os.getenv("EDGEX_STARK_PRIVATE_KEY")
        if not account_id or not stark_private_key:
            raise ValueError("EDGEX_ACCOUNT_ID and EDGEX_STARK_PRIVATE_KEY are required")

        self._client = Client(
            base_url=self._base_url,
            account_id=int(account_id),
            stark_private_key=stark_private_key,
        )
        self._ws_manager = WebSocketManager(
            base_url=self._ws_url,
            account_id=int(account_id),
            stark_pri_key=stark_private_key,
        )
        self._order_side_buy = OrderSide.BUY
        self._order_side_sell = OrderSide.SELL
        self._cancel_order_params = CancelOrderParams

    def _setup_handlers(self) -> None:
        public_client = self._ws_manager.get_public_client()
        private_client = self._ws_manager.get_private_client()

        public_client.on_message("depth", self._on_depth_message)
        private_client.on_message("trade-event", self._on_trade_message)

    def _on_depth_message(self, raw: str | dict[str, Any]) -> None:
        try:
            msg = json.loads(raw) if isinstance(raw, str) else raw
            if msg.get("type") != "quote-event":
                return
            content = msg.get("content", {})
            data = content.get("data", [])
            if not data:
                return
            depth = data[0]
            bids = depth.get("bids", [])
            asks = depth.get("asks", [])

            self._update_book_side("bids", bids)
            self._update_book_side("asks", asks)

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
        except Exception:
            self._logger.exception("Failed to parse EdgeX depth message")

    def _on_trade_message(self, raw: str | dict[str, Any]) -> None:
        try:
            msg = json.loads(raw) if isinstance(raw, str) else raw
            content = msg.get("content", {})
            if content.get("event") != "ORDER_UPDATE":
                return

            payload = content.get("data", {})
            orders = payload.get("order", [])
            if not orders:
                return

            # Upstream behavior: duplicate FILLED event may contain collateral entries.
            if payload.get("collateral") and orders[0].get("status") == "FILLED":
                return

            for order in orders:
                if order.get("contractId") != self._contract_id:
                    continue
                status = order.get("status", "")
                if status != "FILLED":
                    continue

                order_id = str(order.get("id"))
                filled = Decimal(str(order.get("cumMatchSize", "0")))
                if filled <= 0:
                    continue

                side = str(order.get("side", "")).lower()
                event = VenueFillEvent(
                    exchange=self.exchange,
                    symbol=self.symbol,
                    order_id=order_id,
                    side=side,
                    filled_size=filled,
                    avg_price=Decimal(str(order.get("price", "0"))),
                    ts_ms=int(time.time() * 1000),
                    raw_status=status,
                )
                self._publish_fill(order_id, event)
        except Exception:
            self._logger.exception("Failed to parse EdgeX trade event")

    def _publish_fill(self, order_id: str, event: VenueFillEvent) -> None:
        queue = self._fill_queues.setdefault(order_id, asyncio.Queue())
        if self._loop is None:
            return
        self._loop.call_soon_threadsafe(queue.put_nowait, event)

    def _update_book_side(self, side: str, levels: list[dict[str, Any]]) -> None:
        for level in levels:
            price = Decimal(str(level.get("price", "0")))
            size = Decimal(str(level.get("size", "0")))
            if price <= 0:
                continue
            if size <= 0:
                self._order_book[side].pop(price, None)
            else:
                self._order_book[side][price] = size
