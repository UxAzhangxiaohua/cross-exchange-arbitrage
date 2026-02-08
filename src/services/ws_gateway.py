from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import websockets
from websockets.server import WebSocketServerProtocol


class WsBroadcastGateway:
    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port
        self._logger = logging.getLogger(self.__class__.__name__)
        self._clients: set[WebSocketServerProtocol] = set()
        self._server = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        self._server = await websockets.serve(self._handler, self._host, self._port)
        self._logger.info("Client WebSocket server started at ws://%s:%s", self._host, self._port)

    async def stop(self) -> None:
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()

        async with self._lock:
            for client in list(self._clients):
                await client.close()
            self._clients.clear()

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        envelope = json.dumps({"event": event, "payload": payload}, ensure_ascii=False)
        async with self._lock:
            if not self._clients:
                return
            dead_clients = []
            for client in self._clients:
                try:
                    await client.send(envelope)
                except Exception:
                    dead_clients.append(client)

            for client in dead_clients:
                self._clients.discard(client)

    async def _handler(self, websocket: WebSocketServerProtocol) -> None:
        async with self._lock:
            self._clients.add(websocket)
        self._logger.info("Client connected: total=%s", len(self._clients))

        try:
            async for _ in websocket:
                # Only push data server->client for now.
                pass
        finally:
            async with self._lock:
                self._clients.discard(websocket)
            self._logger.info("Client disconnected: total=%s", len(self._clients))
