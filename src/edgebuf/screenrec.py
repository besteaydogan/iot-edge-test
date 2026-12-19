"""GERCEK ekran kaydi demosu: kendi konsol penceremizi (yalnizca o dikdortgeni) kaydeder.

    python -m edgebuf.screenrec record [--out results/screenrec]
    python -m edgebuf.screenrec render [--out results/screenrec]
    python -m edgebuf.screenrec all
    python -m edgebuf.screenrec view <png> --secs 4 --rect x,y,w,h [--title ...]

Gizlilik: yalnizca demo konsol penceresinin dikdortgeni (ImageGrab bbox) ve yalnizca oturum
sirasinda yakalanir; tum masaustu asla yakalanmaz. Ham PNG kareleri kanit olarak saklanir.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DEFAULT = ROOT / "results" / "screenrec"
TITLE = "EDGEBUF-DEMO"
CAP_H = 48
OUT_W, OUT_H = 1280, 720
SHOT_H = OUT_H - CAP_H            # ekran goruntusu alani (altta 48 px baslik cubugu)
FPS = 3.0
CHANGE_AREA = 600                 # px^2: bunun altindaki fark (imlec yanip sonmesi) "ayni kare"
FAST = 4.0                        # degisen kareler gercek hizin 4 kati
STATIC_CAP = 2.5                  # duran kareler en fazla 2.5 sn
CHANGING_MAX_D = 1.0              # bir kare <=1 sn duruyorsa "degisiyor" sayilir
TARGET_S = 90.0


def _dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# ------------------------------------------------------------------ view
def cmd_view(a) -> int:
    _dpi_aware()
    import tkinter as tk
    from PIL import Image, ImageTk
    x, y, w, h = [int(v) for v in a.rect.split(",")]
    name = Path(a.png).name
    title = a.title or f"{name} — Görüntüleyici"
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.geometry(f"{w}x{h}+{x}+{y}")
    root.configure(bg="white")
    bar = tk.Frame(root, bg="#f0f0f0", height=30)
    bar.pack(fill="x")
    tk.Label(bar, text=title, bg="#f0f0f0", fg="#1e1e1e", font=("Segoe UI", 10)).pack(side="left", padx=10)
    tk.Label(bar, text="—   □   ✕", bg="#f0f0f0", fg="#282828", font=("Segoe UI", 10)).pack(side="right", padx=10)
    img = Image.open(a.png).convert("RGB")
    bw, bh = w, h - 30
    sc = min(bw / img.width, bh / img.height)
    img = img.resize((max(1, int(img.width * sc)), max(1, int(img.height * sc))), Image.LANCZOS)
    ph = ImageTk.PhotoImage(img)
    lbl = tk.Label(root, image=ph, bg="white")
    lbl.image = ph
    lbl.pack(expand=True)
    root.after(int(a.secs * 1000), root.destroy)
    root.mainloop()
    return 0


# ------------------------------------------------------------------ record
def _ps_script(out: Path) -> str:
    q = lambda p: str(p).replace("'", "''")
    prompt = f"PS {ROOT}> "
    steps = [
        ("Düzeneği doğrula", ["python -m pytest"]),
        ("Canlı deney: gateway çökmesi (RAM vs SQLite)",
         ["python -m edgebuf.runner --profile demo --only-scenario crash --out results/screenrec_live"]),
        ("Canlı koşunun sonuçları",
         ["python -m edgebuf.appvideo show results/screenrec_live/summary.csv"]),
        ("Görsel kontrol: zaman çizelgesi",
         [f"python -m edgebuf.screenrec view results/screenrec_live/figures/{n} --secs 4 --rect $rect"
          for n in ("timeline_crash_ram.png", "timeline_crash_sqlite.png")]),
        ("Tam deney (162 koşu) — istatistiksel sonuçlar",
         ["python -m edgebuf.appvideo show results/full/summary_agg.csv --scenario crash --rate 500"]
         + [f"python -m edgebuf.screenrec view results/full/figures/{n} --secs 4 --rect $rect"
            for n in ("delivery_rate.png", "put_latency.png", "resources_vs_backlog.png")]),
    ]
    L = [
        "$ErrorActionPreference = 'Continue'",
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8",
        "$OutputEncoding = [Text.Encoding]::UTF8",
        f"$Host.UI.RawUI.WindowTitle = '{TITLE}'",
        "try { mode con cols=140 lines=36 | Out-Null } catch {}",
        "$env:PYTHONPATH = 'src'; $env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'; "
        "$env:PYTHONUNBUFFERED = '1'",
        f"Set-Location '{q(ROOT)}'",
        f"$log = '{q(out / 'steps.log')}'",
        f"$rectfile = '{q(out / 'rect.txt')}'",
        "function Mark($t) { $ts = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0; "
        "[IO.File]::AppendAllText($log, ($ts.ToString('F3', [Globalization.CultureInfo]::InvariantCulture) "
        "+ \"`t\" + $t + \"`n\"), (New-Object Text.UTF8Encoding($false))) }",
        f"function Run($cmd) {{ Write-Host -NoNewline '{q(prompt)}' -ForegroundColor Yellow; "
        "foreach ($c in $cmd.ToCharArray()) { Write-Host -NoNewline $c; Start-Sleep -Milliseconds 35 }; "
        "Write-Host ''; Invoke-Expression $cmd }",
        "Start-Sleep -Seconds 4",
        "$rect = (Get-Content $rectfile -TotalCount 1).Trim()",
    ]
    for cap, cmds in steps:
        L.append("Clear-Host")
        L.append(f"Mark '{q(cap)}'")
        for i, c in enumerate(cmds):
            L.append(f"Run '{q(c)}'")
            L.append("Start-Sleep -Seconds 1" if i < len(cmds) - 1 else "Start-Sleep -Seconds 3")
    L += ["Mark 'DEMO_DONE'", "Start-Sleep -Seconds 2"]
    return "\n".join(L) + "\n"


def _find_hwnd(user32, timeout=25.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        h = user32.FindWindowW(None, TITLE)
        if h:
            return h
        time.sleep(0.3)
    return 0


def cmd_record(a=None) -> int:
    _dpi_aware()
    from ctypes import wintypes
    from PIL import ImageGrab
    out = Path(getattr(a, "out", None) or OUT_DEFAULT)
    out = out if out.is_absolute() else ROOT / out
    frames = out / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    for old in frames.glob("f_*.png"):
        old.unlink()
    for n in ("steps.log", "rect.txt"):
        (out / n).unlink(missing_ok=True)
    (out / "rect.txt").write_text("40,40,1280,672", encoding="ascii")   # yer tutucu (asagida guncellenir)
    ps1 = out / "demo_session.ps1"
    ps1.write_text(_ps_script(out), encoding="utf-8-sig")

    u32 = ctypes.windll.user32
    sw, sh = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    w, h = min(1280, sw - 60), min(672, sh - 100)
    x, y = 40, 40
    proc = subprocess.Popen(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        cwd=ROOT, creationflags=subprocess.CREATE_NEW_CONSOLE)
    hwnd = _find_hwnd(u32)
    if not hwnd:
        proc.terminate()
        print("Konsol penceresi bulunamadi.")
        return 1
    HWND_TOPMOST, HWND_NOTOPMOST, SWP_NOMOVE, SWP_NOSIZE = -1, -2, 0x2, 0x1
    time.sleep(2.0)                      # `mode con` boyutlandirmasi otursun
    # Boyutu zorlamiyoruz (arabellek/kaydirma cubugu bozulur); yalnizca konumlandir + topmost.
    u32.SetWindowPos(hwnd, HWND_TOPMOST, x + 60, y + 20, 0, 0, 0x1)
    time.sleep(0.7)
    r = wintypes.RECT()
    try:   # golge/gorunmez cerceve olmadan gorunen sinirlar
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
    except Exception:
        u32.GetWindowRect(hwnd, ctypes.byref(r))
    rect = (max(r.left, 0), max(r.top, 0), min(r.right, sw), min(r.bottom, sh))
    (out / "rect.txt").write_text(f"{rect[0]},{rect[1]},{rect[2]-rect[0]},{rect[3]-rect[1]}", encoding="ascii")
    print(f"Kayit dikdortgeni: {rect}  (yalnizca bu bolge yakalanir)")
    t_end, n, dt = time.time() + 8 * 60, 0, 1.0 / FPS
    try:
        while proc.poll() is None and time.time() < t_end:
            t0 = time.time()
            if u32.IsWindow(hwnd):
                u32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
            img = ImageGrab.grab(bbox=rect)
            img.save(frames / f"f_{int(t0 * 1000)}.png", compress_level=1)
            n += 1
            time.sleep(max(0.0, dt - (time.time() - t0)))
        if proc.poll() is None:
            print("Zaman asimi: oturum sonlandiriliyor.")
            proc.terminate()
    finally:
        if u32.IsWindow(hwnd):
            u32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
    print(f"{n} kare yakalandi -> {frames}")
    return 0


# ------------------------------------------------------------------ render
def read_steps(path: Path):
    """steps.log -> [(t, caption)] zamana gore sirali."""
    res = []
    if path.exists():
        for ln in path.read_text(encoding="utf-8-sig").splitlines():
            if "\t" in ln:
                t, c = ln.split("\t", 1)
                try:
                    res.append((float(t), c.strip()))
                except ValueError:
                    pass
    return sorted(res)


def caption_at(steps, t: float, default="Oturum başlıyor") -> str:
    cap = default
    for ts, c in steps:
        if ts <= t:
            cap = "Bitti" if c == "DEMO_DONE" else c
        else:
            break
    return cap


def play_duration(d: float, fast: float = FAST, cap: float = STATIC_CAP):
    """Gercek sure d (sn) -> (oynatma suresi, sikistirildi_mi).
    Degisen kareler (d<=1 sn) fast kat hizli; duran kareler gercek zamanli, en fazla cap sn."""
    if d <= CHANGING_MAX_D:
        return max(d / fast, 0.05), True
    p = min(d, cap)
    return p, p < d * 0.95


def _fonts():
    from PIL import ImageFont
    win = Path("C:/Windows/Fonts")
    try:
        import matplotlib
        dj = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    except Exception:
        dj = Path(".")

    def pick(*c):
        for p in c:
            if Path(p).exists():
                return str(p)
        return None
    ui = pick(win / "segoeui.ttf", dj / "DejaVuSans.ttf")
    uib = pick(win / "segoeuib.ttf", dj / "DejaVuSans-Bold.ttf")
    mono = pick(win / "consola.ttf", dj / "DejaVuSansMono.ttf")
    F = ImageFont.truetype
    return {"cap": F(uib, 22), "badge": F(ui, 18), "t1": F(uib, 44), "t2": F(ui, 28),
            "t3": F(ui, 21), "mono": F(mono, 20), "tag": F(ui, 15)}


def _wrap(d, text, font, maxw):
    rows, cur = [], ""
    for w in text.split(" "):
        if cur and d.textlength(cur + " " + w, font=font) > maxw:
            rows.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return rows + [cur]


def _overlay_tag(d, F, text="KAPLAMA — ekran görüntüsü değil"):
    tw = d.textlength(text, font=F["tag"])
    d.rounded_rectangle((OUT_W - tw - 36, 14, OUT_W - 14, 44), 8, fill=(70, 55, 10), outline=(250, 210, 80))
    d.text((OUT_W - tw - 25, 18), text, font=F["tag"], fill=(250, 210, 80))


def title_card(F):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (OUT_W, OUT_H), (14, 22, 38))
    d = ImageDraw.Draw(im)
    d.text((70, 250), "Gerçek ekran kaydı — edgebuf demo", font=F["t1"], fill=(255, 255, 255))
    d.rectangle((70, 320, 330, 324), fill=(70, 140, 220))
    d.text((70, 345), "Aşağıdaki görüntüler kendi demo konsol penceremizin gerçek ekran görüntüleridir.",
           font=F["t3"], fill=(190, 205, 230))
    d.text((70, 380), "Alt başlık çubuğu ve bu kartlar sonradan eklenen kaplamadır.", font=F["t3"],
           fill=(190, 205, 230))
    _overlay_tag(d, F)
    return im


def end_card(F, lines=None):
    from PIL import Image, ImageDraw
    title = "Sonuç: kesintili ağda RAM vs SQLite tamponlama"
    if lines is None:
        try:
            sys.path.insert(0, str(ROOT / "src"))
            from edgebuf import appvideo
            c = appvideo._end_card()
            title, lines = c["title"], c["lines"]
        except Exception as e:  # noqa
            lines = [f"(sonuç özeti okunamadı: {e})"]
    im = Image.new("RGB", (OUT_W, OUT_H), (14, 22, 38))
    d = ImageDraw.Draw(im)
    d.text((60, 60), title, font=F["t1"], fill=(255, 255, 255))
    d.rectangle((60, 124, 260, 128), fill=(70, 140, 220))
    y = 160
    for i, ln in enumerate(lines):
        last = i == len(lines) - 1
        font = F["t3"] if last else F["t2"]
        for r in _wrap(d, ln, font, OUT_W - 140):
            d.text((60, y), ("•  " if not last and r is ln else "") + r, font=font,
                   fill=(150, 170, 200) if last else (235, 240, 250))
            y += 36 if not last else 30
        y += 18
    _overlay_tag(d, F)
    return im


def _compose(F, shot, caption, badge_text):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (OUT_W, OUT_H), (12, 12, 12))
    sc = min(OUT_W / shot.width, SHOT_H / shot.height)
    if sc != 1:
        shot = shot.resize((max(1, int(shot.width * sc)), max(1, int(shot.height * sc))), Image.LANCZOS)
    im.paste(shot, ((OUT_W - shot.width) // 2, (SHOT_H - shot.height) // 2))
    d = ImageDraw.Draw(im)
    d.rectangle((0, SHOT_H, OUT_W, OUT_H), fill=(22, 52, 86))
    d.rectangle((0, SHOT_H, OUT_W, SHOT_H + 2), fill=(70, 140, 220))
    d.text((20, SHOT_H + 9), caption, font=F["cap"], fill=(255, 255, 255))
    if badge_text:
        tw = d.textlength(badge_text, font=F["badge"])
        x1 = OUT_W - 14
        x0 = x1 - tw - 46
        y0 = SHOT_H + 8
        d.rounded_rectangle((x0, y0, x1, y0 + 32), 8, fill=(70, 55, 10), outline=(250, 210, 80))
        for k in range(2):   # kendi cizdigimiz hizli ileri simgesi
            bx = x0 + 10 + k * 12
            d.polygon([(bx, y0 + 8), (bx, y0 + 24), (bx + 11, y0 + 16)], fill=(250, 210, 80))
        d.text((x0 + 38, y0 + 3), badge_text, font=F["badge"], fill=(250, 210, 80))
    return im


def _frame_files(frames_dir: Path):
    fs = []
    for p in sorted(frames_dir.glob("f_*.png")):
        try:
            fs.append((int(p.stem[2:]) / 1000.0, p))
        except ValueError:
            pass
    return fs


def select_changed(files):
    """Imlec yanip sonmesi gibi kucuk farklari yok sayarak degisen kareleri sec. -> [(t, path)]"""
    from PIL import Image, ImageChops
    kept, ref = [], None
    for t, p in files:
        im = Image.open(p).convert("RGB")
        if ref is not None:
            bb = ImageChops.difference(im, ref).convert("L").point(lambda v: 255 if v > 24 else 0).getbbox()
            if bb is None or (bb[2] - bb[0]) * (bb[3] - bb[1]) < CHANGE_AREA:
                continue
        kept.append((t, p))
        ref = im
    return kept


def plan(kept, t_last, fast=FAST, cap=STATIC_CAP):
    """kept [(t,path)] -> [(path, t, play_s, compressed)] ; sure > TARGET_S ise hizi/siniri sikilastir."""
    for _ in range(12):
        out = []
        for i, (t, p) in enumerate(kept):
            nxt = kept[i + 1][0] if i + 1 < len(kept) else t_last
            d = max(nxt - t, 0.05)
            ps, comp = play_duration(d, fast, cap)
            out.append((p, t, ps, comp))
        if sum(o[2] for o in out) + 8.0 <= TARGET_S:
            break
        fast *= 1.3
        cap *= 0.8
    return out


def render(out: Path, with_cards=True, end_lines=None) -> dict:
    from PIL import Image
    frames_dir = out / "frames"
    files = _frame_files(frames_dir)
    if not files:
        raise SystemExit("Kare yok; once 'record' çalıştırın.")
    steps = read_steps(out / "steps.log")
    done = [t for t, c in steps if c == "DEMO_DONE"]
    if done:
        files = [f for f in files if f[0] <= done[0] + 1.5]
    kept = select_changed(files)
    t_last = files[-1][0] + 1.0
    pl = plan(kept, t_last)
    F = _fonts()
    t_first = files[0][0]
    imgs, durs = [], []

    def add(im, secs, colors):
        imgs.append(im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
        durs.append(max(int(round(secs * 1000)), 40))

    def build(colors):
        imgs.clear()
        durs.clear()
        if with_cards:
            add(title_card(F), 3.0, colors)
        for p, t, ps, comp in pl:
            el = int(t - t_first)
            badge = f"hızlandırılmış · gerçek süre {el // 60}:{el % 60:02d}" if comp else ""
            add(_compose(F, Image.open(p).convert("RGB"), caption_at(steps, t), badge), ps, colors)
        if with_cards:
            add(end_card(F, end_lines), 5.0, colors)

    gif = out / "screen_demo.gif"
    for colors in (96, 64, 32):
        build(colors)
        imgs[0].save(gif, save_all=True, append_images=imgs[1:], duration=durs, loop=0,
                     optimize=True, disposal=1)
        if gif.stat().st_size < 40e6:
            break
    info = {"gif": str(gif), "frames": len(imgs), "seconds": sum(durs) / 1000,
            "mb": gif.stat().st_size / 1e6, "raw_frames": len(files), "kept": len(kept)}
    try:
        import imageio_ffmpeg
        import numpy as np
        w = imageio_ffmpeg.write_frames(str(gif.with_suffix(".mp4")), (OUT_W, OUT_H), fps=10, quality=7)
        w.send(None)
        for im, du in zip(imgs, durs):
            a = np.asarray(im.convert("RGB"))
            for _ in range(max(1, round(du / 100))):
                w.send(a)
        w.close()
        info["mp4"] = str(gif.with_suffix(".mp4"))
    except ImportError:
        pass
    return info


def cmd_render(a=None) -> int:
    out = Path(getattr(a, "out", None) or OUT_DEFAULT)
    out = out if out.is_absolute() else ROOT / out
    i = render(out)
    print(f"GIF: {i['gif']}  {i['frames']} kare (ham {i['raw_frames']}, değişen {i['kept']}), "
          f"{i['seconds']:.1f} sn, {i['mb']:.1f} MB")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gerçek ekran kaydı demosu")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("record", "render", "all"):
        sp = sub.add_parser(n)
        sp.add_argument("--out", default=str(OUT_DEFAULT))
    v = sub.add_parser("view")
    v.add_argument("png")
    v.add_argument("--secs", type=float, default=4)
    v.add_argument("--rect", required=True)
    v.add_argument("--title")
    a = ap.parse_args(argv)
    if a.cmd == "view":
        return cmd_view(a)
    if a.cmd == "record":
        return cmd_record(a)
    if a.cmd == "render":
        return cmd_render(a)
    return cmd_record(a) or cmd_render(a)


if __name__ == "__main__":
    sys.exit(main())
