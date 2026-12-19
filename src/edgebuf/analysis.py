"""Metrik hesaplama, ozet tablolar, grafikler ve RESULTS.md (docs/02_MIMARI.md 3.7, 6)."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

MB = 1024 * 1024
COLORS = {"ram": "#1f77b4", "sqlite": "#ff7f0e", "direct": "#7f7f7f"}
STRATEGY_ORDER = ["ram", "sqlite", "direct"]  # direct: tamponsuz baseline
GROUP = ["scenario", "strategy", "rate", "outage_s"]
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
        9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
        16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042}
METRICS = ["delivery_rate", "lost", "duplicates", "put_us_p50", "put_us_p95", "put_us_p99",
           "residence_mean_s", "residence_p95_s", "residence_outage_mean_s", "residence_outage_p95_s",
           "e2e_ms_p50", "e2e_ms_p95", "e2e_ms_p99", "drain_s", "backlog_peak", "rss_peak_mb",
           "rss_delta_mb", "disk_peak_mb", "achieved_rate", "dropped", "outage_frac"]


def strategies_in(df) -> list[str]:
    """Veride bulunan stratejiler, sabit sırada (ram, sqlite, direct, sonra diğerleri)."""
    present = [str(x) for x in df["strategy"].dropna().unique()]
    return [s for s in STRATEGY_ORDER if s in present] + sorted(set(present) - set(STRATEGY_ORDER))


def _offsets(n: int, total: float = 0.8):
    w = total / max(n, 1)
    return w, [(i - (n - 1) / 2) * w for i in range(n)]


def t_crit(n: int) -> float:
    df = n - 1
    if df < 1:
        return float("nan")
    if df in T975:
        return T975[df]
    keys = [k for k in T975 if k <= df]
    return 1.96 if df > 30 else T975[max(keys)]


def _read(path: Path, cols=None) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(columns=cols or [])
    df = pd.read_csv(path, dtype=str)
    if "id" in df.columns:
        df = df[df["id"] != "id"]
    elif "t" in df.columns:
        df = df[df["t"] != "t"]
    for c in df.columns:
        if c not in ("id", "sensor"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _pct(s, q):
    s = pd.Series(s).dropna()
    return float(np.percentile(s, q)) if len(s) else float("nan")


def load_run(d: Path) -> dict:
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return {"meta": meta, "prod": _read(d / "produced.csv"), "recv": _read(d / "received.csv"),
            "stats": _read(d / "gw_stats.csv")}


def compute_metrics(run: dict) -> dict:
    m, prod, recv, st = run["meta"], run["prod"], run["recv"], run["stats"]
    out = {k: m.get(k) for k in ["run_id", "scenario", "strategy", "rate", "outage_s", "rep",
                                 "max_messages"]}
    nan = float("nan")
    pids = set(prod["id"]) if len(prod) else set()
    rids = set(recv["id"]) if len(recv) else set()
    P = len(pids)
    inter = pids & rids
    out["produced"] = P
    out["received_rows"] = len(recv)
    out["received_unique"] = len(rids)
    out["delivery_rate"] = len(inter) / P if P else nan
    out["lost"] = P - len(inter)
    out["duplicates"] = len(recv) - len(rids)
    pu = prod["put_us"] if len(prod) else pd.Series(dtype=float)
    out["put_us_p50"], out["put_us_p95"], out["put_us_p99"] = (_pct(pu, q) for q in (50, 95, 99))

    t_down, t_up = m.get("t_down"), m.get("t_up")
    first = (recv.groupby("id").agg(t_recv=("t_recv", "min"), t_send=("t_send", "min"))
             if len(recv) else pd.DataFrame(columns=["t_recv", "t_send"]))
    j = prod.drop_duplicates("id").set_index("id")[["t_gen"]].join(first, how="inner") if len(prod) else first
    if len(j):
        res = j["t_send"] - j["t_gen"]
        out["residence_mean_s"], out["residence_p95_s"] = float(res.mean()), _pct(res, 95)
        if t_down is not None and t_up is not None:
            inout = (j["t_gen"] >= t_down) & (j["t_gen"] < t_up)
            ro = res[inout]
            out["residence_outage_mean_s"] = float(ro.mean()) if len(ro) else nan
            out["residence_outage_p95_s"] = _pct(ro, 95)
            e2e = (j["t_recv"] - j["t_gen"])[~inout] * 1000
        else:
            out["residence_outage_mean_s"] = out["residence_outage_p95_s"] = nan
            e2e = (j["t_recv"] - j["t_gen"]) * 1000
        out["e2e_ms_p50"], out["e2e_ms_p95"], out["e2e_ms_p99"] = (_pct(e2e, q) for q in (50, 95, 99))
        if t_up is not None:
            pre = j[j["t_gen"] < t_up]
            out["drain_s"] = max(0.0, float(pre["t_recv"].max() - t_up)) if len(pre) else nan
        else:
            out["drain_s"] = nan
    else:
        for k in ["residence_mean_s", "residence_p95_s", "residence_outage_mean_s",
                  "residence_outage_p95_s", "e2e_ms_p50", "e2e_ms_p95", "e2e_ms_p99", "drain_s"]:
            out[k] = nan

    if len(st):
        out["backlog_peak"] = float(st["buf_len"].max())
        rss = st["rss_bytes"] / MB
        out["rss_peak_mb"] = float(rss.max())
        t_start = m.get("t_start")
        warm = st[st["t"] < t_down] if t_down is not None else st.iloc[:0]
        if t_start is not None and len(warm):
            warm = warm[warm["t"] >= t_start]
        base = (warm["rss_bytes"] / MB).mean() if len(warm) else rss.iloc[0]
        out["rss_delta_mb"] = float(rss.max() - base)
        out["disk_peak_mb"] = float(st["buf_bytes"].max() / MB) if m.get("strategy") == "sqlite" else nan
        out["dropped"] = float(st["dropped"].max())
    else:
        for k in ["backlog_peak", "rss_peak_mb", "rss_delta_mb", "disk_peak_mb", "dropped"]:
            out[k] = nan
    t_s, t_e = m.get("t_start"), m.get("t_prod_end")
    out["outage_frac"] = ((t_up - t_down) / (t_e - t_s)
                          if None not in (t_up, t_down, t_s, t_e) and t_e > t_s else nan)
    if P and len(prod):
        end = m.get("t_prod_end")
        start = prod["t_gen"].min()
        dur = (end - start) if end else (prod["t_gen"].max() - start)
        out["achieved_rate"] = P / dur if dur and dur > 0 else nan
    else:
        out["achieved_rate"] = nan
    return out


def aggregate(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(GROUP, dropna=False):
        r = dict(zip(GROUP, key))
        r["n"] = len(g)
        for c in METRICS:
            if c not in g:
                continue
            s = g[c].astype(float).dropna()
            n = len(s)
            mean = float(s.mean()) if n else float("nan")
            std = float(s.std(ddof=1)) if n > 1 else float("nan")
            r[f"{c}_mean"] = mean
            r[f"{c}_std"] = std
            r[f"{c}_ci95"] = t_crit(n) * std / math.sqrt(n) if n > 1 else float("nan")
        rows.append(r)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- figures
def _save(fig, path: Path):
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _err(a, col):
    c = f"{col}_ci95"
    e = a[c].fillna(0) if c in a else 0
    return e


def fig_delivery(agg, d: Path):
    a = agg.copy()
    a["lbl"] = a["scenario"] + "\n" + a["rate"].astype(str) + "/s, " + a["outage_s"].astype(str) + "s"
    labels = list(dict.fromkeys(a.sort_values(["scenario", "rate", "outage_s"])["lbl"]))
    fig, ax = plt.subplots(figsize=(max(7, 0.9 * len(labels) + 2), 4.5))
    strats = strategies_in(a)
    w, offs = _offsets(len(strats))
    for s, off in zip(strats, offs):
        sub = a[a["strategy"] == s].set_index("lbl").reindex(labels)
        ax.bar(np.arange(len(labels)) + off, sub["delivery_rate_mean"] * 100, w,
               yerr=_err(sub, "delivery_rate").values * 100, capsize=3, label=s, color=COLORS.get(s))
    ax.set_xticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Teslim orani (%)")
    ax.set_title("Teslim basari orani: senaryo x strateji (hata cubugu: %95 GA)")
    ax.set_ylim(0, 105)
    ax.legend()
    _save(fig, d / "delivery_rate.png")


def fig_drain(agg, d: Path):
    outs = sorted(agg["outage_s"].dropna().unique())
    fig, axes = plt.subplots(1, len(outs), figsize=(5 * len(outs), 4.2), squeeze=False)
    for ax, o in zip(axes[0], outs):
        for s in [x for x in strategies_in(agg) if x != "direct"]:  # direct'te birikim yok
            sub = agg[(agg["outage_s"] == o) & (agg["strategy"] == s) & (agg["scenario"] == "outage")]
            if not len(sub):
                sub = agg[(agg["outage_s"] == o) & (agg["strategy"] == s)]
            sub = sub.groupby("rate", as_index=False)[["drain_s_mean", "drain_s_ci95"]].mean().sort_values("rate")
            ax.errorbar(sub["rate"], sub["drain_s_mean"], yerr=sub["drain_s_ci95"].fillna(0),
                        marker="o", capsize=3, label=s, color=COLORS.get(s))
        ax.set_title(f"Kesinti {o:g} sn")
        ax.set_xlabel("Uretim hizi (mesaj/sn)")
        ax.set_ylabel("Drain suresi (sn)")
        ax.legend()
    fig.suptitle("Drain suresi - uretim hizi (outage senaryosu)")
    _save(fig, d / "drain_vs_rate.png")


def fig_put(df, d: Path):
    g = df.groupby("strategy")[["put_us_p50", "put_us_p95", "put_us_p99"]].mean()
    g = g.reindex([s for s in strategies_in(df) if s in g.index])
    fig, ax = plt.subplots(figsize=(6, 4.2))
    w = 0.25
    for i, c in enumerate(["put_us_p50", "put_us_p95", "put_us_p99"]):
        ax.bar(np.arange(len(g)) + (i - 1) * w, g[c], w, label=c.split("_")[-1])
    ax.set_xticks(np.arange(len(g)))
    ax.set_xticklabels(g.index)
    ax.set_yscale("log")
    ax.set_ylabel("put suresi (us, log)")
    ax.set_title("Tamponlama (put) gecikmesi: p50/p95/p99\n(direct: publish cagrisi)")
    ax.legend(title="yuzdelik")
    _save(fig, d / "put_latency.png")


def fig_resources(df, d: Path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for s in strategies_in(df):
        sub = df[df["strategy"] == s]
        axes[0].scatter(sub["backlog_peak"], sub["rss_delta_mb"], label=s, color=COLORS.get(s))
    axes[0].set_xlabel("Birikim tepesi (mesaj)")
    axes[0].set_ylabel("RSS artisi (MB)")
    axes[0].set_title("Bellek artisi - birikim")
    axes[0].legend()
    sub = df[df["strategy"] == "sqlite"]
    axes[1].scatter(sub["backlog_peak"], sub["disk_peak_mb"], color=COLORS["sqlite"], label="sqlite")
    axes[1].set_xlabel("Birikim tepesi (mesaj)")
    axes[1].set_ylabel("Disk tepesi (MB)")
    axes[1].set_title("SQLite disk kullanimi - birikim")
    axes[1].legend()
    _save(fig, d / "resources_vs_backlog.png")


def fig_e2e(agg, d: Path):
    a = agg.copy()
    a["lbl"] = a["scenario"] + "\n" + a["rate"].astype(str) + "/s, " + a["outage_s"].astype(str) + "s"
    labels = list(dict.fromkeys(a.sort_values(["scenario", "rate", "outage_s"])["lbl"]))
    fig, ax = plt.subplots(figsize=(max(7, 0.9 * len(labels) + 2), 4.5))
    strats = strategies_in(a)
    w, offs = _offsets(len(strats))
    for s, off in zip(strats, offs):
        sub = a[a["strategy"] == s].set_index("lbl").reindex(labels)
        ax.bar(np.arange(len(labels)) + off, sub["e2e_ms_p95_mean"], w,
               yerr=_err(sub, "e2e_ms_p95").values, capsize=3, label=s, color=COLORS.get(s))
    ax.set_xticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Uctan uca gecikme p95 (ms)")
    ax.set_title("Kesinti disi mesajlarda uctan uca gecikme p95")
    ax.legend()
    _save(fig, d / "e2e_p95.png")


def fig_timeline(run: dict, d: Path) -> str:
    m, st, recv = run["meta"], run["stats"], run["recv"]
    t0 = m.get("t_start") or (st["t"].min() if len(st) else 0)
    fig, axes = plt.subplots(3, 1, figsize=(9, 8), sharex=True)
    if len(st):
        axes[0].plot(st["t"] - t0, st["buf_len"], color=COLORS.get(m["strategy"], "k"))
        axes[1].plot(st["t"] - t0, st["rss_bytes"] / MB, color=COLORS.get(m["strategy"], "k"))
    if len(recv):
        bins = np.arange(0, (recv["t_recv"].max() - t0) + 1, 1.0)
        if len(bins) > 1:
            cnt, edges = np.histogram(recv["t_recv"] - t0, bins=bins)
            axes[2].step(edges[:-1], cnt, where="post", color="gray")
    for ax, yl in zip(axes, ["Tampon uzunlugu (mesaj)", "Gateway RSS (MB)", "Alinan mesaj / sn"]):
        ax.set_ylabel(yl)
        if m.get("t_down") and m.get("t_up"):
            ax.axvspan(m["t_down"] - t0, m["t_up"] - t0, color="red", alpha=0.12,
                       label="kesinti")
        if m.get("t_kill"):
            ax.axvline(m["t_kill"] - t0, color="k", ls="--", label="gateway kill")
    axes[0].legend(loc="upper left")
    axes[2].set_xlabel("Zaman (sn, gateway baslangicindan)")
    axes[0].set_title(f"Zaman cizelgesi: {m['run_id']}")
    name = f"timeline_{m['scenario']}_{m['strategy']}.png"
    _save(fig, d / name)
    return name


# ---------------------------------------------------------------- report
def _fmt(x, p=3):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{p}g}"


def _mean(df, col, **flt):
    s = df
    for k, v in flt.items():
        s = s[s[k] == v]
    return float(s[col].mean()) if len(s) and col in s else float("nan")


def hypotheses(df: pd.DataFrame) -> list[str]:
    L = []
    # H1
    parts = []
    for sc in ["outage", "crash"]:
        for s in [x for x in strategies_in(df) if x != "direct"]:
            v = _mean(df, "delivery_rate", scenario=sc, strategy=s)
            parts.append(f"{sc}/{s}: {_fmt(v * 100, 4)}%")
    L.append("**H1** (kesintide ikisi ~%100, cokmede SQLite ustun) - ortalama teslim orani: " + "; ".join(parts))
    # H2
    r, q = _mean(df, "put_us_p50", strategy="ram"), _mean(df, "put_us_p50", strategy="sqlite")
    r9, q9 = _mean(df, "put_us_p99", strategy="ram"), _mean(df, "put_us_p99", strategy="sqlite")
    L.append(f"**H2** (RAM put daha dusuk) - put p50: ram={_fmt(r)} us, sqlite={_fmt(q)} us "
             f"(sqlite/ram = {_fmt(q / r if r else float('nan'))}); p99: ram={_fmt(r9)} us, sqlite={_fmt(q9)} us")
    # H3
    parts = []
    for s in [x for x in strategies_in(df) if x != "direct"]:
        sub = df[(df["strategy"] == s) & (df["scenario"] == "outage")][["backlog_peak", "drain_s"]].dropna()
        corr = float(np.corrcoef(sub["backlog_peak"], sub["drain_s"])[0, 1]) if len(sub) > 2 and sub["backlog_peak"].std() > 0 and sub["drain_s"].std() > 0 else float("nan")
        parts.append(f"{s}: ort. drain={_fmt(_mean(df, 'drain_s', strategy=s, scenario='outage'))} sn, "
                     f"korelasyon(backlog, drain)={_fmt(corr)} (n={len(sub)})")
    L.append("**H3** (drain birikimle dogrusal, SQLite biraz yavas) - outage senaryosu: " + "; ".join(parts))
    # H4
    parts = []
    for s in strategies_in(df):
        parts.append(f"{s}: RSS artisi={_fmt(_mean(df, 'rss_delta_mb', strategy=s))} MB, "
                     f"birikim tepesi={_fmt(_mean(df, 'backlog_peak', strategy=s))}, "
                     f"disk tepesi={_fmt(_mean(df, 'disk_peak_mb', strategy=s))} MB")
    L.append("**H4** (RAM'de RSS artar, SQLite'ta disk artar) - " + "; ".join(parts))
    # H5
    parts = []
    for s in ["ram", "sqlite"]:
        sub = df[(df["strategy"] == s) & (df["scenario"] == "capacity")]
        if len(sub):
            parts.append(f"{s}: teslim orani={_fmt(sub['delivery_rate'].mean() * 100, 4)}%, "
                         f"ort. dusen (dropped)={_fmt(sub['dropped'].mean())}, "
                         f"ort. kayip={_fmt(sub['lost'].mean())}")
    L.append("**H5** (kapasite asiminda en eski dusurulur) - capacity senaryosu: "
             + ("; ".join(parts) if parts else "veri yok"))
    # H6: direct baseline
    d = df[df["strategy"] == "direct"]
    if len(d):
        parts = []
        for sc in ["outage", "crash"]:
            sub = d[d["scenario"] == sc]
            if not len(sub):
                continue
            buffered = df[(df["strategy"] != "direct") & (df["scenario"] == sc)]
            per = ", ".join(f"{s}={_fmt(_mean(buffered, 'delivery_rate', strategy=s) * 100, 4)}%"
                            for s in strategies_in(buffered))
            parts.append(f"{sc}: direct teslim={_fmt(sub['delivery_rate'].mean() * 100, 4)}% "
                         f"(beklenen 1-kesinti payi={_fmt((1 - sub['outage_frac'].mean()) * 100, 4)}%), "
                         f"ort. kayip={_fmt(sub['lost'].mean())} mesaj; tamponlu: {per}")
        byo = d[d["scenario"] == "outage"].groupby("outage_s")["delivery_rate"].mean()
        if len(byo):
            parts.append("kesinti suresine gore direct teslim: "
                         + ", ".join(f"{o:g}s={_fmt(v * 100, 4)}%" for o, v in byo.items()))
        L.append("**H6** (tamponsuz iletimde kayip kesinti suresiyle orantili; tampon bu kaybi onler) - "
                 + "; ".join(parts))
    return L


def write_report(df, agg, out: Path, figs: list[str], n_runs: int):
    lines = ["# Sonuclar (otomatik uretildi)", "",
             f"Toplam kosu sayisi: **{n_runs}**; kosulan senaryolar: {', '.join(sorted(df['scenario'].astype(str).unique()))}; "
             f"stratejiler: {', '.join(sorted(df['strategy'].astype(str).unique()))}.", "",
             "## Toplulastirilmis temel metrikler (ortalama ± %95 GA)", ""]
    cols = [("delivery_rate", "teslim", 4), ("lost", "kayip", 4), ("duplicates", "cift", 4),
            ("put_us_p50", "put p50 us", 3), ("put_us_p99", "put p99 us", 3), ("drain_s", "drain s", 3),
            ("e2e_ms_p95", "e2e p95 ms", 3), ("backlog_peak", "birikim", 4), ("rss_delta_mb", "RSS+ MB", 3),
            ("disk_peak_mb", "disk MB", 3)]
    hdr = ["senaryo", "strateji", "hiz", "kesinti s", "n"] + [c[1] for c in cols]
    lines.append("| " + " | ".join(hdr) + " |")
    lines.append("|" + "---|" * len(hdr))
    for _, r in agg.sort_values(GROUP).iterrows():
        cells = [str(r["scenario"]), str(r["strategy"]), _fmt(r["rate"]), _fmt(r["outage_s"]), str(int(r["n"]))]
        for c, _, p in cols:
            mu, ci = r.get(f"{c}_mean"), r.get(f"{c}_ci95")
            cells.append(_fmt(mu, p) + ("" if ci is None or (isinstance(ci, float) and math.isnan(ci)) else f" ± {_fmt(ci, 2)}"))
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Grafikler", ""]
    for f in figs:
        lines += [f"![{f}](figures/{f})", ""]
    lines += ["## Hipotez kontrolu (olculen degerler)", ""]
    lines += [f"- {h}" for h in hypotheses(df)]
    lines.append("")
    (out / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    from .common import RESULTS_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(RESULTS_DIR / "raw"))
    ap.add_argument("--out", default=str(RESULTS_DIR))
    a = ap.parse_args(argv)
    raw, out = Path(a.raw), Path(a.out)
    figd = out / "figures"
    figd.mkdir(parents=True, exist_ok=True)

    runs = []
    for d in sorted(raw.glob("*/meta.json")):
        try:
            runs.append(load_run(d.parent))
        except Exception as e:
            print(f"[uyari] {d.parent.name} okunamadi: {e!r}")
    if not runs:
        print("Analiz edilecek kosu yok.")
        return 1
    df = pd.DataFrame([compute_metrics(r) for r in runs])
    df.to_csv(out / "summary.csv", index=False)
    agg = aggregate(df)
    agg.to_csv(out / "summary_agg.csv", index=False)

    figs = []
    for name, fn in [("delivery_rate.png", lambda: fig_delivery(agg, figd)),
                     ("drain_vs_rate.png", lambda: fig_drain(agg, figd)),
                     ("put_latency.png", lambda: fig_put(df, figd)),
                     ("resources_vs_backlog.png", lambda: fig_resources(df, figd)),
                     ("e2e_p95.png", lambda: fig_e2e(agg, figd))]:
        try:
            fn()
            figs.append(name)
        except Exception as e:
            print(f"[uyari] grafik {name} uretilemedi: {e!r}")
    seen = set()
    for r in runs:
        k = (r["meta"]["scenario"], r["meta"]["strategy"])
        if k in seen:
            continue
        seen.add(k)
        try:
            figs.append(fig_timeline(r, figd))
        except Exception as e:
            print(f"[uyari] timeline {k} uretilemedi: {e!r}")
    write_report(df, agg, out, figs, len(runs))
    print(f"Analiz tamam: {len(runs)} kosu -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
