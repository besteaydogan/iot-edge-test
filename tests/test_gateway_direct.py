"""direct stratejisi: baglanti yokken mesajlar tamponlanmadan dusurulur."""
import socket
import subprocess
import sys
import time

import pandas as pd

from edgebuf.broker import Broker
from edgebuf.common import ROOT
from edgebuf.netem import NetEm


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_direct_drops_during_outage(tmp_path):
    bport, pport = free_port(), free_port()
    broker = Broker(port=bport)
    broker.start()
    netem = NetEm(pport, bport)
    netem.start()
    run_dir = tmp_path / "run"
    env = {"PYTHONPATH": str(ROOT / "src"), "PYTHONUNBUFFERED": "1",
           **{k: v for k, v in __import__("os").environ.items() if k != "PYTHONPATH"}}
    gw = subprocess.Popen([sys.executable, "-m", "edgebuf.gateway", "--strategy", "direct",
                           "--rate", "100", "--sensors", "2", "--broker-port", str(pport),
                           "--run-dir", str(run_dir), "--duration", "4", "--drain-timeout", "5"],
                          cwd=str(ROOT), env=env)
    try:
        time.sleep(1.5)
        netem.down()
        time.sleep(1.5)
        netem.up()
        assert gw.wait(timeout=30) == 0
    finally:
        if gw.poll() is None:
            gw.kill()
        netem.stop()
        broker.stop()

    prod = pd.read_csv(run_dir / "produced.csv")
    st = pd.read_csv(run_dir / "gw_stats.csv")
    last = st.iloc[-1]
    dropped = int(last["dropped"])
    assert dropped > 50                       # ~1.5 sn x 100 msg/s kesintide dusmeli
    assert last["buf_len"] == 0 and st["buf_len"].max() == 0
    assert prod["put_us"].isna().sum() == dropped   # dusenlerin yazma maliyeti yok
    assert last["sent_total"] == len(prod) - dropped
    assert last["acked_total"] > 0
    assert not (run_dir / "buffer.db").exists()
