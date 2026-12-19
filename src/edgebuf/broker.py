"""Minimal MQTT 3.1.1 broker (QoS 0/1, no retain/QoS2/persistent sessions). Stdlib only."""
from __future__ import annotations

import argparse
import socket
import threading
import time

from .common import BROKER_PORT, HOST


def encode_remaining(n: int) -> bytes:
    """MQTT remaining-length varint."""
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        out.append(b | 0x80 if n else b)
        if not n:
            return bytes(out)


def topic_matches(flt: str, topic: str) -> bool:
    f, t = flt.split("/"), topic.split("/")
    for i, part in enumerate(f):
        if part == "#":
            return True
        if i >= len(t) or (part != "+" and part != t[i]):
            return False
    return len(f) == len(t)


def _str(data: bytes, pos: int) -> tuple[str, int]:
    n = int.from_bytes(data[pos:pos + 2], "big")
    return data[pos + 2:pos + 2 + n].decode("utf-8", "replace"), pos + 2 + n


class _Client:
    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.client_id = ""
        self.subs: dict[str, int] = {}      # filter -> granted qos
        self.send_lock = threading.Lock()
        self.pid = 0
        self.closed = False

    def send(self, data: bytes) -> None:
        try:
            with self.send_lock:
                self.sock.sendall(data)
        except OSError:
            self.close()

    def next_pid(self) -> int:
        self.pid = self.pid % 65535 + 1
        return self.pid

    def close(self) -> None:
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class Broker:
    def __init__(self, host: str = HOST, port: int = BROKER_PORT):
        self.host, self.port = host, port
        self._lock = threading.Lock()          # guards _clients
        self._clients: dict[int, _Client] = {}  # id(client) -> client
        self._ids: dict[str, _Client] = {}      # client_id -> client (takeover)
        self._srv: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(128)
        srv.settimeout(0.2)
        self._srv = srv
        self.port = srv.getsockname()[1]  # supports port=0
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True, name="broker-accept")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        if self._srv:
            self._srv.close()
            self._srv = None
        with self._lock:
            clients = list(self._clients.values())
        for c in clients:
            c.close()

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                sock, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(None)
            c = _Client(sock)
            with self._lock:
                self._clients[id(c)] = c
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    # -- per-connection loop -----------------------------------------------
    def _serve(self, c: _Client) -> None:
        buf = bytearray()
        try:
            while not self._stop.is_set():
                chunk = c.sock.recv(65536)
                if not chunk:
                    break
                buf += chunk
                while True:
                    pkt = self._next_packet(buf)
                    if pkt is None:
                        break
                    if not self._handle(c, *pkt):
                        return
        except (OSError, ValueError, IndexError):
            pass
        finally:
            self._drop(c)

    @staticmethod
    def _next_packet(buf: bytearray):
        """Pop one complete packet from buf -> (first_byte, body) or None."""
        if len(buf) < 2:
            return None
        mult, rem, i = 1, 0, 1
        while True:
            if i >= len(buf):
                return None
            b = buf[i]
            rem += (b & 0x7F) * mult
            i += 1
            if not b & 0x80:
                break
            mult *= 128
            if mult > 128 ** 3:
                raise ValueError("bad remaining length")
        if len(buf) < i + rem:
            return None
        first, body = buf[0], bytes(buf[i:i + rem])
        del buf[:i + rem]
        return first, body

    def _handle(self, c: _Client, first: int, body: bytes) -> bool:
        """Process one packet; return False to end the connection."""
        ptype = first >> 4
        if ptype == 3:
            self._on_publish(c, first, body)
        elif ptype == 1:
            return self._on_connect(c, body)
        elif ptype == 8:
            self._on_subscribe(c, body)
        elif ptype == 10:
            self._on_unsubscribe(c, body)
        elif ptype == 12:
            c.send(b"\xd0\x00")
        elif ptype == 14:
            return False
        # PUBACK (4) from subscribers and others are ignored
        return True

    def _on_connect(self, c: _Client, body: bytes) -> bool:
        _, pos = _str(body, 0)
        level = body[pos]
        if level != 4:
            c.send(b"\x20\x02\x00\x01")  # unacceptable protocol version
            return False
        flags = body[pos + 1]
        keepalive = int.from_bytes(body[pos + 2:pos + 4], "big")
        cid, _ = _str(body, pos + 4)
        if not cid:
            cid = f"auto-{id(c)}"
        c.client_id = cid
        if keepalive:
            c.sock.settimeout(keepalive * 1.5)
        with self._lock:
            old = self._ids.get(cid)
            self._ids[cid] = c
        if old is not None and old is not c:
            old.close()  # session takeover per spec
        c.send(b"\x20\x02\x00\x00")
        return True

    def _on_publish(self, c: _Client, first: int, body: bytes) -> None:
        qos = (first >> 1) & 3
        if qos > 1:
            raise ValueError("QoS2 unsupported")
        topic, pos = _str(body, 0)
        if qos:
            pid = body[pos:pos + 2]
            pos += 2
            c.send(b"\x40\x02" + pid)
        payload = body[pos:]
        tb = topic.encode()
        targets = []
        with self._lock:
            for s in self._clients.values():
                if s.closed:
                    continue
                best = -1
                for flt, q in list(s.subs.items()):
                    if topic_matches(flt, topic):
                        best = max(best, q)
                if best >= 0:
                    targets.append((s, min(qos, best)))
        for s, q in targets:
            head = len(tb).to_bytes(2, "big") + tb
            if q:
                head += s.next_pid().to_bytes(2, "big")
            rest = head + payload
            s.send(bytes([0x30 | (q << 1)]) + encode_remaining(len(rest)) + rest)

    def _on_subscribe(self, c: _Client, body: bytes) -> None:
        pid, pos, codes = body[:2], 2, bytearray()
        with self._lock:
            while pos < len(body):
                flt, pos = _str(body, pos)
                q = min(body[pos] & 3, 1)
                pos += 1
                c.subs[flt] = q
                codes.append(q)
        c.send(bytes([0x90]) + encode_remaining(2 + len(codes)) + pid + bytes(codes))

    def _on_unsubscribe(self, c: _Client, body: bytes) -> None:
        pid, pos = body[:2], 2
        with self._lock:
            while pos < len(body):
                flt, pos = _str(body, pos)
                c.subs.pop(flt, None)
        c.send(b"\xb0\x02" + pid)

    def _drop(self, c: _Client) -> None:
        c.close()
        with self._lock:
            self._clients.pop(id(c), None)
            if self._ids.get(c.client_id) is c:
                del self._ids[c.client_id]


def main() -> None:
    ap = argparse.ArgumentParser(description="Minimal MQTT 3.1.1 broker")
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=BROKER_PORT)
    a = ap.parse_args()
    b = Broker(a.host, a.port)
    b.start()
    print(f"broker listening on {a.host}:{b.port}", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        b.stop()


if __name__ == "__main__":
    main()
