# edgebuf — Kesintili Ağlarda Edge Buffering (RAM vs SQLite) Karşılaştırması

IoT sensör verisinin, Edge Gateway → merkez bağlantısı kesildiğinde **RAM** ya da **SQLite** tamponunda saklanıp bağlantı dönünce iletilmesini kontrollü deneylerle karşılaştıran test düzeneği.

## Hızlı Başlangıç (Windows / PowerShell)

```powershell
pip install -r requirements.txt
```
```powershell
python -m pytest
```
```powershell
$env:PYTHONPATH="src"; python -m edgebuf.runner --profile quick
```

Sonuçlar her profil için ayrı klasöre yazılır: `results/<profil>/RESULTS.md`, `figures/`, `summary_agg.csv`.

Sonuç videosu (test verisinden otomatik):

```powershell
$env:PYTHONPATH="src"; python -m edgebuf.runner --profile demo
```
```powershell
$env:PYTHONPATH="src"; python -m edgebuf.video --results results/demo --agg results/full/summary_agg.csv
```
Makale için tam deney: `--profile full` (uzun sürer; profiller `config/experiments.json`).

## Etkileşimli Sonuç Panosu

162 koşuluk tam deneyin sonuçları: senaryo, hız, kesinti süresi ve metrik seçilerek karşılaştırılabilir. Pano şu an yalnızca size açık (paylaşım claude.ai üzerinden).
https://claude.ai/artifact/Ru6BFybtcim5ScVFAS51VA

**Herkese açık paylaşılabilen pano** (veriler sayfaya gömülü, oturum gerektirmez): https://claude.ai/artifact/VRuUAt93Cv5cVtGXadDU9w · yeniden üretmek için `python -m edgebuf.static_dashboard` → `results/full/dashboard.html`

## Sunum

10 slaytlık, 15 dakikalık sunum (konuşmacı notlarıyla): https://claude.ai/artifact/Emz5Qdd1FeMSf3ssoWMGjw · plan: [docs/07_SUNUM_PLANI.md](docs/07_SUNUM_PLANI.md)

## Belgeler

| Belge | İçerik |
|---|---|
| [docs/01_ARASTIRMA_PLANI.md](docs/01_ARASTIRMA_PLANI.md) | Araştırma soruları, hipotezler, değişkenler, protokol |
| [docs/02_MIMARI.md](docs/02_MIMARI.md) | Sistem mimarisi, modül sözleşmeleri, metrik tanımları |
| [docs/03_SONUCLAR_DEGERLENDIRME.md](docs/03_SONUCLAR_DEGERLENDIRME.md) | Bulguların değerlendirilmesi |
| [docs/04_PROJE_REHBERI.md](docs/04_PROJE_REHBERI.md) | Projenin nasıl kurulduğu ve nasıl kullanılacağı |
| [docs/06_GELECEK_CALISMALAR.md](docs/06_GELECEK_CALISMALAR.md) | Gelecek çalışmalar (hibrit tampon vb.) |
