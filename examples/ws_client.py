import asyncio
import os

import websockets


async def main() -> None:
    ws_url = os.getenv("WS_URL", "ws://127.0.0.1:9876")
    async with websockets.connect(ws_url) as ws:
        async for msg in ws:
            print(msg)


if __name__ == "__main__":
    asyncio.run(main())
