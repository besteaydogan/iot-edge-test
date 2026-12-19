"""Tampon arayüzü (docs/02_MIMARI.md §3.1). Uygulamalar: ram.py, sqlite_buf.py."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Hashable


class Buffer(ABC):
    """FIFO, thread-safe, ack tabanlı silme. max_messages=0 => sınırsız (drop-oldest)."""

    def __init__(self, max_messages: int = 0):
        self.max_messages = max_messages
        self.dropped = 0

    @abstractmethod
    def put(self, msg: dict) -> None: ...

    @abstractmethod
    def peek(self, n: int) -> list[tuple[Hashable, dict]]: ...

    @abstractmethod
    def ack(self, keys: list[Any]) -> None: ...

    @abstractmethod
    def __len__(self) -> int: ...

    @abstractmethod
    def size_bytes(self) -> int: ...

    def close(self) -> None:
        pass
