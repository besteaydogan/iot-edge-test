"""Uygulama demo videosu: terminal oturumunu GERCEK komutlarla kaydeder ve GIF'e render eder.

    python -m edgebuf.appvideo record   # komutlari calistir, results/appvideo/session.cast.json
    python -m edgebuf.appvideo render   # cast -> results/appvideo/app_demo.gif (+ MP4 varsa)
    python -m edgebuf.appvideo all      # record + render
    python -m edgebuf.appvideo show results/live/summary.csv [--scenario crash --rate 200]

Dogruluk kurali: gosterilen her komut gercekten calistirilir, her cikti satiri gercek ciktidir.
Render sirasinda yalnizca uzun ciktilarin ortasi "... (N satir)" ile kisaltilir ve bekleme
sureleri zaman-sikistirilir (rozet ile gosterilir).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "results" / "appvideo"
CAST = OUT_DIR / "session.cast.json"
GIF = OUT_DIR / "app_demo.gif"

PY = "python"
# ---------------------------------------------------------------- OTURUM (kolay duzenlenir)
# kind: "cmd" (gercekten calistirilir) | "image" (yalnizca dosyaya referans) | "end" (kapanis karti)
STEPS = [
    {"kind": "cmd", "caption": "1. Düzeneği doğrula",
     "argv": [PY, "-m", "pytest"]},
    {"kind": "cmd", "caption": "2. Canlı deney: gateway çökmesi (RAM vs SQLite)",
     "argv": [PY, "-m", "edgebuf.runner", "--profile", "demo", "--only-scenario", "crash",
              "--out", "results/live"]},
    {"kind": "cmd", "caption": "3. Canlı koşunun sonuçları",
     "argv": [PY, "-m", "edgebuf.appvideo", "show", "results/live/summary.csv"]},
    {"kind": "image", "caption": "4. Görsel kontrol: zaman çizelgesi",
     "path": "results/live/figures/timeline_crash_ram.png"},
    {"kind": "image", "caption": "4. Görsel kontrol: zaman çizelgesi",
     "path": "results/live/figures/timeline_crash_sqlite.png"},
    {"kind": "cmd", "caption": "5. Tam deney (162 koşu) — istatistiksel sonuçlar",
     "argv": [PY, "-m", "edgebuf.appvideo", "show", "results/full/summary_agg.csv",
              "--scenario", "crash", "--rate", "500"]},
    {"kind": "image", "caption": "5. Tam deney (162 koşu) — istatistiksel sonuçlar",
     "path": "results/full/figures/delivery_rate.png"},
    {"kind": "image", "caption": "5. Tam deney (162 koşu) — istatistiksel sonuçlar",
     "path": "results/full/figures/put_latency.png"},
    {"kind": "image", "caption": "5. Tam deney (162 koşu) — istatistiksel sonuçlar",
     "path": "results/full/figures/resources_vs_backlog.png"},
    {"kind": "cmd", "caption": "6. Sonuç videosu",
     "argv": [PY, "-m", "edgebuf.video", "--results", "results/live",
              "--agg", "results/full/summary_agg.csv"]},
    {"kind": "end", "caption": "Sonuç"},
]


# ---------------------------------------------------------------- show
def _f(v, nd=2):
    try:
        return f"{float(v):.{nd}f}"
    except (TypeError, ValueError):
        return "-"


def _match(row, a):
    for key, want in (("scenario", a.scenario), ("strategy", a.strategy),
                      ("rate", a.rate), ("outage_s", a.outage)):
        if want is not None and str(row.get(key, "")).strip() not in (str(want), str(want) + ".0"):
            return False
    return True


def cmd_show(a) -> int:
    with open(a.csv, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if _match(r, a)]
    if not rows:
        print("Eşleşen satır yok.")
        return 1
    agg = "delivery_rate_mean" in rows[0]
    if agg:
        cols = [("senaryo", "scenario", 9), ("strateji", "strategy", 9), ("hız", "rate", 5),
                ("kesinti", "outage_s", 8), ("n", "n", 3)]
        hdr = [c[0] for c in cols] + ["delivery_rate", "put_us_p50", "drain_s", "rss_delta_mb"]
        table = []
        for r in rows:
            cells = [r[c[1]] for c in cols]
            for k, nd, scale in (("delivery_rate", 4, 1), ("put_us_p50", 1, 1),
                                 ("drain_s", 2, 1), ("rss_delta_mb", 2, 1)):
                m, ci = r.get(k + "_mean", ""), r.get(k + "_ci95", "")
                cells.append(f"{_f(m, nd)} ± {_f(ci, nd)}" if m not in ("", None) else "-")
            table.append(cells)
    else:
        hdr = ["run_id", "produced", "received_unique", "lost", "delivery %", "put_us_p50",
               "drain_s", "rss_delta_mb", "disk_peak_mb"]
        table = []
        for r in rows:
            dr = float(r["delivery_rate"]) * 100 if r.get("delivery_rate") else None
            table.append([r["run_id"], r["produced"], r["received_unique"], r["lost"],
                          _f(dr, 2), _f(r["put_us_p50"], 1), _f(r["drain_s"], 2),
                          _f(r["rss_delta_mb"], 2), _f(r["disk_peak_mb"], 2)])
    widths = [max(len(str(x)) for x in col) for col in zip(hdr, *table)]
    line = lambda cells: "  ".join(str(c).ljust(w) if i == 0 or not agg and False else str(c).rjust(w)
                                   for i, (c, w) in enumerate(zip(cells, widths)))
    if not agg:  # run_id sola dayali
        line = lambda cells: "  ".join(str(c).ljust(w) if i == 0 else str(c).rjust(w)
                                       for i, (c, w) in enumerate(zip(cells, widths)))
    print(line(hdr))
    print("  ".join("-" * w for w in widths))
    for t in table:
        print(line(t))
    return 0


# ---------------------------------------------------------------- record
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _clean(s: str) -> str:
    s = _ANSI.sub("", s.rstrip("\r\n"))
    if "\r" in s:
        s = s.split("\r")[-1]
    return s.expandtabs(4).rstrip()


def _ps_display(argv) -> str:
    out = []
    for x in argv:
        out.append(f'"{x}"' if " " in x else x)
    return " ".join(out).replace("/", "\\") if argv[:2] == ["start", ""] else " ".join(out)


def _end_card() -> dict:
    import pandas as pd
    d = pd.read_csv(ROOT / "results" / "full" / "summary_agg.csv")

    def g(scn, strat, col, rate=500, out=60):
        r = d[(d.scenario == scn) & (d.strategy == strat) & (d.rate == rate) & (d.outage_s == out)].iloc[0]
        return float(r[col + "_mean"]), float(r.get(col + "_ci95", float("nan"))), int(r["n"])
    dr, ds = g("crash", "ram", "delivery_rate"), g("crash", "sqlite", "delivery_rate")
    pr, ps = g("outage", "ram", "put_us_p50"), g("outage", "sqlite", "put_us_p50")
    rr, rs = g("outage", "ram", "rss_delta_mb"), g("outage", "sqlite", "rss_delta_mb")
    return {
        "kind": "end", "caption": "Sonuç",
        "title": "Sonuç: kesintili ağda RAM vs SQLite tamponlama",
        "lines": [
            f"Gateway çökmesi (500 msg/s, 60 sn kesinti): teslim oranı "
            f"RAM %{dr[0]*100:.1f} ± {dr[1]*100:.1f}  |  SQLite %{ds[0]*100:.1f} ± {ds[1]*100:.1f}",
            f"put gecikmesi p50 (500 msg/s, 60 sn kesinti): SQLite / RAM = {ps[0]/pr[0]:.1f}×  "
            f"({ps[0]:.0f} µs vs {pr[0]:.0f} µs)",
            f"RSS artışı (500 msg/s × 60 sn): RAM {rr[0]:.1f} MB  |  SQLite {rs[0]:.1f} MB",
            "Çökme riski varsa SQLite; en düşük gecikme gerekiyorsa RAM.",
            f"Kaynak: results/full/summary_agg.csv  (n={dr[2]} tekrar / yapılandırma, %95 GA)",
        ]}


def cmd_record(_a=None) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONPATH="src", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8",
               PYTHONUTF8="1")
    cast = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "steps": []}
    for st in STEPS:
        if st["kind"] == "end":
            cast["steps"].append(_end_card())
            continue
        if st["kind"] == "image":
            p = ROOT / st["path"]
            if not p.exists():
                print(f"UYARI: görsel yok: {p}")
            cast["steps"].append({"kind": "image", "caption": st["caption"], "path": st["path"],
                                  "command": "start " + st["path"].replace("/", "\\")})
            continue
        argv = [sys.executable if x == PY else x for x in st["argv"]]
        shown = " ".join(st["argv"])
        print(f">>> {st['caption']}: {shown}", flush=True)
        t0 = time.perf_counter()
        proc = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", bufsize=1)
        lines = []
        for raw in proc.stdout:
            lines.append({"t": round(time.perf_counter() - t0, 3), "text": _clean(raw)})
        code = proc.wait()
        dur = round(time.perf_counter() - t0, 3)
        print(f"    {len(lines)} satır, {dur:.1f} sn, çıkış kodu {code}", flush=True)
        cast["steps"].append({"kind": "cmd", "caption": st["caption"], "command": shown,
                              "lines": lines, "duration": dur, "exit_code": code})
    CAST.write_text(json.dumps(cast, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Yazıldı:", CAST)
    return 0


# ---------------------------------------------------------------- render
W, H = 1280, 720
FPS = 10
TITLE_H, CAP_H = 34, 64
PROMPT = r"PS D:\PROJECT\iot-edge-project> "
TYPE_CPS = 25.0
BG, FG, GREEN, RED, DIM, YEL = (12, 12, 12), (204, 204, 204), (90, 220, 110), (240, 85, 85), \
    (130, 130, 130), (250, 210, 80)
_RE_BAD = re.compile(r"HATA|FAIL|Error|error|failed", re.I)
_RE_OK = re.compile(r"PASS|\bok\b|tamam|passed", re.I)


def _fonts():
    import matplotlib
    from PIL import ImageFont
    win = Path("C:/Windows/Fonts")
    dj = Path(matplotlib.get_data_path()) / "fonts" / "ttf"

    def pick(*c):
        for p in c:
            if Path(p).exists():
                return str(p)
        raise FileNotFoundError(c)
    mono = pick(win / "consola.ttf", dj / "DejaVuSansMono.ttf")
    ui = pick(win / "segoeui.ttf", dj / "DejaVuSans.ttf")
    uib = pick(win / "segoeuib.ttf", dj / "DejaVuSans-Bold.ttf")
    F = ImageFont.truetype
    return {"mono": F(mono, 20), "ui": F(ui, 16), "cap": F(uib, 30), "badge": F(uib, 20),
            "t1": F(uib, 40), "t2": F(ui, 27), "t3": F(ui, 21), "vtitle": F(ui, 15)}


def _color(text: str):
    if text.startswith("…") or text.startswith("... ("):
        return DIM
    if _RE_BAD.search(text):
        return RED
    if _RE_OK.search(text):
        return GREEN
    return FG


def _wrap(s: str, cols: int):
    return [s[i:i + cols] for i in range(0, max(len(s), 1), cols)] or [""]


def _timing(step):
    """-> (elided_lines[(t_scaled, text)], out_dur, factor). Ciktinin ortasi gerekirse kisaltilir."""
    D = max(step.get("duration", 0.0), 0.01)
    lines = [(l["t"], l["text"]) for l in step.get("lines", [])]
    if len(lines) > 60:
        n = len(lines) - 40
        lines = lines[:15] + [(lines[15][0], f"… ({n} satır)")] + lines[-25:]
    out_dur = D if D <= 3 else min(11.0, 3 + (D - 3) * 0.1)
    f = D / out_dur
    return [(t / f, s) for t, s in lines], out_dur, f


def _draw_badge(d, F, f, W_):
    txt = f"{f:.0f}× hızlandırıldı" if f >= 2 else f"{f:.1f}× hızlandırıldı"
    tw = d.textlength(txt, font=F["badge"])
    x1, y0 = W_ - 16, H - CAP_H + 15
    x0 = x1 - tw - 58
    d.rounded_rectangle((x0, y0, x1, y0 + 34), 8, fill=(70, 55, 10), outline=YEL)
    for k in range(2):  # iki ucgen = hizli ileri sarma simgesi
        bx = x0 + 12 + k * 13
        d.polygon([(bx, y0 + 9), (bx, y0 + 25), (bx + 12, y0 + 17)], fill=YEL)
    d.text((x0 + 44, y0 + 5), txt, font=F["badge"], fill=YEL)


def _base(F, caption, lines, cursor, badge, rows, cols, lh, cw, run=None):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, TITLE_H), fill=(31, 31, 31))
    d.text((14, 8), "Windows PowerShell — iot-edge-project", font=F["ui"], fill=(230, 230, 230))
    for k, x in enumerate((W - 130, W - 85, W - 40)):  # pencere dugmeleri (- □ x)
        cx, cy = x + 15, TITLE_H // 2
        if k == 0:
            d.line((cx - 6, cy, cx + 6, cy), fill=FG)
        elif k == 1:
            d.rectangle((cx - 6, cy - 6, cx + 6, cy + 6), outline=FG)
        else:
            d.line((cx - 6, cy - 6, cx + 6, cy + 6), fill=FG)
            d.line((cx - 6, cy + 6, cx + 6, cy - 6), fill=FG)
    vis = []
    for ln in lines:
        vis += _wrap(ln, cols)
    vis = vis[-rows:]
    y = TITLE_H + 10
    for i, ln in enumerate(vis):
        if ln.startswith(PROMPT):
            d.text((12, y), PROMPT, font=F["mono"], fill=YEL)
            d.text((12 + cw * len(PROMPT), y), ln[len(PROMPT):], font=F["mono"], fill=(255, 255, 255))
        else:
            d.text((12, y), ln, font=F["mono"], fill=_color(ln))
        if cursor and i == len(vis) - 1:
            cx = 12 + cw * len(ln)
            d.rectangle((cx, y + 2, cx + cw - 1, y + lh - 3), fill=(200, 200, 200))
        y += lh
    d.rectangle((0, H - CAP_H, W, H), fill=(22, 52, 86))
    d.rectangle((0, H - CAP_H, W, H - CAP_H + 2), fill=(70, 140, 220))
    d.text((24, H - CAP_H + 14), caption, font=F["cap"], fill=(255, 255, 255))
    if badge:
        _draw_badge(d, F, badge, W)
    if run:  # gercek gecen sure + donen gosterge + ilerleme cubugu (son satirin altinda)
        el, tot, tick = run
        clk = f"{int(el)//60}:{int(el)%60:02d} / {int(tot)//60}:{int(tot)%60:02d} gerçek süre"
        tw = d.textlength(clk, font=F["badge"])
        bw = d.textlength("8× hızlandırıldı", font=F["badge"]) + 58 + 36
        cx0 = W - 16 - bw - tw
        d.ellipse((cx0 - 26, H - CAP_H + 20, cx0 - 4, H - CAP_H + 42), outline=YEL, width=2)  # saat simgesi
        d.line((cx0 - 15, H - CAP_H + 31, cx0 - 15, H - CAP_H + 24), fill=YEL, width=2)
        d.line((cx0 - 15, H - CAP_H + 31, cx0 - 9, H - CAP_H + 31), fill=YEL, width=2)
        d.text((cx0, H - CAP_H + 18), clk, font=F["badge"], fill=YEL)
        yb = min(TITLE_H + 10 + (len(vis)) * lh + 4, H - CAP_H - 30)
        d.text((12, yb), "|/-\\"[tick % 4] + " çalışıyor…", font=F["mono"], fill=YEL)
        bx0, bx1 = 12 + cw * 14, 12 + cw * 14 + 420
        d.rectangle((bx0, yb + 5, bx1, yb + 18), outline=YEL)
        d.rectangle((bx0, yb + 5, bx0 + (bx1 - bx0) * min(el / tot, 1), yb + 18), fill=YEL)
    return im


def _viewer_layer(F, path, cache={}):
    from PIL import Image, ImageDraw, ImageFilter
    if path in cache:
        return cache[path]
    src = Image.open(path).convert("RGB")
    mw, mh = 960, H - TITLE_H - CAP_H - 70 - 30
    sc = min(mw / src.width, mh / src.height)
    src = src.resize((max(1, int(src.width * sc)), max(1, int(src.height * sc))))
    ww, wh = src.width + 4, src.height + 30 + 2
    layer = Image.new("RGBA", (ww + 60, wh + 60), (0, 0, 0, 0))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((30 + 8, 30 + 10, 30 + ww + 8, 30 + wh + 10), fill=(0, 0, 0, 200))
    layer = Image.alpha_composite(layer, sh.filter(ImageFilter.GaussianBlur(10)))
    win = Image.new("RGB", (ww, wh), (255, 255, 255))
    wd = ImageDraw.Draw(win)
    wd.rectangle((0, 0, ww, 30), fill=(240, 240, 240))
    wd.text((10, 6), Path(path).name + " — Fotoğraflar", font=F["vtitle"], fill=(30, 30, 30))
    wd.line((ww - 22, 9, ww - 12, 19), fill=(40, 40, 40), width=2)
    wd.line((ww - 22, 19, ww - 12, 9), fill=(40, 40, 40), width=2)
    win.paste(src, (2, 30))
    layer.paste(win.convert("RGBA"), (30, 30))
    cache[path] = layer
    return layer


def _frames(cast: dict, base_dir: Path):
    """Uretec: (state_key, builder) -> (key, build_fn). Ardisik ayni key'ler birlestirilir."""
    F = _fonts()
    from PIL import ImageDraw
    mono = F["mono"]
    cw = mono.getlength("M")
    lh = 25
    cols = int((W - 24) // cw)
    rows = (H - TITLE_H - CAP_H - 16) // lh
    dt = 1.0 / FPS
    hist, group = [], None

    def frame(caption, lines, cursor=False, badge=0, overlay=None, run=None):
        key = (caption, len(lines), lines[-1] if lines else "", cursor, round(badge, 1), overlay, run)

        def build():
            im = _base(F, caption, lines, cursor, badge, rows, cols, lh, cw, run)
            if overlay:
                layer = _viewer_layer(F, overlay)
                im = im.convert("RGBA")
                x = (W - layer.width) // 2
                y = TITLE_H + (H - TITLE_H - CAP_H - layer.height) // 2
                im.alpha_composite(layer, (x, y))
                im = im.convert("RGB")
            return im
        return key, build

    for st in cast["steps"]:
        cap = st.get("caption", "")
        if st["kind"] == "end":
            F2 = F
            for k in range(int(6 * FPS)):
                t = k * dt
                n = min(len(st["lines"]), int(t / 0.7))
                key = ("end", n)

                def build(n=n, st=st):
                    from PIL import Image
                    im = Image.new("RGB", (W, H), (14, 22, 38))
                    d = ImageDraw.Draw(im)
                    d.text((60, 60), st["title"], font=F2["t1"], fill=(255, 255, 255))
                    d.rectangle((60, 120, 260, 124), fill=(70, 140, 220))
                    y = 160
                    for i, ln in enumerate(st["lines"][:n]):
                        last = i == len(st["lines"]) - 1
                        font = F2["t3"] if last else F2["t2"]
                        # kelime kaydirma
                        words, cur, rowsx = ln.split(" "), "", []
                        for w in words:
                            if d.textlength(cur + " " + w, font=font) > W - 140 and cur:
                                rowsx.append(cur)
                                cur = w
                            else:
                                cur = (cur + " " + w).strip()
                        rowsx.append(cur)
                        for r in rowsx:
                            d.text((60, y), ("•  " if not last else "") + r,
                                   font=font, fill=(150, 170, 200) if last else (235, 240, 250))
                            y += 40 if not last else 32
                        y += 22
                    return im
                yield key, build
            continue

        if cap != group:
            group, hist = cap, []
        cmd = st["command"]
        ty = len(cmd) / TYPE_CPS
        # --- yazma
        for k in range(int(ty * FPS) + 1):
            n = min(len(cmd), int(k * dt * TYPE_CPS))
            yield frame(cap, hist + [PROMPT + cmd[:n]], cursor=True)
        pre = [PROMPT + cmd]
        for _ in range(4):
            yield frame(cap, hist + pre, cursor=False)
        if st["kind"] == "image":
            p = base_dir / st["path"]
            for _ in range(int(4.2 * FPS)):
                yield frame(cap, hist + pre, overlay=str(p))
            hist = hist + pre
            for k in range(8):
                yield frame(cap, hist + [PROMPT], cursor=(k // 4) % 2 == 0)
            hist = hist + []  # istem satiri sonraki adimda yazilacak
            continue
        out, out_dur, f = _timing(st)
        badge = f if f > 1.05 else 0
        nfr = int(out_dur * FPS) + 1
        for k in range(nfr):
            t = k * dt
            shown = [s for tt, s in out if tt <= t]
            run = (min(t * f, st["duration"]), st["duration"], k) if badge else None
            yield frame(cap, hist + pre + shown, cursor=False, badge=badge, run=run)
        outl = [s for _, s in out]
        done = hist + pre + outl
        for k in range(int(2.5 * FPS)):
            yield frame(cap, done + [PROMPT], cursor=(k // 5) % 2 == 0)
        hist = done


def render_cast(cast: dict, gif_path: Path, base_dir: Path = ROOT, mp4: bool = True) -> dict:
    from PIL import Image
    gif_path.parent.mkdir(parents=True, exist_ok=True)
    frames, durs = [], []
    last, cache = None, None
    for key, build in _frames(cast, base_dir):
        if key == last and frames:
            durs[-1] += 1000 // FPS
            continue
        last = key
        im = build()
        frames.append(im.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
        durs.append(1000 // FPS)
    frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=durs, loop=0,
                   optimize=False, disposal=1)
    total = sum(durs) / 1000
    info = {"gif": str(gif_path), "frames": len(frames), "seconds": total,
            "mb": gif_path.stat().st_size / 1e6}
    if mp4:
        try:
            import imageio_ffmpeg  # noqa
            import numpy as np
            w = imageio_ffmpeg.write_frames(str(gif_path.with_suffix(".mp4")), (W, H), fps=FPS,
                                            quality=7)
            w.send(None)
            for fr, du in zip(frames, durs):
                a = np.asarray(fr.convert("RGB"))
                for _ in range(max(1, round(du / (1000 // FPS)))):
                    w.send(a)
            w.close()
            info["mp4"] = str(gif_path.with_suffix(".mp4"))
        except ImportError:
            pass
    return info


def cmd_render(_a=None) -> int:
    cast = json.loads(CAST.read_text(encoding="utf-8"))
    info = render_cast(cast, GIF)
    print(f"GIF: {info['gif']}  {info['frames']} kare, {info['seconds']:.1f} sn, {info['mb']:.1f} MB")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Uygulama demo videosu")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("record", "render", "all"):
        sub.add_parser(n)
    sp = sub.add_parser("show")
    sp.add_argument("csv")
    sp.add_argument("--scenario")
    sp.add_argument("--strategy")
    sp.add_argument("--rate")
    sp.add_argument("--outage")
    a = ap.parse_args(argv)
    if a.cmd == "show":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        return cmd_show(a)
    if a.cmd == "record":
        return cmd_record()
    if a.cmd == "render":
        return cmd_render()
    return cmd_record() or cmd_render()


if __name__ == "__main__":
    sys.exit(main())
