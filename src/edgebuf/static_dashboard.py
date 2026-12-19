"""Verisi icine gomulu, tek dosyalik sonuc panosu (oturum/sunucu gerektirmez).

python -m edgebuf.static_dashboard [--results results/full] [--out <results>/dashboard.html]
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import pandas as pd

from .common import RESULTS_DIR

METRICS = {"delivery_pct": 1, "lost": 0, "put_us_p50": 0, "put_us_p99": 0, "drain_s": 2,
           "backlog_peak": 0, "rss_delta_mb": 2, "disk_peak_mb": 2}
T95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262}


def _r(x, d):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), d)


def aggregate(runs: pd.DataFrame) -> list[dict]:
    runs = runs.copy()
    runs["delivery_pct"] = runs["delivery_rate"] * 100
    out = []
    for (sc, st, rate, o), g in runs.groupby(["scenario", "strategy", "rate", "outage_s"]):
        row = {"key": f"{sc}_{st}_{int(rate)}_{int(o)}", "scenario": sc, "strategy": st,
               "rate": int(rate), "outage_s": int(o), "n": len(g)}
        for m, d in METRICS.items():
            v = g[m].dropna()
            if v.empty:
                row[m] = row[m + "_ci"] = None
                continue
            ci = T95.get(len(v), 1.96) * v.std(ddof=1) / math.sqrt(len(v)) if len(v) > 1 else None
            row[m], row[m + "_ci"] = _r(v.mean(), d), _r(ci, d)
        out.append(row)
    return out


def build(results: Path, out: Path) -> Path:
    runs = pd.read_csv(results / "summary.csv")
    agg = aggregate(runs)
    pts = [{"id": r.run_id, "st": r.strategy, "x": int(r.backlog_peak), "y": round(float(r.rss_delta_mb), 2)}
           for r in runs.itertuples() if pd.notna(r.backlog_peak) and pd.notna(r.rss_delta_mb)]
    strategies = [x for x in ["ram", "sqlite", "direct"] if x in set(runs["strategy"])]
    data = {"agg": agg, "pts": pts, "strategies": strategies, "runs": len(runs), "date": date.today().isoformat(),
            "source": str(results.as_posix()) + "/summary.csv"}
    html = TEMPLATE.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tek dosyalik sonuc panosu uret")
    ap.add_argument("--results", default=str(RESULTS_DIR / "full"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    res = Path(a.results)
    out = Path(a.out) if a.out else res / "dashboard.html"
    p = build(res, out)
    print(f"Pano yazildi: {p} ({p.stat().st_size / 1024:.0f} KB)")
    return 0


TEMPLATE = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Edge buffering sonuçları: RAM vs SQLite vs direct</title>
<meta name="claude:search" content="IoT edge gateway için RAM ve SQLite tamponlama stratejilerini, tamponsuz doğrudan (direct) iletimle birlikte karşılaştıran deneyin sonuç panosu. Senaryo, üretim hızı ve kesinti süresi seçilerek teslim oranı, yazma gecikmesi, iletme süresi ve bellek kullanımı karşılaştırılır. Açık ve koyu temalı (sunumla aynı renkler), grafik ve tablolardan oluşan bir veri panosu.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rubik:wght@300;600&family=Inter:wght@400;600&display=swap">
<script>
// Tema: ?theme=light|dark > kayıtlı seçim > sistem tercihi. Boyamadan önce uygulanır (titreme olmaz).
(() => {
  let t = new URLSearchParams(location.search).get('theme');
  if (t !== 'light' && t !== 'dark') { try { t = localStorage.getItem('edgebuf-theme'); } catch (e) { t = null; } }
  if (t !== 'light' && t !== 'dark') t = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  document.documentElement.dataset.theme = t;
})();
</script>
<style>
/* Renkler sunumla (deck.css) aynı: koyu = lacivert slayt, açık = krem slayt */
:root,:root[data-theme=dark]{color-scheme:dark;--bg:#14213D;--panel:#1D2C4D;--line:#2E4068;--ink:#F6F5F1;--mute:#C9D4E3;--ram:#7FB3E8;--sql:#F2A65A;--dir:#A3AEC2;--focus:#F2A65A;--tip:#0E1830}
:root[data-theme=light]{color-scheme:light;--bg:#F6F5F1;--panel:#FDFCF9;--line:#E2DFD6;--ink:#14213D;--mute:#4A5568;--ram:#1F6FB4;--sql:#B85E08;--dir:#6B7280;--focus:#1F6FB4;--tip:#FFFFFF}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}
main{max-width:1240px;margin:0 auto;padding:32px 20px 48px}
h1{font:300 clamp(32px,5vw,52px)/1.05 Rubik,Inter,sans-serif;margin:0 0 16px;max-width:22ch}
h2{font:600 20px/1.2 Rubik,Inter,sans-serif;margin:0 0 4px}
.top{display:flex;justify-content:flex-end;margin-bottom:8px}
.theme-btn{font:600 14px Inter,sans-serif;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:999px;padding:8px 16px;min-height:40px;cursor:pointer}
.theme-btn:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
p{margin:0}
.sub{color:var(--mute);font-size:14px}
.lede{color:var(--mute);max-width:68ch;margin-bottom:28px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:28px}
.kpi{border-top:2px solid var(--line);padding-top:10px}
.kpi b{display:block;font:300 44px/1 Rubik,Inter,sans-serif;margin-bottom:6px}
.ram{color:var(--ram)}.sql{color:var(--sql)}.dir{color:var(--dir)}
.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin-bottom:20px;position:sticky;top:0;background:var(--bg);padding:10px 0;z-index:2}
label{display:flex;flex-direction:column;gap:4px;font-size:13px;color:var(--mute)}
select{font:16px Inter,sans-serif;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 12px;min-height:44px}
select:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.legend{display:flex;gap:16px;font-size:14px;color:var(--mute);margin-left:auto}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px;display:flex;flex-direction:column;gap:12px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
th{font-weight:600;font-size:13px;color:var(--mute)}
td small{color:var(--mute);margin-left:4px}
.bars{display:flex;flex-direction:column;gap:14px}
.bar-group p{font-size:14px;color:var(--mute);margin-bottom:6px}
.bar{display:flex;align-items:center;gap:10px;margin:4px 0}
.bar span{height:22px;border-radius:4px}
.bar em{font-style:normal;white-space:nowrap;font-variant-numeric:tabular-nums;font-size:14px}
svg{display:block;width:100%;height:280px;overflow:visible}
svg text{fill:var(--mute);font:12px Inter,sans-serif}
svg .lbl{fill:var(--ink);font-weight:600}
.scroll{overflow-x:auto}
.gain{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:20px}
.gain .save{color:var(--ink);font-weight:600;font-size:14px;margin-top:6px}
.tip{position:fixed;pointer-events:none;background:var(--tip);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:13px;white-space:pre;z-index:5}
footer{margin-top:28px;color:var(--mute);font-size:13px}
details{margin-top:12px}
@media(max-width:600px){table{font-size:13px}.legend{margin-left:0}}
</style>
</head>
<body>
<main>
<div class="top"><button type="button" class="theme-btn" id="theme-btn" aria-pressed="false">Açık tema</button></div>
<h1>Gateway çökünce RAM tamponu verinin <span id="h-loss">—</span> kadarını kaybediyor; SQLite hiçbirini</h1>
<p class="lede">IoT gateway'inin merkeze bağlantısı koptuğunda sensör verisi ya bellekte (RAM) ya da diskte (SQLite) bekletildi; karşılaştırma için tamponsuz doğrudan iletim (direct) de ölçüldü. <span id="h-runs">—</span> kontrollü koşunun sonuçları: güvenlik SQLite'ta, hız RAM'de; tampon olmadan kesintide üretilen veri kayboluyor.</p>
<div class="kpis" id="kpis"></div>

<div class="controls">
<label>Senaryo<select id="scenario"><option value="outage">Yalnız ağ kesintisi</option><option value="crash" selected>Kesinti + gateway çökmesi</option><option value="capacity">Sınırlı tampon kapasitesi</option></select></label>
<label>Üretim hızı<select id="rate"><option value="50">50 msg/s</option><option value="200">200 msg/s</option><option value="500" selected>500 msg/s</option></select></label>
<label>Kesinti süresi<select id="outage"><option value="10">10 sn</option><option value="30">30 sn</option><option value="60" selected>60 sn</option></select></label>
<div class="legend" id="legend"></div>
</div>

<section class="card" id="gain-card" style="margin-bottom:16px"><h2>Tampon olmasaydı: direct iletimle karşılaştırma</h2><p class="sub" id="gain-sub"></p><div class="gain" id="gain"></div></section>

<div class="grid">
<section class="card"><h2>Seçili koşulda karşılaştırma</h2><p class="sub">3 tekrarın ortalaması; küçük yazı ± %95 güven aralığı.</p><table id="cmp"></table><p class="sub" id="cmp-note"></p></section>
<section class="card"><h2>Teslim oranı, senaryoya göre</h2><p class="sub">Seçili hız ve kesinti süresinde, merkeze ulaşan benzersiz mesaj / üretilen.</p><div class="bars" id="bars"></div></section>
<section class="card"><h2>Metriğin üretim hızıyla değişimi</h2><label>Metrik<select id="metric"><option value="put_us_p50">Tampona yazma p50 (µs)</option><option value="put_us_p99">Tampona yazma p99 (µs)</option><option value="drain_s">Birikimi iletme süresi (sn)</option><option value="rss_delta_mb">Bellek artışı (MB)</option><option value="disk_peak_mb">Disk kullanımı (MB)</option><option value="delivery_pct">Teslim oranı (%)</option><option value="lost">Kayıp mesaj</option></select></label><svg id="trend" role="img" aria-label="Seçili metriğin üretim hızına göre değişimi, stratejilere göre"></svg></section>
<section class="card"><h2>Bellek artışı, birikime göre (tüm koşular)</h2><p class="sub">Her nokta bir koşu. RAM'de bellek biriken mesajla doğrusal büyüyor.</p><svg id="mem" role="img" aria-label="Her koşu için en yüksek birikime karşı bellek artışı"></svg></section>
</div>

<section class="card" style="margin-top:16px"><h2>Seçili senaryonun tüm koşulları</h2><div class="scroll"><table id="all"></table></div></section>

<footer>
<p id="src">—</p>
<details><summary>Metrik tanımları ve yöntem</summary><p>Teslim oranı: merkeze ulaşan benzersiz mesaj / gateway'in ürettiği mesaj. Tampona yazma: bir mesajın tampona eklenme süresi. Birikimi iletme süresi: bağlantı döndükten sonra kesinti öncesi üretilmiş son mesajın merkeze ulaşmasına kadar geçen süre (MQTT yeniden bağlanma gecikmesi dahil). Bellek artışı: gateway sürecinin en yüksek RSS değeri eksi ısınma dönemi ortalaması. Kapasite senaryosunda tampon kesintide birikecek mesajın %50'si ile sınırlı, en eski mesaj düşürülür. Direct (baseline): uygulama tamponu yok; mesaj üretildiği anda QoS1 ile gönderilir, bağlantı yoksa düşürülür. Tamponu olmadığı için kapasite senaryosunda koşulmadı; yazma süresi olarak publish çağrısının süresi ölçüldü. Çökme senaryosunda gateway kesintinin ortasında zorla sonlandırılıp aynı tamponla yeniden başlatılır. Tüm koşular tek bir Windows makinesinde, yerel MQTT broker ve TCP proxy ile yapıldı; mutlak gecikmeler gerçek ağdan düşüktür, karşılaştırma görelidir.</p></details>
</footer>
</main>
<div class="tip" id="tip" hidden></div>
<script>
{
const D = /*DATA*/null;
const $ = (i) => document.getElementById(i);
const S = {scenario: 'crash', rate: 500, outage: 60, metric: 'put_us_p50'};
const STR = D.strategies || ['ram', 'sqlite'], NAME = {ram: 'RAM', sqlite: 'SQLite', direct: 'Direct'}, COL = {ram: 'var(--ram)', sqlite: 'var(--sql)', direct: 'var(--dir)'}, CLS = {ram: 'ram', sqlite: 'sql', direct: 'dir'};
// direct'te tampon yok: yazma, iletme ve disk metrikleri tampon stratejileriyle karşılaştırılamaz
const NA = {direct: ['put_us_p50', 'put_us_p99', 'drain_s', 'disk_peak_mb']};
const na = (st, m) => (NA[st] || []).includes(m);
const SCEN = {outage: 'Ağ kesintisi', crash: 'Kesinti + çökme', capacity: 'Sınırlı kapasite'};
const MN = {delivery_pct: 'Teslim oranı (%)', lost: 'Kayıp mesaj', put_us_p50: 'Tampona yazma p50 (µs)', put_us_p99: 'Tampona yazma p99 (µs)', drain_s: 'Birikimi iletme (sn)', backlog_peak: 'En yüksek birikim', rss_delta_mb: 'Bellek artışı (MB)', disk_peak_mb: 'Disk kullanımı (MB)'};
const DEC = {delivery_pct: 1, lost: 0, put_us_p50: 0, put_us_p99: 0, drain_s: 2, backlog_peak: 0, rss_delta_mb: 2, disk_peak_mb: 2};
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const nf = (v, m) => v === null || v === undefined ? '—' : Number(v).toLocaleString('tr-TR', {minimumFractionDigits: DEC[m] ?? 2, maximumFractionDigits: DEC[m] ?? 2});
const row = (sc, st, r, o) => D.agg.find((x) => x.key === `${sc}_${st}_${r}_${o}`);
const tip = $('tip');
const showTip = (e, t) => { tip.textContent = t; tip.hidden = false; tip.style.left = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = (e.clientY - tip.offsetHeight - 10) + 'px'; };
document.addEventListener('pointerover', (e) => { const t = e.target.closest('[data-tip]'); if (!t) tip.hidden = true; });
document.addEventListener('pointermove', (e) => { const t = e.target.closest('[data-tip]'); if (t) showTip(e, t.dataset.tip); });

function header() {
  const cr = row('crash', 'ram', 500, 60), cs = row('crash', 'sqlite', 500, 60);
  const pr = row('outage', 'ram', 500, 60), ps = row('outage', 'sqlite', 500, 60);
  $('h-loss').textContent = '%' + nf(100 - cr.delivery_pct, 'delivery_pct');
  $('h-runs').textContent = D.runs;
  const k = [
    [nf(cr.delivery_pct, 'delivery_pct'), 'ram', 'RAM teslim oranı (%), çökmede, 500 msg/s × 60 sn'],
    [nf(cs.delivery_pct, 'delivery_pct'), 'sql', 'SQLite teslim oranı (%), aynı koşulda'],
    [Math.round(ps.put_us_p50 / pr.put_us_p50) + '×', 'sql', `SQLite'a yazma RAM'den yavaş (${nf(pr.put_us_p50, 'put_us_p50')} µs → ${nf(ps.put_us_p50, 'put_us_p50')} µs)`],
    ['+' + nf(pr.rss_delta_mb, 'rss_delta_mb') + ' MB', 'ram', `RAM bellek artışı; SQLite'ta +${nf(ps.rss_delta_mb, 'rss_delta_mb')} MB`]
  ];
  const dr = row('outage', 'direct', 500, 60);
  if (dr) k.push([nf(dr.delivery_pct, 'delivery_pct'), 'dir', 'Direct (tamponsuz) teslim oranı (%), yalnız kesintide, 500 msg/s × 60 sn']);
  $('legend').innerHTML = STR.map((st) => `<span><i style="background:${COL[st]}"></i>${NAME[st]}</span>`).join('');
  $('kpis').innerHTML = k.map(([v, c, l]) => `<div class="kpi"><b class="${c}">${esc(v)}</b><span class="sub">${esc(l)}</span></div>`).join('');
  $('src').textContent = `Kaynak: ${D.source} · ${D.runs} koşu · her koşul 3 tekrar · üretim tarihi ${D.date}`;
}

function cmp() {
  const ms = ['delivery_pct', 'lost', 'put_us_p50', 'put_us_p99', 'drain_s', 'backlog_peak', 'rss_delta_mb', 'disk_peak_mb'];
  const r = Object.fromEntries(STR.map((s) => [s, row(S.scenario, s, S.rate, S.outage)]));
  const cell = (x, m, st) => !x || x[m] === null || na(st, m) ? '<td>—</td>' : `<td>${nf(x[m], m)}${x[m + '_ci'] ? `<small>± ${nf(x[m + '_ci'], m)}</small>` : ''}</td>`;
  $('cmp').innerHTML = '<thead><tr><th>Metrik</th>' + STR.map((s) => `<th class="${CLS[s]}">${NAME[s]}</th>`).join('') + '</tr></thead><tbody>' +
    ms.map((m) => `<tr><td>${MN[m]}</td>${STR.map((s) => cell(r[s], m, s)).join('')}</tr>`).join('') + '</tbody>';
  $('cmp-note').textContent = STR.includes('direct') ? (r.direct ? 'Direct: tampon olmadığı için yazma, iletme ve disk metrikleri uygulanmaz (—).' : S.scenario === 'capacity' ? 'Direct bu senaryoda koşulmadı (tamponu yok).' : 'Direct için bu koşulda veri yok.') : '';
}

function bars() {
  $('bars').innerHTML = Object.keys(SCEN).map((sc) => `<div class="bar-group"><p>${SCEN[sc]}</p>` + STR.map((st) => {
    const x = row(sc, st, S.rate, S.outage); const v = x ? x.delivery_pct : 0;
    if (!x) return `<div class="bar"><em class="sub">${NAME[st]}: ${sc === 'capacity' ? 'bu senaryoda koşulmadı' : 'veri yok'}</em></div>`;
    return `<div class="bar" data-tip="${esc(`${SCEN[sc]} · ${NAME[st]}\nTeslim %${nf(v, 'delivery_pct')} ± ${nf(x && x.delivery_pct_ci, 'delivery_pct')}\nKayıp ${nf(x && x.lost, 'lost')} mesaj`)}"><span style="width:${v * 0.8}%;background:${COL[st]}"></span><em>%${nf(v, 'delivery_pct')}</em></div>`;
  }).join('') + '</div>').join('');
}

function gain() {
  const card = $('gain-card');
  if (!STR.includes('direct')) { card.hidden = true; return; }
  const sc = S.scenario === 'capacity' ? 'outage' : S.scenario;
  const outs = [...new Set(D.agg.map((r) => r.outage_s))].sort((a, b) => a - b);
  $('gain-sub').textContent = `${SCEN[sc]} senaryosu, ${S.rate} msg/s${S.scenario === 'capacity' ? ' (kapasite senaryosunda direct koşulmadığı için ağ kesintisi gösteriliyor)' : ''}. Direct'te tampon yok: kesinti sırasında üretilen veri düşürülür.`;
  $('gain').innerHTML = outs.map((o) => {
    const d = row(sc, 'direct', S.rate, o);
    const buf = STR.filter((st) => st !== 'direct').map((st) => [st, row(sc, st, S.rate, o)]).filter(([, x]) => x);
    const bars = STR.map((st) => {
      const x = row(sc, st, S.rate, o); if (!x) return '';
      return `<div class="bar" data-tip="${esc(`${NAME[st]} · ${o} sn kesinti\nTeslim %${nf(x.delivery_pct, 'delivery_pct')}\nKayıp ${nf(x.lost, 'lost')} mesaj`)}"><span style="width:${x.delivery_pct * 0.6}%;background:${COL[st]}"></span><em>${NAME[st]} %${nf(x.delivery_pct, 'delivery_pct')}</em></div>`;
    }).join('');
    const best = buf.length ? buf.reduce((a, b) => (a[1].lost <= b[1].lost ? a : b)) : null;
    const tied = best ? buf.filter(([, x]) => x.delivery_pct.toFixed(1) === best[1].delivery_pct.toFixed(1)).map(([st]) => NAME[st]) : [];
    const save = d && best ? `<p class="save">${tied.join(' ve ')} tamponu direct'e göre ${nf(Math.max(0, d.lost - best[1].lost), 'lost')} mesajı kurtarıyor</p>` : '';
    return `<div class="bar-group"><p>Kesinti ${o} sn</p>${bars}${save}</div>`;
  }).join('');
}

function svgSize(el) { const w = el.clientWidth || 480; el.setAttribute('viewBox', `0 0 ${w} 280`); return w; }

function trend() {
  const el = $('trend'), W = svgSize(el), H = 280, m = {t: 20, r: 20, b: 30, l: 54}, met = S.metric, rates = [50, 200, 500];
  const ser = STR.filter((st) => !na(st, met)).map((st) => ({st, p: rates.map((r) => row(S.scenario, st, r, S.outage)).filter((x) => x && x[met] !== null)}));
  const all = ser.flatMap((s) => s.p.map((x) => x[met] + (x[met + '_ci'] || 0)));
  if (!all.length) { el.innerHTML = `<text x="${W / 2}" y="${H / 2}" text-anchor="middle">Bu metrik bu seçimde yok (RAM diske yazmaz).</text>`; return; }
  const ymax = Math.max(...all) * 1.15 || 1;
  const X = (r) => m.l + (r - 30) / 490 * (W - m.l - m.r), Y = (v) => H - m.b - v / ymax * (H - m.t - m.b);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * ymax);
  let s = ticks.map((t) => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(t)}" y2="${Y(t)}" stroke="var(--line)"/><text x="${m.l - 8}" y="${Y(t) + 4}" text-anchor="end">${nf(t, met === 'delivery_pct' ? 'lost' : met)}</text>`).join('');
  s += rates.map((r) => `<text x="${X(r)}" y="${H - 8}" text-anchor="middle">${r} msg/s</text>`).join('');
  const labels = [];
  for (const {st, p} of ser) {
    s += `<polyline fill="none" stroke="${COL[st]}" stroke-width="2.5" points="${p.map((x) => X(x.rate) + ',' + Y(x[met])).join(' ')}"/>`;
    for (const x of p) {
      const ci = x[met + '_ci'] || 0;
      s += `<line x1="${X(x.rate)}" x2="${X(x.rate)}" y1="${Y(Math.max(0, x[met] - ci))}" y2="${Y(x[met] + ci)}" stroke="${COL[st]}" stroke-width="1.5"/>`;
      s += `<circle cx="${X(x.rate)}" cy="${Y(x[met])}" r="6" fill="${COL[st]}" data-tip="${esc(`${NAME[st]} · ${x.rate} msg/s\n${MN[met]}: ${nf(x[met], met)} ± ${nf(x[met + '_ci'], met)}`)}"/>`;
      labels.push({r: x.rate, y: Y(x[met]), t: nf(x[met], met), c: COL[st]});
    }
  }
  for (const r of rates) {
    const ls = labels.filter((l) => l.r === r).sort((a, b) => a.y - b.y);
    if (ls.length === 1) { ls[0].y -= 8; continue; }
    for (let i = 1; i < ls.length; i++) if (ls[i].y - ls[i - 1].y < 16) ls[i].y = ls[i - 1].y + 16;
    ls[0].y -= 6; ls[ls.length - 1].y += 12;
  }
  s += labels.map((l) => `<text class="lbl" x="${X(l.r) + (l.r === 500 ? -10 : 10)}" y="${l.y}" text-anchor="${l.r === 500 ? 'end' : 'start'}" style="fill:${l.c}">${esc(l.t)}</text>`).join('');
  el.innerHTML = s;
}

function mem() {
  const el = $('mem'), W = svgSize(el), H = 280, m = {t: 16, r: 16, b: 30, l: 54};
  const xmax = Math.max(...D.pts.map((p) => p.x)) * 1.05, ymax = Math.max(...D.pts.map((p) => p.y)) * 1.1;
  const X = (v) => m.l + v / xmax * (W - m.l - m.r), Y = (v) => H - m.b - v / ymax * (H - m.t - m.b);
  let s = [0, 0.25, 0.5, 0.75, 1].map((f) => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(f * ymax)}" y2="${Y(f * ymax)}" stroke="var(--line)"/><text x="${m.l - 8}" y="${Y(f * ymax) + 4}" text-anchor="end">${nf(f * ymax, 'disk_peak_mb')}</text>`).join('');
  const n = W < 420 ? 3 : 5;
  s += Array.from({length: n}, (_, i) => i * xmax / (n - 1) / 1.05).map((v) => `<text x="${X(v)}" y="${H - 8}" text-anchor="middle">${Math.round(v / 1000)}k</text>`).join('');
  s += `<text x="${m.l}" y="10">MB</text><text x="${W - m.r}" y="${H - 22}" text-anchor="end">birikim (mesaj)</text>`;
  s += D.pts.map((p) => `<circle cx="${X(p.x)}" cy="${Y(p.y)}" r="4.5" fill="${COL[p.st]}" fill-opacity=".8" data-tip="${esc(`${p.id}\nbirikim ${p.x.toLocaleString('tr-TR')} mesaj\nbellek +${nf(p.y, 'rss_delta_mb')} MB`)}"/>`).join('');
  el.innerHTML = s;
}

function all() {
  const cols = ['strategy', 'rate', 'outage_s', 'delivery_pct', 'delivery_pct_ci', 'lost', 'put_us_p50', 'put_us_p99', 'drain_s', 'rss_delta_mb', 'disk_peak_mb'];
  const head = ['Strateji', 'Hız', 'Kesinti (sn)', 'Teslim %', '± GA', 'Kayıp', 'put p50 µs', 'put p99 µs', 'İletme sn', 'ΔRSS MB', 'Disk MB'];
  const rs = D.agg.filter((r) => r.scenario === S.scenario);
  $('all').innerHTML = '<thead><tr>' + head.map((h) => `<th>${h}</th>`).join('') + '</tr></thead><tbody>' + rs.map((r) => '<tr>' + cols.map((c) =>
    `<td>${c === 'strategy' ? `<span class="${CLS[r.strategy] || ''}">${NAME[r.strategy] || esc(r.strategy)}</span>` : (c === 'rate' || c === 'outage_s') ? r[c] : na(r.strategy, c) ? '—' : nf(r[c], c.replace('_ci', ''))}</td>`).join('') + '</tr>').join('') + '</tbody>';
}

const draw = () => { gain(); cmp(); bars(); trend(); mem(); all(); };
for (const id of ['scenario', 'rate', 'outage', 'metric']) {
  const el = $(id);
  el.addEventListener('change', () => { S[id] = id === 'scenario' || id === 'metric' ? el.value : +el.value; draw(); });
}
const themeBtn = $('theme-btn');
const syncTheme = () => {
  const light = document.documentElement.dataset.theme === 'light';
  themeBtn.textContent = light ? 'Koyu tema' : 'Açık tema';
  themeBtn.setAttribute('aria-pressed', String(light));
  themeBtn.setAttribute('aria-label', light ? 'Koyu temaya geç' : 'Açık temaya geç');
};
themeBtn.addEventListener('click', () => {
  const t = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem('edgebuf-theme', t); } catch (e) { /* dosyadan açılınca kayıt engellenebilir */ }
  syncTheme();
});
syncTheme();
header();
draw();
const ro = new ResizeObserver(() => { trend(); mem(); });
ro.observe($('trend'));
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    raise SystemExit(main())
