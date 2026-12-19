"""TCP proxy that emulates link outages: down() drops all connections and refuses new ones."""
from __future__ import annotations

import socket
import threading
import time

from .common import BROKER_PORT, HOST, PROXY_PORT


def _kill(sock: socket.socket) -> None:
    for fn in (lambda: sock.shutdown(socket.SHUT_RDWR), sock.close):
        try:
            fn()
        except OSError:
            pass


class NetEm:
    def __init__(self, listen_port: int = PROXY_PORT, target_port: int = BROKER_PORT, host: str = HOST):
        self.listen_port, self.target_port, self.host = listen_port, target_port, host
        self.events: list[tuple[float, str]] = []
        self._up = threading.Event()
        self._up.set()
        self._lock = threading.Lock()
        self._pairs: set[tuple[socket.socket, socket.socket]] = set()
        self._stop = threading.Event()
        self._srv: socket.socket | None = None
        self._thread: threading.Thread | None = None

    @property
    def is_up(self) -> bool:
        return self._up.is_set()

    def start(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.listen_port))
        srv.listen(64)
        srv.settimeout(0.2)
        self._srv = srv
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True, name="netem-accept")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        if self._srv:
            self._srv.close()
            self._srv = None
        self._close_all()

    def down(self) -> None:
        self._up.clear()  # set first so no new pair slips in after the sweep
        self.events.append((time.time(), "down"))
        self._close_all()

    def up(self) -> None:
        self.events.append((time.time(), "up"))
        self._up.set()

    def _close_all(self) -> None:
        with self._lock:
            pairs = list(self._pairs)
            self._pairs.clear()
        for a, b in pairs:
            _kill(a)
            _kill(b)

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                client, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if not self._up.is_set():
                _kill(client)
                continue
            threading.Thread(target=self._handle, args=(client,), daemon=True).start()

    def _handle(self, client: socket.socket) -> None:
        try:
            upstream = socket.create_connection((self.host, self.target_port), timeout=3)
        except OSError:
            _kill(client)
            return
        for s in (client, upstream):
            s.settimeout(None)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        pair = (client, upstream)
        with self._lock:
            self._pairs.add(pair)
        # re-check: down() may have run between accept and registration
        if not self._up.is_set():
            self._close_all()
            return
        threading.Thread(target=self._pipe, args=(client, upstream, pair), daemon=True).start()
        self._pipe(upstream, client, pair)

    def _pipe(self, src: socket.socket, dst: socket.socket, pair) -> None:
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            _kill(src)
            _kill(dst)
            with self._lock:
                self._pairs.discard(pair)
