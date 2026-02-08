from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Awaitable, Callable, DefaultDict, TypeAlias

EventHandler: TypeAlias = Callable[[object], Awaitable[None]]


class AsyncEventBus:
    def __init__(self) -> None:
        self._handlers: DefaultDict[str, list[EventHandler]] = defaultdict(list)
        self._lock = asyncio.Lock()
        self._logger = logging.getLogger(self.__class__.__name__)

    async def subscribe(self, topic: str, handler: EventHandler) -> None:
        async with self._lock:
            self._handlers[topic].append(handler)

    async def publish(self, topic: str, payload: object) -> None:
        handlers = self._handlers.get(topic, [])
        if not handlers:
            return

        for handler in handlers:
            try:
                await handler(payload)
            except Exception:
                self._logger.exception("Event handler failed: topic=%s", topic)
