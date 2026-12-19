from PIL import Image, Image as _I

from edgebuf import appvideo


def test_render_synthetic_cast(tmp_path):
    png = tmp_path / "fig.png"
    _I.new("RGB", (200, 100), (30, 120, 200)).save(png)
    cast = {"steps": [
        {"kind": "cmd", "caption": "1. Deneme", "command": "python -m pytest",
         "lines": [{"t": 0.1 * i, "text": f"satır {i} ok"} for i in range(6)] + [{"t": 0.7, "text": "HATA x"}],
         "duration": 0.8, "exit_code": 0},
        {"kind": "image", "caption": "1. Deneme", "path": png.name,
         "command": "start " + png.name},
        {"kind": "end", "caption": "Sonuç", "title": "Sonuç", "lines": ["bir ç ş ğ ı İ", "iki", "kaynak"]},
    ]}
    gif = tmp_path / "o" / "a.gif"
    info = appvideo.render_cast(cast, gif, base_dir=tmp_path, mp4=False)
    assert gif.exists()
    with Image.open(gif) as im:
        assert im.n_frames > 10
    assert info["seconds"] > 5


def test_show_summary(tmp_path, capsys):
    p = tmp_path / "s.csv"
    p.write_text("run_id,scenario,strategy,rate,outage_s,produced,received_unique,lost,delivery_rate,"
                 "put_us_p50,drain_s,rss_delta_mb,disk_peak_mb\n"
                 "crash_ram_r200,crash,ram,200,20,100,70,30,0.7,27.5,1.0,1.4,\n", encoding="utf-8")
    assert appvideo.main(["show", str(p), "--scenario", "crash"]) == 0
    out = capsys.readouterr().out
    assert "crash_ram_r200" in out and "70.00" in out
