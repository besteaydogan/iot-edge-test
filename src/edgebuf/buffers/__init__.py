from .base import Buffer
from .ram import RamBuffer
from .sqlite_buf import SqliteBuffer


def make_buffer(strategy: str, path=None, max_messages: int = 0, **opts) -> Buffer:
    if strategy == "ram":
        return RamBuffer(max_messages=max_messages)
    if strategy == "sqlite":
        if path is None:
            raise ValueError("sqlite strategy requires path")
        return SqliteBuffer(path, max_messages=max_messages, **opts)
    raise ValueError(f"unknown strategy: {strategy}")


__all__ = ["Buffer", "RamBuffer", "SqliteBuffer", "make_buffer"]
