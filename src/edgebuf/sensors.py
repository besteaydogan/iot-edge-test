"""Sensör üreticileri: her sensör bir thread, deadline tabanlı zamanlama."""
from __future__ import annotations

import threading
import time

from .common import make_message, topic_for  # noqa: F401


class SensorFleet:
    def __init__(self, n_sensors, total_rate, on_message, instance=0, payload_bytes=200):
        self.n = n_sensors
        self.rate = total_rate / n_sensors
        self.on_message = on_message
        self.instance = instance
        self.payload = payload_bytes
        self._stop = threading.Event()
        self._threads = []
        self.generated = 0

    def _run(self, sid: str, offset: float):
        period = 1.0 / self.rate
        nxt = time.perf_counter() + offset
        seq = 0
        while not self._stop.is_set():
            delay = nxt - time.perf_counter()
            if delay > 0:
                if self._stop.wait(delay):
                    break
            seq += 1
            self.on_message(make_message(sid, self.instance, seq, self.payload))
            nxt += period
            # çok geride kalındıysa (ör. ağır put) birikmiş patlamayı sınırla
            lag = time.perf_counter() - nxt
            if lag > 1.0:
                nxt += lag

    def start(self):
        t0 = 1.0 / self.rate
        for i in range(self.n):
            sid = f"s{i + 1:02d}"
            th = threading.Thread(target=self._run, args=(sid, t0 * i / self.n),
                                  name=sid, daemon=True)
            self._threads.append(th)
            th.start()

    def stop(self):
        self._stop.set()
        for th in self._threads:
            th.join(timeout=5)
