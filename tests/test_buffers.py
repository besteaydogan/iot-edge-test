import threading
import time

import pytest

from edgebuf.buffers import make_buffer
from edgebuf.common import make_message
from edgebuf.sensors import SensorFleet


@pytest.fixture(params=["ram", "sqlite"])
def mk(request, tmp_path):
    def f(max_messages=0, name="b.db"):
        return make_buffer(request.param, path=tmp_path / name, max_messages=max_messages)
    return f


def msgs(n, start=0):
    return [make_message("s01", 0, i) for i in range(start, start + n)]


def test_fifo_peek_ack(mk):
    b = mk()
    for m in msgs(10):
        b.put(m)
    assert len(b) == 10
    p = b.peek(4)
    assert [m["seq"] for _, m in p] == [0, 1, 2, 3]
    assert len(b) == 10 and len(b.peek(4)) == 4  # non-destructive
    b.ack([k for k, _ in p])
    assert len(b) == 6
    assert [m["seq"] for _, m in b.peek(100)] == list(range(4, 10))
    # arbitrary ack
    allp = b.peek(100)
    b.ack([allp[1][0], allp[3][0]])
    assert [m["seq"] for _, m in b.peek(100)] == [4, 6, 8, 9]
    b.close()


def test_drop_oldest(mk):
    b = mk(max_messages=5)
    for m in msgs(8):
        b.put(m)
    assert len(b) == 5 and b.dropped == 3
    assert [m["seq"] for _, m in b.peek(10)] == [3, 4, 5, 6, 7]
    b.close()


def test_size_grows(mk):
    b = mk()
    s0 = b.size_bytes()
    for m in msgs(200):
        b.put(m)
    assert b.size_bytes() > s0
    b.close()


def test_threadsafe(mk):
    b = mk()
    def w(i):
        for m in msgs(250, i * 1000):
            b.put(m)
    ts = [threading.Thread(target=w, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(b) == 1000
    items = b.peek(2000)
    assert len({m["seq"] for _, m in items}) == 1000
    keys = [k for k, _ in items]
    assert keys == sorted(keys)
    b.close()


def test_sqlite_persistence(tmp_path):
    p = tmp_path / "p.db"
    b = make_buffer("sqlite", path=p)
    for m in msgs(20):
        b.put(m)
    b.ack([k for k, _ in b.peek(5)])
    b.close()
    b2 = make_buffer("sqlite", path=p)
    assert len(b2) == 15
    assert b2.peek(1)[0][1]["seq"] == 5
    b2.close()


def test_sensor_fleet_rate():
    got = []
    f = SensorFleet(5, 100, got.append, 0, 100)
    f.start()
    time.sleep(1.0)
    f.stop()
    assert 80 <= len(got) <= 120
    assert {m["sensor"] for m in got} == {f"s0{i}" for i in range(1, 6)}
