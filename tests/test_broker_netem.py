"""Broker and NetEm tests using paho-mqtt 2.x clients."""
import socket
import threading
import time

import paho.mqtt.client as mqtt
import pytest

from edgebuf.broker import Broker, topic_matches
from edgebuf.netem import NetEm


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def make_client(cid, port, on_message=None, reconnect=False):
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid, protocol=mqtt.MQTTv311)
    st = {"connected": threading.Event(), "disc": threading.Event(), "subbed": threading.Event()}
    c.on_connect = lambda cl, u, f, rc, p=None: st["connected"].set() if not rc.is_failure else None
    c.on_disconnect = lambda cl, u, f, rc, p=None: (st["connected"].clear(), st["disc"].set())
    c.on_subscribe = lambda *a: st["subbed"].set()
    if on_message:
        c.on_message = on_message
    if reconnect:
        c.reconnect_delay_set(0.1, 0.5)
    c.connect_async("127.0.0.1", port, keepalive=30) if reconnect else c.connect("127.0.0.1", port, keepalive=30)
    c.loop_start()
    return c, st


@pytest.fixture
def broker():
    b = Broker(port=free_port())
    b.start()
    yield b
    b.stop()


def test_topic_matching():
    assert topic_matches("iot/#", "iot/s1")
    assert topic_matches("iot/+", "iot/s1")
    assert not topic_matches("iot/+", "iot/s1/x")
    assert topic_matches("#", "a/b/c")
    assert topic_matches("a/+/c", "a/b/c")
    assert not topic_matches("a/b", "a/c")


def test_roundtrip_and_wildcards(broker):
    got = []
    sub, st = make_client("sub", broker.port, lambda c, u, m: got.append((m.topic, m.payload, m.qos)))
    assert st["connected"].wait(5)
    sub.subscribe([("iot/#", 1), ("x/+/y", 0)])
    assert st["subbed"].wait(5)
    pub, pst = make_client("pub", broker.port)
    assert pst["connected"].wait(5)
    pub.publish("iot/s1", b"hello", qos=1).wait_for_publish(5)
    pub.publish("x/a/y", b"w", qos=1).wait_for_publish(5)
    pub.publish("x/a/b/y", b"no", qos=1).wait_for_publish(5)
    pub.publish("other", b"no", qos=1).wait_for_publish(5)
    assert wait_for(lambda: len(got) >= 2)
    time.sleep(0.2)
    assert sorted(got) == [("iot/s1", b"hello", 1), ("x/a/y", b"w", 0)]
    sub.unsubscribe("iot/#")
    time.sleep(0.3)
    pub.publish("iot/s2", b"z", qos=1).wait_for_publish(5)
    time.sleep(0.3)
    assert len(got) == 2
    for c in (sub, pub):
        c.disconnect(); c.loop_stop()


def test_2000_messages_no_loss(broker):
    got = set()
    sub, st = make_client("sub", broker.port, lambda c, u, m: got.add(m.payload))
    assert st["connected"].wait(5)
    sub.subscribe("iot/#", 1)
    assert st["subbed"].wait(5)
    pub, pst = make_client("pub", broker.port)
    assert pst["connected"].wait(5)
    pub._max_inflight_messages = 100
    pad = b"x" * 190
    t0 = time.time()
    infos = [pub.publish(f"iot/s{i % 10}", b"%06d" % i + pad, qos=1) for i in range(2000)]
    for i in infos:
        i.wait_for_publish(15)
    assert wait_for(lambda: len(got) == 2000, 15)
    assert time.time() - t0 < 15
    for c in (sub, pub):
        c.disconnect(); c.loop_stop()


def test_netem_outage_and_recovery(broker):
    px = NetEm(listen_port=free_port(), target_port=broker.port)
    px.start()
    try:
        got = []
        sub, st = make_client("sub", broker.port, lambda c, u, m: got.append(m.payload))
        assert st["connected"].wait(5)
        sub.subscribe("iot/#", 1)
        assert st["subbed"].wait(5)

        cli, cst = make_client("viaproxy", px.listen_port, reconnect=True)
        assert cst["connected"].wait(5)
        cli.publish("iot/a", b"1", qos=1).wait_for_publish(5)
        assert wait_for(lambda: got == [b"1"])

        px.down()
        assert not px.is_up
        assert cst["disc"].wait(5)
        assert wait_for(lambda: not cli.is_connected(), 3)
        # cannot connect while down
        assert not cst["connected"].wait(1.0)
        # a fresh raw connection is closed immediately
        s = socket.create_connection(("127.0.0.1", px.listen_port), timeout=2)
        s.settimeout(2)
        assert s.recv(1) == b""
        s.close()

        px.up()
        assert px.is_up
        assert cst["connected"].wait(8)
        cli.publish("iot/a", b"2", qos=1).wait_for_publish(5)
        assert wait_for(lambda: got == [b"1", b"2"])
        assert [e for _, e in px.events] == ["down", "up"]
        for c in (sub, cli):
            c.disconnect(); c.loop_stop()
    finally:
        px.stop()


def test_stop_frees_port():
    port = free_port()
    for _ in range(2):
        b = Broker(port=port)
        b.start()
        b.stop()
