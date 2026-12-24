# edgebuf — Kesintili Ağlarda Edge Buffering (RAM vs SQLite) Karşılaştırması

IoT sensör verisinin, Edge Gateway → merkez bağlantısı kesildiğinde **RAM** ya da **SQLite** tamponunda saklanıp bağlantı dönünce iletilmesini kontrollü deneylerle karşılaştıran test düzeneği. Tamponlamanın kazancını göstermek için tamponsuz **doğrudan iletim (direct)** de kontrol grubu (baseline) olarak ölçülür: mesaj üretildiği anda gönderilir, bağlantı yoksa düşürülür.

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

### Yerelde çalıştırıp inceleme

Pano, verisi içine gömülü tek bir HTML dosyasıdır; sunucu veya oturum gerekmez. Deney sonuçlarından (`results/full/summary.csv`) üretilir:

```powershell
$env:PYTHONPATH="src"; python -m edgebuf.static_dashboard
```
```powershell
start results/full/dashboard.html
```

Başka bir profilin sonuçları için: `python -m edgebuf.static_dashboard --results results/quick`. Sayfanın üstündeki senaryo, üretim hızı ve kesinti süresi seçimleri tüm kartları günceller. "Tampon olmasaydı" kartı direct ile RAM/SQLite'ın teslim oranını ve tamponun kurtardığı mesaj sayısını gösterir. "Metriğin üretim hızıyla değişimi" grafiğinde metrik ayrıca seçilir. Noktaların ve çubukların üzerine gelince ayrıntı görünür. Direct'te tampon olmadığı için yazma, iletme ve disk metrikleri "—" olarak gösterilir.

Panonun açık ve koyu teması var; renkler sunumla aynı (krem ve lacivert slaytlar). Sağ üstteki düğme temayı değiştirir ve seçim tarayıcıda hatırlanır. İlk açılışta sistem tercihi kullanılır. Adresin sonuna `?theme=light` ya da `?theme=dark` eklenerek tema sabitlenebilir; sunuma gömerken işe yarar.

### 216 koşuluk sonuç panosu

Tam deneyin tüm sonuçlarını gösterir: tamponlu stratejiler (RAM ve SQLite) için 162 koşu ve tamponsuz kontrol grubu (direct) için 54 koşu, toplam **216 koşu**. Direct'in tamponu olmadığı için sınırlı kapasite senaryosunda koşulmadı.

**[Panoyu tarayıcıda aç](https://besteaydogan.github.io/iot-edge-test/results/full/dashboard.html)** (herkese açık, oturum gerektirmez)

| Sürüm | Bağlantı | Erişim |
|---|---|---|
| GitHub Pages | https://besteaydogan.github.io/iot-edge-test/results/full/dashboard.html | Herkese açık |
| Web panosu (veriler sayfaya gömülü) | https://claude.ai/artifact/VRuUAt93Cv5cVtGXadDU9w | claude.ai'deki paylaşım ayarına bağlı |
| Veri panosu (aynı 216 koşu) | https://claude.ai/artifact/Ru6BFybtcim5ScVFAS51VA | claude.ai'deki paylaşım ayarına bağlı |
| Repodaki HTML dosyası | [results/full/dashboard.html](results/full/dashboard.html) | İndirip tarayıcıda açın; GitHub yalnızca kaynak kodunu gösterir |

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
