"""RAM tabanlı tampon: deque + kilit."""
from __future__ import annotations

import threading
from collections import deque

from ..common import encode
from .base import Buffer


class RamBuffer(Buffer):
    def __init__(self, max_messages: int = 0, **_opts):
        super().__init__(max_messages)
        self._q: deque = deque()  # (key, msg, nbytes)
        self._lock = threading.Lock()
        self._next = 0
        self._bytes = 0

    def put(self, msg: dict) -> None:
        n = len(encode(msg))
        with self._lock:
            if self.max_messages > 0:
                while len(self._q) >= self.max_messages:
                    self._bytes -= self._q.popleft()[2]
                    self.dropped += 1
            self._next += 1
            self._q.append((self._next, msg, n))
            self._bytes += n

    def peek(self, n: int):
        with self._lock:
            out = []
            for i, (k, m, _) in enumerate(self._q):
                if i >= n:
                    break
                out.append((k, m))
            return out

    def ack(self, keys) -> None:
        if not keys:
            return
        ks = set(keys)
        with self._lock:
            q = self._q
            while q and q[0][0] in ks:
                ks.discard(q[0][0])
                self._bytes -= q.popleft()[2]
            if ks and q:  # arbitrary (non-prefix) keys
                kept = deque()
                for item in q:
                    if item[0] in ks:
                        self._bytes -= item[2]
                    else:
                        kept.append(item)
                self._q = kept

    def __len__(self) -> int:
        return len(self._q)

    def size_bytes(self) -> int:
        return self._bytes
