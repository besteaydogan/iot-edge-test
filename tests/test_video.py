import json

import pandas as pd
import pytest

from edgebuf import analysis, video

MB = 1024 * 1024


def make_run(raw, scenario, strategy, lost=0):
    d = raw / f"{scenario}_{strategy}_r10_o5_rep1"
    d.mkdir(parents=True)
    t0, t_down, t_up = 1000.0, 1002.0, 1007.0
    meta = dict(run_id=d.name, scenario=scenario, strategy=strategy, rate=10, outage_s=5, rep=1,
                sensors=1, payload=200, max_messages=0, t_start=t0, t_down=t_down, t_up=t_up,
                t_kill=1004.0 if scenario == "crash" else None, t_restart=None,
                t_prod_end=t0 + 10, t_end=t0 + 15)
    (d / "meta.json").write_text(json.dumps(meta))
    n = 100
    prod = pd.DataFrame({"id": [f"s0-0-{i:06d}" for i in range(n)], "sensor": "s0", "inst": 0,
                         "seq": range(n), "t_gen": [t0 + i * 0.1 for i in range(n)], "put_us": [10.0] * n})
    prod.to_csv(d / "produced.csv", index=False)
    rec = prod.iloc[lost:].copy()
    rec["t_send"] = rec["t_gen"] + 0.05
    rec["t_recv"] = rec["t_gen"] + 0.1
    rec[["id", "t_gen", "t_send", "t_recv"]].to_csv(d / "received.csv", index=False)
    pd.DataFrame({"t": [t0 + 0.5 * i for i in range(30)], "inst": 0, "rss_bytes": [50 * MB] * 30,
                  "buf_len": range(30), "buf_bytes": [MB] * 30, "dropped": 0, "connected": 1,
                  "sent_total": 0, "acked_total": 0}).to_csv(d / "gw_stats.csv", index=False)


def test_video(tmp_path):
    res = tmp_path / "res"
    raw = res / "raw"
    make_run(raw, "outage", "ram")
    make_run(raw, "outage", "sqlite")
    make_run(raw, "crash", "ram", lost=30)
    make_run(raw, "crash", "sqlite")
    out = res / "video" / "demo.gif"
    assert video.main(["--results", str(res), "--out", str(out), "--speed", "5", "--fps", "2"]) == 0
    assert out.exists() and out.stat().st_size > 0
    man = json.loads((res / "video" / "video_manifest.json").read_text(encoding="utf-8"))
    assert {s["scene"] for s in man["scenes"]} == {1, 2, 3, 4, 5, 6, 7}

    for s in man["scenes"]:
        if s["scene"] not in (3, 5):
            continue
        for strat, c in s["counters"].items():
            rid = next(r for r in s["run_ids"] if f"_{strat}_" in r)
            m = analysis.compute_metrics(analysis.load_run(raw / rid))
            assert c["produced"] == m["produced"]
            assert c["delivered_unique"] == m["received_unique"]
            assert c["lost"] == m["lost"]
    crash = next(s for s in man["scenes"] if s["scene"] == 5)
    assert crash["counters"]["ram"]["lost"] == 30 and crash["counters"]["sqlite"]["lost"] == 0


def test_video_missing_scenario(tmp_path):
    res = tmp_path / "res"
    make_run(res / "raw", "outage", "ram")
    out = res / "v.gif"
    assert video.main(["--results", str(res), "--out", str(out), "--speed", "8", "--fps", "1"]) == 0
    man = json.loads((res / "video_manifest.json").read_text(encoding="utf-8"))
    assert 5 not in {s["scene"] for s in man["scenes"]}
