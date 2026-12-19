import json

import pandas as pd
import pytest

from edgebuf import analysis

MB = 1024 * 1024


def make_run(raw, strategy, lost_ids=(), dup=1):
    d = raw / f"outage_{strategy}_r10_o5_rep1"
    d.mkdir(parents=True)
    t0, t_down, t_up = 1000.0, 1002.0, 1007.0
    meta = dict(run_id=d.name, scenario="outage", strategy=strategy, rate=10, outage_s=5, rep=1,
                sensors=1, payload=200, max_messages=0, t_start=t0, t_down=t_down, t_up=t_up,
                t_kill=None, t_restart=None, t_prod_end=t0 + 10, t_end=t0 + 15)
    (d / "meta.json").write_text(json.dumps(meta))
    n = 100
    prod = pd.DataFrame({"id": [f"s0-0-{i:06d}" for i in range(n)], "sensor": "s0", "inst": 0,
                         "seq": range(n), "t_gen": [t0 + i * 0.1 for i in range(n)],
                         "put_us": [10.0] * 90 + [1000.0] * 10})
    prod.to_csv(d / "produced.csv", index=False)
    rec = prod[~prod["id"].isin(lost_ids)].copy()
    rec["t_send"] = rec["t_gen"] + 0.05
    rec["t_recv"] = rec["t_gen"] + 0.1
    # messages generated before t_up arrive at t_up + 1.5 at the latest
    late = rec["t_gen"] < t_up
    rec.loc[late & (rec["t_gen"] >= t_down), "t_recv"] = t_up + 0.5
    rec.iloc[[late.values.nonzero()[0][-1]], rec.columns.get_loc("t_recv")] = t_up + 1.5
    rec = pd.concat([rec, rec.iloc[:dup]])
    rec[["id", "t_gen", "t_send", "t_recv"]].to_csv(d / "received.csv", index=False)
    stats = pd.DataFrame({"t": [t0 + 0.5 * i for i in range(20)], "inst": 0,
                          "rss_bytes": [50 * MB] * 5 + [60 * MB] * 15,
                          "buf_len": range(20), "buf_bytes": [2 * MB] * 20, "dropped": 0,
                          "connected": 1, "sent_total": 0, "acked_total": 0})
    stats.to_csv(d / "gw_stats.csv", index=False)


def test_analysis(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "res"
    make_run(raw, "ram", lost_ids=["s0-0-000010", "s0-0-000011"], dup=3)
    make_run(raw, "sqlite")
    assert analysis.main(["--raw", str(raw), "--out", str(out)]) == 0

    df = pd.read_csv(out / "summary.csv").set_index("strategy")
    ram, sq = df.loc["ram"], df.loc["sqlite"]
    assert ram["delivery_rate"] == pytest.approx(0.98)
    assert ram["lost"] == 2 and ram["duplicates"] == 3
    assert sq["delivery_rate"] == 1.0 and sq["lost"] == 0 and sq["duplicates"] == 1
    assert sq["drain_s"] == pytest.approx(1.5, abs=1e-6)
    assert ram["rss_delta_mb"] == pytest.approx(10.0)
    assert sq["disk_peak_mb"] == pytest.approx(2.0)
    assert pd.isna(ram["disk_peak_mb"])
    assert sq["put_us_p50"] == 10.0

    assert (out / "summary_agg.csv").exists()
    for f in ["delivery_rate.png", "drain_vs_rate.png", "put_latency.png",
              "timeline_outage_ram.png", "timeline_outage_sqlite.png"]:
        assert (out / "figures" / f).exists(), f
    md = (out / "RESULTS.md").read_text(encoding="utf-8")
    assert "H1" in md and "H5" in md and "figures/delivery_rate.png" in md


def test_analysis_with_direct_baseline(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "res"
    make_run(raw, "ram")
    make_run(raw, "sqlite")
    # direct: kesinti sirasinda (t_gen 1002..1007) uretilen 50 mesaj kayip
    make_run(raw, "direct", lost_ids=[f"s0-0-{i:06d}" for i in range(20, 70)], dup=0)
    assert analysis.main(["--raw", str(raw), "--out", str(out)]) == 0

    df = pd.read_csv(out / "summary.csv").set_index("strategy")
    d = df.loc["direct"]
    assert d["delivery_rate"] == pytest.approx(0.5)
    assert d["lost"] == 50
    assert d["outage_frac"] == pytest.approx(0.5)
    assert (out / "figures" / "timeline_outage_direct.png").exists()
    md = (out / "RESULTS.md").read_text(encoding="utf-8")
    assert "**H6**" in md and "direct teslim=50%" in md
