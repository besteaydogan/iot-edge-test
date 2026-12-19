"""Merkezi sunucu/toplayici sureci (docs/02_MIMARI.md 3.5).

python -m edgebuf.collector --broker-port 18830 --out results/raw/<id>/received.csv
"""
from __future__ import annotations

import argparse
import csv
import signal
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt

from .common import HOST, QOS, RECEIVED_COLS, TOPIC_PREFIX, decode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="MQTT collector")
    ap.add_argument("--broker-port", type=int, default=18830)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stop_file = Path(str(out) + ".stop")
    if stop_file.exists():
        stop_file.unlink()

    stop = threading.Event()
    lock = threading.Lock()
    rows: list = []

    def _sig(*_):
        stop.set()

    signal.signal(signal.SIGTERM, _sig)
    try:
        signal.signal(signal.SIGINT, _sig)
    except Exception:
        pass

    def on_connect(client, userdata, flags, reason_code, properties=None):
        client.subscribe(f"{TOPIC_PREFIX}/#", qos=QOS)

    def on_message(client, userdata, msg):
        t_recv = time.time()
        try:
            d = decode(msg.payload)
            row = [d["id"], d.get("t_gen", ""), d.get("t_send", ""), repr(t_recv)]
        except Exception:
            return
        with lock:
            rows.append(row)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="collector")
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(0.2, 1)

    f = open(out, "w", newline="", encoding="utf-8")
    w = csv.writer(f)
    w.writerow(RECEIVED_COLS)
    f.flush()

    def flush():
        with lock:
            batch = rows[:]
            rows.clear()
        if batch:
            w.writerows(batch)
        f.flush()

    try:
        while not stop.is_set():
            try:
                client.connect(args.host, args.broker_port, keepalive=30)
                break
            except OSError:
                time.sleep(0.2)
        client.loop_start()
        last = time.time()
        while not stop.is_set():
            if stop_file.exists():
                break
            time.sleep(0.05)
            if time.time() - last >= 0.25:
                flush()
                last = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            client.disconnect()
            client.loop_stop()
        except Exception:
            pass
        flush()
        f.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
