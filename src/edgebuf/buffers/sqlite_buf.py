"""SQLite (WAL) tabanlı kalıcı tampon."""
from __future__ import annotations

import os
import sqlite3
import threading

from ..common import decode, encode
from .base import Buffer


class SqliteBuffer(Buffer):
    def __init__(self, path: str, max_messages: int = 0, synchronous: str = "NORMAL", **_opts):
        super().__init__(max_messages)
        self.path = str(path)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(f"PRAGMA synchronous={synchronous}")
        self._db.execute("CREATE TABLE IF NOT EXISTS buf("
                         "k INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL)")
        self._count = self._db.execute("SELECT COUNT(*) FROM buf").fetchone()[0]

    def put(self, msg: dict) -> None:
        body = encode(msg)
        with self._lock:
            db = self._db
            db.execute("BEGIN")
            if self.max_messages > 0 and self._count >= self.max_messages:
                excess = self._count - self.max_messages + 1
                db.execute("DELETE FROM buf WHERE k IN (SELECT k FROM buf ORDER BY k LIMIT ?)",
                           (excess,))
                self._count -= excess
                self.dropped += excess
            db.execute("INSERT INTO buf(body) VALUES (?)", (body,))
            db.execute("COMMIT")
            self._count += 1

    def peek(self, n: int):
        with self._lock:
            rows = self._db.execute("SELECT k, body FROM buf ORDER BY k LIMIT ?", (n,)).fetchall()
        return [(k, decode(b)) for k, b in rows]

    def ack(self, keys) -> None:
        keys = list(keys)
        if not keys:
            return
        with self._lock:
            db = self._db
            db.execute("BEGIN")
            deleted = 0
            for i in range(0, len(keys), 500):
                chunk = keys[i:i + 500]
                cur = db.execute(
                    f"DELETE FROM buf WHERE k IN ({','.join('?' * len(chunk))})", chunk)
                deleted += cur.rowcount
            db.execute("COMMIT")
            self._count -= deleted

    def __len__(self) -> int:
        return self._count

    def size_bytes(self) -> int:
        total = 0
        for p in (self.path, self.path + "-wal"):
            try:
                total += os.path.getsize(p)
            except OSError:
                pass
        return total

    def close(self) -> None:
        with self._lock:
            try:
                self._db.close()
            except Exception:
                pass
