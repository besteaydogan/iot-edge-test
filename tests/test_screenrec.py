from PIL import Image, ImageDraw

from edgebuf import screenrec as sr


def _frame(path, n):
    im = Image.new("RGB", (400, 200), (12, 12, 12))
    d = ImageDraw.Draw(im)
    d.rectangle((10, 10, 10 + n * 40, 120), fill=(200, 200, 200))
    im.save(path)


def test_duration_rules():
    p, comp = sr.play_duration(10.0)          # duran -> 2.5 sn tavan
    assert p == sr.STATIC_CAP and comp
    p, comp = sr.play_duration(2.0)           # kisa durma -> gercek zamanli
    assert p == 2.0 and not comp
    p, comp = sr.play_duration(0.8)           # degisen -> 4x
    assert abs(p - 0.2) < 1e-9 and comp


def test_caption_at():
    steps = [(100.0, "A"), (200.0, "B"), (300.0, "DEMO_DONE")]
    assert caption_ok(steps)


def caption_ok(steps):
    assert sr.caption_at(steps, 50).startswith("Oturum")
    assert sr.caption_at(steps, 150) == "A"
    assert sr.caption_at(steps, 250) == "B"
    return sr.caption_at(steps, 301) == "Bitti"


def test_render_synthetic(tmp_path):
    fr = tmp_path / "frames"
    fr.mkdir()
    t0 = 1_700_000_000.0
    # 0-0.6 sn degisen, sonra ~9 sn duran, sonra tekrar degisen
    times = [(0.0, 1), (0.33, 2), (0.66, 3)] + [(1.0 + i * 0.33, 3) for i in range(27)] + \
            [(10.0, 4), (10.33, 5)]
    for t, n in times:
        _frame(fr / f"f_{int((t0 + t) * 1000)}.png", n)
    (tmp_path / "steps.log").write_text(f"{t0:.3f}\tAdim 1\n{t0 + 10:.3f}\tAdim 2\n"
                                        f"{t0 + 11:.3f}\tDEMO_DONE\n", encoding="utf-8")
    files = sr._frame_files(fr)
    kept = sr.select_changed(files)
    assert 4 <= len(kept) <= 6                      # duran kareler birlesti
    pl = sr.plan(kept, files[-1][0] + 1.0)
    static = [x for x in pl if x[2] == sr.STATIC_CAP]
    assert static and all(x[2] <= sr.STATIC_CAP for x in pl)
    assert any(x[2] < 0.3 for x in pl)              # degisenler hizlandi
    info = sr.render(tmp_path, with_cards=False)
    assert (tmp_path / "screen_demo.gif").exists()
    assert info["frames"] == len(kept)
