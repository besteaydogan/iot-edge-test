"""Sonuc videosu: ham CSV'lerden otomatik GIF (+ ffmpeg varsa MP4) uretir (docs/05_DEMO_PLANI.md 2)."""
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
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

from .analysis import COLORS, MB, compute_metrics, load_run  # noqa: E402

W, H, DPI = 1280, 720, 100
STRAT_NAME = {"ram": "RAM tamponu", "sqlite": "SQLite (disk) tamponu"}
GREEN, ORANGE, RED = "#2ca02c", "#e08a00", "#d62728"
GRAY = "#555555"
SCENARIO_TR = {"outage": "Ağ kesintisi", "crash": "Gateway çökmesi"}
TITLE = "Kesintili Ağ Bağlantılarında Edge Buffering Stratejilerinin\nIoT Veri İletim Güvenilirliğine Etkisi"


# ------------------------------------------------------------------ frame sink
class Sink:
    """Kareleri toplar: GIF icin palete indirger, MP4 yazici varsa dogrudan akitir."""

    def __init__(self, fps: int, mp4: Path | None):
        self.fps, self.frames, self.durs, self.writer = fps, [], [], None
        if mp4 is not None:
            try:
                import imageio_ffmpeg  # type: ignore
                self.writer = imageio_ffmpeg.write_frames(str(mp4), (W, H), fps=fps, macro_block_size=1)
                self.writer.send(None)
                self.mp4 = mp4
            except Exception:
                self.writer = None
        if self.writer is None:
            print("[not] imageio_ffmpeg yok: yalnizca GIF uretiliyor (MP4 atlandi).")

    def add(self, fig, dur_ms: int):
        fig.canvas.draw()
        rgb = np.ascontiguousarray(np.asarray(fig.canvas.buffer_rgba())[..., :3])
        img = Image.fromarray(rgb).quantize(colors=96, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        self.frames.append(img)
        self.durs.append(int(dur_ms))
        if self.writer is not None:
            for _ in range(max(1, round(dur_ms * self.fps / 1000))):
                self.writer.send(rgb.tobytes())

    def save(self, gif: Path):
        gif.parent.mkdir(parents=True, exist_ok=True)
        self.frames[0].save(gif, save_all=True, append_images=self.frames[1:], duration=self.durs,
                            loop=0, optimize=True, disposal=1)
        if self.writer is not None:
            self.writer.close()


def new_fig():
    return plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor="white")


def header(fig, text, sub=None):
    fig.text(0.5, 0.972, text, ha="center", va="center", fontsize=17, fontweight="bold")
    if sub:
        fig.text(0.5, 0.938, sub, ha="center", va="center", fontsize=11, color=GRAY)


# ------------------------------------------------------------------ scenes 1,2,4,7 (static)
def scene_title(sink, hold_ms):
    fig = new_fig()
    fig.text(0.5, 0.62, TITLE, ha="center", va="center", fontsize=28, fontweight="bold")
    fig.text(0.5, 0.40, "Araştırma sorusu: Bağlantı kesildiğinde veriyi RAM'de mi, diskte (SQLite) mi\n"
                        "tamponlamak daha güvenilir ve daha ucuzdur?", ha="center", va="center",
             fontsize=17, color=GRAY)
    fig.text(0.5, 0.12, "Videodaki tüm sayılar ve eğriler gerçek test koşularının ham CSV dosyalarından üretilmiştir.",
             ha="center", fontsize=12, color=GRAY)
    sink.add(fig, hold_ms)
    plt.close(fig)


def scene_setup(sink, hold_ms, metas):
    fig = new_fig()
    header(fig, "Test düzeneği")
    ax = fig.add_axes([0, 0.30, 1, 0.55])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    names = [("Sensörler", "(üretici)"), ("Edge Gateway", "tampon: RAM / SQLite"),
             ("NetEm", "kesinti / gecikme"), ("MQTT Broker", ""), ("Collector", "(merkezi sunucu)")]
    xs = np.linspace(0.02, 0.80, len(names))
    bw, bh = 0.16, 0.34
    for i, ((n, s), x) in enumerate(zip(names, xs)):
        hl = i == 1
        ax.add_patch(FancyBboxPatch((x, 0.33), bw, bh, boxstyle="round,pad=0.01,rounding_size=0.02",
                                    fc="#eaf2fb" if hl else "#f4f4f4", ec="#1f77b4" if hl else "#888", lw=2.5 if hl else 1.5))
        ax.text(x + bw / 2, 0.53, n, ha="center", va="center", fontsize=14, fontweight="bold")
        ax.text(x + bw / 2, 0.42, s, ha="center", va="center", fontsize=10, color=GRAY)
        if i:
            ax.add_patch(FancyArrowPatch((xs[i - 1] + bw + 0.005, 0.5), (x - 0.005, 0.5), arrowstyle="-|>",
                                         mutation_scale=22, lw=2, color="#444"))
    m = metas[0]
    fig.text(0.5, 0.20, f"Üretim hızı: {m.get('rate')} msg/sn   |   Sensör sayısı: {m.get('sensors')}   |   "
                        f"Yük: {m.get('payload')} bayt   |   Kesinti: {m.get('outage_s')} sn",
             ha="center", fontsize=15)
    fig.text(0.5, 0.12, "Kesintide gateway verileri tamponlar; bağlantı gelince broker'a yeniden iletir.",
             ha="center", fontsize=12, color=GRAY)
    sink.add(fig, hold_ms)
    plt.close(fig)


def scene_interlude(sink, hold_ms):
    fig = new_fig()
    fig.text(0.5, 0.5, "Peki gateway kesinti sırasında\nçökerse?", ha="center", va="center",
             fontsize=34, fontweight="bold", color=RED)
    sink.add(fig, hold_ms)
    plt.close(fig)


def scene_decision(sink, hold_ms, metrics, agg_rows):
    fig = new_fig()
    header(fig, "Karar")
    fig.text(0.5, 0.72, "Çökme riski varsa  →  SQLite", ha="center", fontsize=28, fontweight="bold", color=COLORS["sqlite"])
    fig.text(0.5, 0.60, "Düşük gecikme öncelikliyse  →  RAM", ha="center", fontsize=28, fontweight="bold", color=COLORS["ram"])
    lines = []
    for m in metrics:
        if m["scenario"] == "crash":
            lines.append(f"Bu demo, çökme senaryosu, {m['strategy']}: teslim %{m['delivery_rate'] * 100:.2f} "
                         f"(kayıp {m['lost']})")
    if agg_rows:
        lines.append("")
        r0 = agg_rows[0]
        lines.append(f"Tam profil — {r0['scenario']} senaryosu, {r0['rate']} msg/s, teslim oranı (ortalama ± %95 GA, n={r0['n']}):")

        def fmt(r):
            ci = r.get("ci")
            return f"%{r['mean'] * 100:.1f}" + (f" ± {ci * 100:.1f}" if ci is not None and not math.isnan(ci) else "")
        for o in sorted({r["outage_s"] for r in agg_rows}):
            by = {r["strategy"]: r for r in agg_rows if r["outage_s"] == o}
            parts = [f"{st.upper() if st == 'ram' else 'SQLite'} {fmt(by[st])}" for st in ("ram", "sqlite") if st in by]
            lines.append(f"kesinti {o} sn:   " + "   |   ".join(parts))
    fig.text(0.5, 0.40, "\n".join(lines), ha="center", va="top", fontsize=14, color="#222")
    sink.add(fig, hold_ms)
    plt.close(fig)


# ------------------------------------------------------------------ scene 6 (result card)
def scene_card(sink, hold_ms, metrics):
    fig = new_fig()
    header(fig, "Sonuç kartı", "Her çubuk bir koşunun ham verisinden hesaplanmıştır")
    keys = [(sc, st) for sc in ("outage", "crash") for st in ("ram", "sqlite")
            if any(m["scenario"] == sc and m["strategy"] == st for m in metrics)]
    scs = list(dict.fromkeys(k[0] for k in keys))
    spec = [("delivery_rate", "Teslim oranı (%)", 100.0, "{:.1f}"), ("put_us_p50", "put gecikmesi p50 (µs)", 1.0, "{:.0f}"),
            ("rss_delta_mb", "RSS artışı (MB)", 1.0, "{:.1f}"), ("disk_peak_mb", "SQLite disk tepesi (MB)", 1.0, "{:.2f}")]
    pos = [[0.07, 0.50, 0.40, 0.34], [0.57, 0.50, 0.40, 0.34], [0.07, 0.08, 0.40, 0.34], [0.57, 0.08, 0.40, 0.34]]
    for (col, ylab, mult, fmt), p in zip(spec, pos):
        ax = fig.add_axes(p)
        w = 0.38
        top = 0.0
        for i, st in enumerate(("ram", "sqlite")):
            for j, sc in enumerate(scs):
                mm = next((m for m in metrics if m["scenario"] == sc and m["strategy"] == st), None)
                v = None if mm is None else mm.get(col)
                x = j + (i - 0.5) * w
                if v is None or (isinstance(v, float) and math.isnan(v)):
                    ax.text(x, 0, "—", ha="center", va="bottom", fontsize=11, color=GRAY)
                    continue
                v = float(v) * mult
                top = max(top, v)
                ax.bar(x, v, w, color=COLORS[st], label=STRAT_NAME[st] if j == 0 else None)
                ax.text(x, v, fmt.format(v), ha="center", va="bottom", fontsize=11, fontweight="bold")
        ax.set_xlim(-0.6, len(scs) - 0.4)
        ax.set_xticks(range(len(scs)))
        ax.set_xticklabels([SCENARIO_TR.get(s, s) for s in scs], fontsize=11)
        ax.set_ylabel(ylab, fontsize=10)
        ax.set_ylim(0, 112 if col == "delivery_rate" else (top * 1.25 or 1))
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        if col == "delivery_rate":
            ax.legend(loc="lower left", fontsize=9, frameon=False)
    sink.add(fig, hold_ms)
    plt.close(fig)


# ------------------------------------------------------------------ scenes 3,5 (replay)
class Panel:
    def __init__(self, fig, run, strat, x0, T, ylims, speed, last):
        m = run["meta"]
        st, recv, prod = run["stats"].sort_values("t"), run["recv"], run["prod"]
        self.t0 = m.get("t_start") or (st["t"].min() if len(st) else prod["t_gen"].min())
        self.m, self.speed, self.strat = m, speed, strat
        col = COLORS[strat]
        self.bg = Rectangle((x0 - 0.01, 0.03), 0.47, 0.87, transform=fig.transFigure, fc=RED, alpha=0.12, ec="none", visible=False)
        fig.add_artist(self.bg)
        fig.text(x0, 0.885, STRAT_NAME.get(strat, strat), fontsize=19, fontweight="bold", color=col, va="center")
        self.badge = fig.text(x0 + 0.45, 0.885, "", fontsize=14, fontweight="bold", color="white", ha="right", va="center",
                              bbox=dict(boxstyle="round,pad=0.35", fc=GREEN, ec="none"))
        self.cnt = {}
        for i, (key, lab) in enumerate([("prod", "üretilen"), ("deliv", "teslim edilen (benzersiz)"), ("lost", "kayıp")]):
            xx = x0 + [0.0, 0.12, 0.31][i]
            fig.text(xx, 0.835, lab, fontsize=10, color=GRAY, va="center")
            self.cnt[key] = fig.text(xx, 0.78, "0", fontsize=23, fontweight="bold", va="center",
                                     color=RED if key == "lost" else "#222")
        # veriler (kosu baslangicina gore saniye)
        self.st_t = (st["t"] - self.t0).to_numpy(float)
        self.series = [st["buf_len"].to_numpy(float), (st["rss_bytes"] / MB).to_numpy(float)]
        if len(recv):
            nb = int(math.ceil(T)) + 1
            self.bins = np.histogram(recv["t_recv"] - self.t0, bins=np.arange(0, nb + 1, 1.0))[0].astype(float)
        else:
            self.bins = np.zeros(int(math.ceil(T)) + 1)
        pr = prod.drop_duplicates("id")
        self.prod_t = np.sort((pr["t_gen"] - self.t0).to_numpy(float))
        pids = set(pr["id"])
        first = recv[recv["id"].isin(pids)].groupby("id")["t_recv"].min() if len(recv) else pd.Series(dtype=float)
        self.del_t = np.sort((first - self.t0).to_numpy(float))
        self.P, self.D = len(pids), len(self.del_t)
        self.last = last
        self.axes, self.lines = [], []
        labels = ["Tampon uzunluğu (mesaj)", "RSS (MB)", "Alınan mesaj/sn"]
        for k, yl in enumerate(ylims):
            ax = fig.add_axes([x0 + 0.06, 0.53 - 0.235 * k, 0.385, 0.195])
            ax.set_xlim(0, T)
            ax.set_ylim(0, yl)
            ax.set_ylabel(labels[k], fontsize=9)
            ax.tick_params(labelsize=8, labelbottom=(k == 2))
            ax.grid(alpha=0.25)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            if m.get("t_down") is not None and m.get("t_up") is not None:
                ax.axvspan(m["t_down"] - self.t0, m["t_up"] - self.t0, color=RED, alpha=0.13, lw=0,
                           label="kesinti" if k == 0 else None)
            if m.get("t_kill"):
                ax.axvline(m["t_kill"] - self.t0, color="k", ls="--", lw=1)
            (ln,) = ax.plot([], [], color=col, lw=2, drawstyle="steps-post" if k == 2 else "default")
            self.axes.append(ax)
            self.lines.append(ln)
        self.axes[2].set_xlabel("koşu süresi (sn)", fontsize=9)
        self.t_down = None if m.get("t_down") is None else m["t_down"] - self.t0
        self.t_up = None if m.get("t_up") is None else m["t_up"] - self.t0
        self.t_kill = None if not m.get("t_kill") else m["t_kill"] - self.t0

    def update(self, c, final):
        for k in (0, 1):
            n = np.searchsorted(self.st_t, c, side="right")
            self.lines[k].set_data(self.st_t[:n], self.series[k][:n])
        nb = int(min(len(self.bins), math.floor(c)))
        self.lines[2].set_data(np.arange(nb + 1), np.append(self.bins[:nb], self.bins[nb - 1] if nb else 0)[:nb + 1])
        p = int(np.searchsorted(self.prod_t, c, side="right"))
        d = int(np.searchsorted(self.del_t, c, side="right"))
        if final:
            p, d = self.P, self.D
        self.cnt["prod"].set_text(f"{p}")
        self.cnt["deliv"].set_text(f"{d}")
        self.cnt["lost"].set_text(f"{self.P - self.D}" if final else "…")
        flash = self.t_kill is not None and self.t_kill <= c < self.t_kill + 1.0 * self.speed
        in_out = self.t_down is not None and self.t_up is not None and self.t_down <= c < self.t_up
        if flash:
            txt, colr = "ÇÖKTÜ", RED
        elif in_out:
            txt, colr = "KESİNTİ", ORANGE
        else:
            txt, colr = "ÇEVRİMİÇİ", GREEN
        self.badge.set_text(txt)
        self.badge.get_bbox_patch().set_facecolor(colr)
        self.bg.set_visible(flash)
        return {"produced": self.P, "delivered_unique": self.D, "lost": self.P - self.D}


def scene_replay(sink, title, runs, speed, fps):
    """runs: {strateji: run}. Ayni zaman/ekseni; son kare 1.5 sn tutulur."""
    ends = []
    for r in runs.values():
        m, rc, st = r["meta"], r["recv"], r["stats"]
        t0 = m.get("t_start") or st["t"].min()
        ends.append(max([m.get("t_end") or 0, float(rc["t_recv"].max()) if len(rc) else 0,
                         float(st["t"].max()) if len(st) else 0]) - t0)
    T = max(ends)
    ylims = [1, 1, 1]
    for r in runs.values():
        st, rc = r["stats"], r["recv"]
        t0 = r["meta"].get("t_start") or st["t"].min()
        cand = [float(st["buf_len"].max()) if len(st) else 1, float((st["rss_bytes"] / MB).max()) if len(st) else 1,
                float(np.histogram(rc["t_recv"] - t0, bins=np.arange(0, math.ceil(T) + 2, 1.0))[0].max()) if len(rc) else 1]
        ylims = [max(a, b) for a, b in zip(ylims, cand)]
    ylims = [y * 1.15 + 1 for y in ylims]
    fig = new_fig()
    header(fig, title, f"{speed:g}× hızlı oynatma — kırmızı bölge: ağ kesintisi")
    pos = {"ram": 0.03, "sqlite": 0.52}
    panels = {s: Panel(fig, r, s, pos.get(s, 0.03), T, ylims, speed, False) for s, r in runs.items()}
    step = speed / fps
    cursors = list(np.arange(0, T, step)) + [T]
    out = {}
    for i, c in enumerate(cursors):
        final = i == len(cursors) - 1
        for s, p in panels.items():
            out[s] = p.update(c, final)
        sink.add(fig, 1500 if final else int(1000 / fps))
    plt.close(fig)
    return out


# ------------------------------------------------------------------ orchestration
def pick_runs(raw: Path, rate):
    metas = []
    for f in sorted(raw.glob("*/meta.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
            m["_dir"] = f.parent
            metas.append(m)
        except Exception:
            continue
    if not metas:
        return {}, None
    if rate is None:
        rate = max(m["rate"] for m in metas)
    sel = {}
    for m in sorted(metas, key=lambda m: (m.get("rep") or 0, m["run_id"])):
        if m["rate"] == rate:
            sel.setdefault((m["scenario"], m["strategy"]), m)
    return sel, rate


def read_agg(path, scenarios, rate):
    """Tam profilden, demo hizindaki her kesinti suresi icin cokme senaryosu teslim oranlari."""
    p = Path(path)
    if not p.exists():
        print(f"[uyari] --agg bulunamadi: {p}")
        return []
    a = pd.read_csv(p)
    sc = "crash" if "crash" in scenarios else (scenarios[0] if scenarios else None)
    s = a[a["scenario"] == sc]
    if not len(s):
        return []
    r_sel = rate if (s["rate"] == rate).any() else s["rate"].max()
    rows = []
    for _, r in s[s["rate"] == r_sel].sort_values(["outage_s", "strategy"]).iterrows():
        rows.append(dict(scenario=sc, strategy=r["strategy"], rate=int(r["rate"]), outage_s=int(r["outage_s"]),
                         mean=float(r["delivery_rate_mean"]),
                         ci=float(r.get("delivery_rate_ci95", float("nan"))), n=int(r["n"])))
    return rows


def build(results, out, speed=4.0, fps=8, rate=None, agg=None):
    results, out = Path(results), Path(out)
    sel, rate = pick_runs(results / "raw", rate)
    if not sel:
        print("Video icin kosu bulunamadi.")
        return 1
    loaded = {k: load_run(m["_dir"]) for k, m in sel.items() if k[0] in ("outage", "crash")}
    if not loaded:
        print("outage/crash kosusu yok.")
        return 1
    metrics = [compute_metrics(r) for r in loaded.values()]
    mp4 = out.with_suffix(".mp4")
    sink = Sink(fps, mp4)
    scenes = []
    first_meta = next(iter(loaded.values()))["meta"]

    def sc_runs(name):
        return {s: loaded[(name, s)] for s in ("ram", "sqlite") if (name, s) in loaded}

    scene_title(sink, 3000)
    scenes.append({"scene": 1, "name": "Başlık", "run_ids": []})
    scene_setup(sink, 4000, [first_meta])
    scenes.append({"scene": 2, "name": "Düzenek", "run_ids": [first_meta["run_id"]]})
    for num, sc, ttl in [(3, "outage", "Senaryo 1 — Ağ kesintisi"), (5, "crash", "Senaryo 2 — Gateway çökmesi")]:
        runs = sc_runs(sc)
        if num == 5 and runs:
            scene_interlude(sink, 2000)
            scenes.append({"scene": 4, "name": "Ara kart", "run_ids": []})
        if not runs:
            print(f"[uyari] {sc} senaryosu yok, sahne {num} atlandi.")
            continue
        counters = scene_replay(sink, ttl, runs, speed, fps)
        scenes.append({"scene": num, "name": ttl, "run_ids": [r["meta"]["run_id"] for r in runs.values()],
                       "counters": counters})
    scene_card(sink, 6000, metrics)
    scenes.append({"scene": 6, "name": "Sonuç kartı", "run_ids": [m["run_id"] for m in metrics],
                   "values": [{k: (None if (isinstance(m.get(k), float) and math.isnan(m[k])) else m.get(k))
                               for k in ("run_id", "scenario", "strategy", "produced", "received_unique", "lost",
                                         "delivery_rate", "put_us_p50", "rss_delta_mb", "disk_peak_mb")} for m in metrics]})
    agg_rows = read_agg(agg, sorted({k[0] for k in loaded}), rate) if agg else []
    scene_decision(sink, 4000, metrics, agg_rows)
    scenes.append({"scene": 7, "name": "Karar", "run_ids": [], "agg": agg_rows})
    sink.save(out)
    manifest = {"results": str(results), "gif": out.name, "rate": rate, "speed": speed, "fps": fps,
                "duration_s": round(sum(sink.durs) / 1000, 1), "mp4": out.with_suffix(".mp4").name if sink.writer else None,
                "scenes": scenes}
    (out.parent / "video_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Video tamam: {out} ({out.stat().st_size / 1e6:.1f} MB, {manifest['duration_s']} sn)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--speed", type=float, default=4.0)
    ap.add_argument("--fps", type=int, default=8)
    ap.add_argument("--rate", type=float, default=None, help="varsayilan: mevcut en yuksek hiz")
    ap.add_argument("--agg", default=None, help="baska profilin summary_agg.csv dosyasi (sahne 7)")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(a.results) / "video" / "demo.gif"
    return build(a.results, out, a.speed, a.fps, a.rate, a.agg)


if __name__ == "__main__":
    raise SystemExit(main())
