"""Ortak sabitler ve mesaj şeması. Tüm modüller bu sözleşmeye uyar (docs/02_MIMARI.md)."""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

HOST = "127.0.0.1"
BROKER_PORT = 18830
PROXY_PORT = 18831
TOPIC_PREFIX = "iot"
QOS = 1
MAX_INFLIGHT = 100
STATS_INTERVAL_S = 0.5

PRODUCED_COLS = ["id", "sensor", "inst", "seq", "t_gen", "put_us"]
RECEIVED_COLS = ["id", "t_gen", "t_send", "t_recv"]
GW_STATS_COLS = ["t", "inst", "rss_bytes", "buf_len", "buf_bytes", "dropped",
                 "connected", "sent_total", "acked_total"]
META_KEYS = ["run_id", "scenario", "strategy", "rate", "outage_s", "rep", "sensors",
             "payload", "max_messages", "t_start", "t_down", "t_up", "t_kill",
             "t_restart", "t_prod_end", "t_end"]

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "experiments.json"
RESULTS_DIR = ROOT / "results"


def now() -> float:
    return time.time()


def make_message(sensor: str, inst: int, seq: int, payload_bytes: int = 200) -> dict:
    """Sensör mesajı. 'pad' alanı JSON boyutunu ~payload_bytes'a tamamlar."""
    msg = {"id": f"{sensor}-{inst}-{seq:06d}", "sensor": sensor, "inst": inst, "seq": seq,
           "t_gen": now(), "t_send": 0.0, "val": round(random.uniform(15, 35), 2), "pad": ""}
    base = len(json.dumps(msg))
    msg["pad"] = "x" * max(0, payload_bytes - base)
    return msg


def topic_for(sensor: str) -> str:
    return f"{TOPIC_PREFIX}/{sensor}"


def encode(msg: dict) -> str:
    return json.dumps(msg, separators=(",", ":"))


def decode(data: str | bytes) -> dict:
    return json.loads(data)


def load_profile(name: str) -> dict:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    prof = dict(cfg["defaults"])
    prof.update(cfg["profiles"][name])
    return prof
