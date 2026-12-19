"""Gateway süreci (docs/02_MIMARI.md §3.4)."""
from __future__ import annotations

import argparse
import csv
import os
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import psutil

from .buffers import make_buffer
from .common import (GW_STATS_COLS, HOST, MAX_INFLIGHT, PRODUCED_COLS, QOS,
                     STATS_INTERVAL_S, encode, now, topic_for)
from .sensors import SensorFleet

ACK_TIMEOUT_S = 5.0
DIRECT_FLUSH_S = 5.0


class DirectSink:
    """'direct' stratejisi (baseline): uygulama tamponu yok.

    Mesaj üretildiği anda QoS1 ile gönderilir; bağlantı yoksa düşürülür (dropped).
    Paho'nun kendi kuyruğu da kullanılmaz: bağlı değilken publish çağrılmaz.
    Buffer arayüzünün gateway'in istatistik ve kapanışta kullandığı kısmını sağlar.
    """

    def __init__(self):
        self.dropped = 0
        self._lock = threading.Lock()

    def drop(self) -> None:
        with self._lock:
            self.dropped += 1

    def __len__(self) -> int:
        return 0

    def size_bytes(self) -> int:
        return 0

    def close(self) -> None:
        pass


def _open_csv(path: Path, cols):
    new = not path.exists() or path.stat().st_size == 0
    f = open(path, "a", newline="", encoding="utf-8")
    w = csv.writer(f)
    if new:
        w.writerow(cols)
        f.flush()
    return f, w


def main(argv=None):
    ap = argparse.ArgumentParser(prog="edgebuf.gateway")
    ap.add_argument("--strategy", choices=["ram", "sqlite", "direct"], required=True)
    ap.add_argument("--rate", type=float, default=200)
    ap.add_argument("--sensors", type=int, default=10)
    ap.add_argument("--payload", type=int, default=200)
    ap.add_argument("--broker-port", type=int, default=18831)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--instance", type=int, default=0)
    ap.add_argument("--max-messages", type=int, default=0)
    ap.add_argument("--sqlite-sync", default="NORMAL")
    ap.add_argument("--duration", type=float, default=60)
    ap.add_argument("--drain-timeout", type=float, default=120)
    a = ap.parse_args(argv)

    run_dir = Path(a.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    direct = a.strategy == "direct"
    buf = DirectSink() if direct else make_buffer(
        a.strategy, path=run_dir / "buffer.db", max_messages=a.max_messages,
        synchronous=a.sqlite_sync)

    # --- MQTT
    state = {"connected": False, "sent": 0, "acked": 0}
    acked_mids: set = set()
    mid_cv = threading.Condition()

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gw-{a.instance}",
                      clean_session=True)
    cli.reconnect_delay_set(0.2, 1)

    def on_connect(c, u, flags, rc, props=None):
        state["connected"] = (not rc.is_failure) if hasattr(rc, "is_failure") else rc == 0

    def on_disconnect(c, u, flags, rc, props=None):
        state["connected"] = False
        with mid_cv:
            mid_cv.notify_all()

    def on_publish(c, u, mid, rc=None, props=None):
        if direct:
            state["acked"] += 1
            return
        with mid_cv:
            acked_mids.add(mid)
            mid_cv.notify_all()

    cli.on_connect = on_connect
    cli.on_disconnect = on_disconnect
    cli.on_publish = on_publish
    cli.connect_async(HOST, a.broker_port, keepalive=5)
    cli.loop_start()

    # --- produced.csv
    pf, pw = _open_csv(run_dir / "produced.csv", PRODUCED_COLS)
    plock = threading.Lock()

    def on_message(msg):
        t0 = time.perf_counter()
        if direct:
            us = ""  # düşen mesajın yazma maliyeti yok: put_us boş kalır
            if state["connected"]:
                msg["t_send"] = now()
                info = cli.publish(topic_for(msg["sensor"]), encode(msg), qos=QOS)
                if info.rc == mqtt.MQTT_ERR_SUCCESS:
                    state["sent"] += 1
                    us = int((time.perf_counter() - t0) * 1e6)
                else:
                    buf.drop()
            else:
                buf.drop()
        else:
            buf.put(msg)
            us = int((time.perf_counter() - t0) * 1e6)
        with plock:
            pw.writerow([msg["id"], msg["sensor"], msg["inst"], msg["seq"],
                         f"{msg['t_gen']:.6f}", us])
            pf.flush()

    stop_all = threading.Event()

    # --- sender
    def sender():
        while not stop_all.is_set():
            if not state["connected"]:
                time.sleep(0.02)
                continue
            try:
                batch = buf.peek(MAX_INFLIGHT)
                if not batch:
                    time.sleep(0.005)
                    continue
                pending = {}
                for key, msg in batch:
                    if not state["connected"]:
                        break
                    m = dict(msg)
                    m["t_send"] = now()
                    info = cli.publish(topic_for(m["sensor"]), encode(m), qos=QOS)
                    if info.rc != mqtt.MQTT_ERR_SUCCESS:
                        break
                    pending[info.mid] = key
                    state["sent"] += 1
                deadline = time.monotonic() + ACK_TIMEOUT_S
                done = []
                with mid_cv:
                    while pending and state["connected"] and time.monotonic() < deadline:
                        for mid in [m for m in pending if m in acked_mids]:
                            acked_mids.discard(mid)
                            done.append(pending.pop(mid))
                        if pending:
                            mid_cv.wait(0.05)
                    for mid in [m for m in pending if m in acked_mids]:
                        acked_mids.discard(mid)
                        done.append(pending.pop(mid))
                    acked_mids.clear()
                if done:
                    buf.ack(done)
                    state["acked"] += len(done)
                if pending:  # bağlantı koptu / zaman aşımı: tamponda kalır
                    time.sleep(0.05)
            except Exception:
                time.sleep(0.05)

    # --- stats
    proc = psutil.Process(os.getpid())
    sf, sw = _open_csv(run_dir / "gw_stats.csv", GW_STATS_COLS)

    def write_stats():
        sw.writerow([f"{now():.6f}", a.instance, proc.memory_info().rss, len(buf),
                     buf.size_bytes(), buf.dropped, int(state["connected"]),
                     state["sent"], state["acked"]])
        sf.flush()

    def stats():
        while not stop_all.wait(STATS_INTERVAL_S):
            write_stats()

    if not direct:
        threading.Thread(target=sender, daemon=True).start()
    threading.Thread(target=stats, daemon=True).start()

    fleet = SensorFleet(a.sensors, a.rate, on_message, a.instance, a.payload)
    fleet.start()
    time.sleep(a.duration)
    fleet.stop()
    t_end = time.monotonic() + a.drain_timeout
    while len(buf) > 0 and time.monotonic() < t_end:
        time.sleep(0.1)
    if direct:  # yoldaki (PUBACK bekleyen) mesajların onayını kısa süre bekle
        t_flush = time.monotonic() + min(DIRECT_FLUSH_S, a.drain_timeout)
        while state["connected"] and state["acked"] < state["sent"] and time.monotonic() < t_flush:
            time.sleep(0.05)
    stop_all.set()
    time.sleep(0.05)
    write_stats()
    try:
        cli.disconnect()
        cli.loop_stop()
    except Exception:
        pass
    buf.close()
    pf.close()
    sf.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
