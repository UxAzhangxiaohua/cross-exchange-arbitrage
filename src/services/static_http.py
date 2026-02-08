from __future__ import annotations

import functools
import logging
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class StaticHttpServer:
    def __init__(self, host: str, port: int, web_root: str) -> None:
        self._host = host
        self._port = port
        self._web_root = str(Path(web_root).resolve())
        self._logger = logging.getLogger(self.__class__.__name__)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._server is not None:
            return

        handler = functools.partial(SimpleHTTPRequestHandler, directory=self._web_root)
        self._server = ThreadingHTTPServer((self._host, self._port), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self._logger.info("Dashboard HTTP server started at http://%s:%s", self._host, self._port)

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        self._thread = None
