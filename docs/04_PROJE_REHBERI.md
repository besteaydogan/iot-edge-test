# 04 — Proje Rehberi: Ne Yaptık, Nasıl Yaptık?

## 1. Proje Ne?

Bir IoT gateway'inin merkeze bağlantısı koptuğunda sensör verisini **nerede saklaması gerektiği** sorusunu deneysel olarak yanıtlayan bir **test düzeneği**. İki strateji karşılaştırılır:

- **RAM tamponu:** hızlıdır, ama gateway çökerse veri kaybolur.
- **SQLite tamponu:** diske yazar, çökmeden sonra veri korunur, ama her yazma daha pahalıdır.

Düzenek aynı koşulları otomatik olarak tekrar tekrar üretir, ölçer, grafikleştirir ve raporlar.

## 2. Nasıl Çalışıyor? (bir koşunun hikâyesi)

```
 Sensörler (10 thread) ──put──► [Tampon: RAM | SQLite] ──QoS1──► NetEm proxy ──► MQTT Broker ──► Collector
       gateway.py süreci              ▲ PUBACK gelince sil        (kesinti düğmesi)                (received.csv)
                                      │
                            runner.py zaman çizelgesini yönetir
```

1. `runner.py` broker'ı, kesinti proxy'sini (NetEm), collector'ı ve gateway'i başlatır.
2. Sensörler mesaj üretir. Her mesaj **önce tampona yazılır**, gönderici tampondan okuyup gönderir ve onay (PUBACK) gelince siler.
3. Isınma süresinden sonra runner `netem.down()` çağırır ve bağlantı kopar. Mesajlar tamponda birikir.
4. *crash* senaryosunda kesintinin ortasında gateway süreci zorla öldürülür ve yeniden başlatılır.
5. `netem.up()` ile bağlantı geri gelir. Biriken mesajlar boşaltılır (drain).
6. Her mesaj üretimde `produced.csv`'ye, alımda `received.csv`'ye yazılır. Gateway her 0,5 sn'de bellek ve tampon durumunu `gw_stats.csv`'ye kaydeder.
7. `analysis.py` bu dosyaları birleştirir: teslim oranı, kayıp, put gecikmesi, drain süresi, bellek ve disk → tablolar, grafikler, `RESULTS.md`.

**Neden kendi broker'ımız?** Windows'ta yönetici yetkisi ve kurulum gerektirmemek için. İki strateji aynı broker'ı kullandığından karşılaştırmayı etkilemez. İstenirse `--external-broker` ile Mosquitto kullanılabilir.
**Kesinti neden proxy ile?** Ağ adaptörünü kapatmak yönetici yetkisi ister ve kontrol edilmesi zordur. Proxy ise milisaniye hassasiyetinde, tekrarlanabilir kesinti sağlar.

## 3. Nasıl İnşa Ettik? (süreç)

| Adım | Kim | Ne |
|---|---|---|
| 1. Planlama | Ana oturum | Araştırma soruları, hipotezler, değişkenler, protokol → `01_ARASTIRMA_PLANI.md` |
| 2. Sözleşmeler | Ana oturum | Mimari, modül arayüzleri, CSV şemaları, metrik tanımları → `02_MIMARI.md`, `common.py`, `buffers/base.py`, `experiments.json` |
| 3. Paralel geliştirme | 3 ajan aynı anda | **Ajan A:** broker + NetEm + testleri · **Ajan B:** RAM/SQLite tampon, sensörler, gateway + testleri · **Ajan C:** collector, runner, analiz/grafik + testleri |
| 4. Entegrasyon | Ana oturum | 16 birim testi → smoke deneyi (2 koşu) → quick deneyi (12 koşu) |
| 5. Görsel kontrol | Ana oturum | Zaman çizelgesi ve teslim oranı grafikleri incelendi |
| 6. Değerlendirme | Ana oturum | `03_SONUCLAR_DEGERLENDIRME.md` |
| 7. Demo & video | Ana oturum + 1 ajan | Demo planı (`05`), `demo` profili, `video.py` ajanla yazıldı; video demo koşularından üretildi ve kareleri kontrol edildi |
| 8. Uygulama videosu & gelecek çalışmalar | Ana oturum + 1 ajan | `appvideo.py` gerçek terminal oturumunu kaydedip videoya çevirir; hibrit tampon vb. `06_GELECEK_CALISMALAR.md` |

**Token optimizasyonu:** Ajanlar arasındaki tek ortak bilgi `02_MIMARI.md` oldu. Her ajan yalnız kendi dosyalarını yazdı ve kısa rapor döndü. Arayüzler önceden sabitlendiği için ajanlar birbirini beklemeden paralel çalıştı ve entegrasyonda hiç kod düzeltmesi gerekmedi (yalnız `pytest.ini`'ye Windows geçici klasör ayarı eklendi).

## 4. Dosya Haritası

| Dosya | Satır | Görev |
|---|---|---|
| `src/edgebuf/common.py` | 59 | Sabitler, mesaj şeması, CSV başlıkları |
| `src/edgebuf/buffers/` | 185 | `Buffer` arayüzü, `RamBuffer`, `SqliteBuffer`, `make_buffer` |
| `src/edgebuf/sensors.py` | 50 | Sapma biriktirmeyen sensör üreticileri |
| `src/edgebuf/gateway.py` | 177 | Sakla-ilet gateway süreci |
| `src/edgebuf/broker.py` | 275 | Minimal MQTT 3.1.1 broker |
| `src/edgebuf/netem.py` | 117 | Kesinti emülatörü (TCP proxy) |
| `src/edgebuf/collector.py` | 106 | Merkezi sunucu / toplayıcı |
| `src/edgebuf/runner.py` | 195 | Deney matrisini çalıştırır |
| `src/edgebuf/analysis.py` | 413 | Metrikler, istatistik, grafikler, RESULTS.md |
| `src/edgebuf/video.py` | – | Test verisinden sonuç videosu |
| `src/edgebuf/appvideo.py` | – | Terminal oturumu kaydı → uygulama videosu |
| `tests/` | – | 25 test (broker/netem, tamponlar, direct gateway, analiz, video, uygulama videosu, ekran kaydı) |

## 5. Kullanım

```powershell
python -m pytest
```
```powershell
$env:PYTHONPATH="src"; python -m edgebuf.runner --profile quick
```
```powershell
$env:PYTHONPATH="src"; python -m edgebuf.runner --profile full
```
```powershell
$env:PYTHONPATH="src"; python -m edgebuf.analysis
```

Faydalı seçenekler: `--only-strategy sqlite`, `--only-scenario crash`, `--reps 5`, `--no-analysis`.
Yeni bir deney profili eklemek için `config/experiments.json` içine `profiles` altında bir kayıt eklemeniz yeterli.

## 6. Sunum İçin Önerilen Akış

1. **Problem:** Kesintili bağlantı → veri kaybı riski (1 slayt)
2. **Soru ve hipotezler:** `01 §2` tablosu
3. **Düzenek:** §2'deki diyagram + "neden proxy/broker" notu
4. **Protokol:** zaman çizelgesi (`01 §4`) + `figures/timeline_crash_ram.png` (kaybın görsel kanıtı)
5. **Videolar:** önce `results/appvideo/app_demo.gif` (nasıl ölçtük, ≈90 sn), sonra `results/demo/video/demo.gif` (ne bulduk, ≈40 sn)
6. **Bulgular:** `delivery_rate.png`, `put_latency.png`, `resources_vs_backlog.png`, `drain_vs_rate.png`
7. **Karar tablosu:** `03 §3`
8. **Sınırlılıklar ve ileri çalışma:** `03 §4`, hibrit tampon

## 7. Sonraki Adımlar

- ✅ `full` profili çalıştırıldı (162 koşu, ≈2,4 saat), `03` bu verilerle yazıldı.
- ✅ Kontrol grubu `direct` (tamponsuz) eklendi: `--profile full --only-strategy direct` ile 54 koşu (≈48 dk) aynı `raw` klasörüne yazıldı; analiz ve pano 216 koşuyla yeniden üretildi. Video son sahnede GA'lı tam sonuçları gösteriyor.
- Drain süresi GA'larını daraltmak için 500 msg/s koşularında tekrar sayısını artırmak.
- Gelecek çalışmalar ayrıntılı olarak `06_GELECEK_CALISMALAR.md` dosyasında planlandı; ana iş paketi GÇ1 hibrit tampon.
- Paket kaybı/jitter emülasyonu (NetEm'e gecikme ekleme).
