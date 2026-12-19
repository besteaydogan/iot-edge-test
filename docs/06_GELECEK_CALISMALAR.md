# 06 — Gelecek Çalışmalar (Future Work)

Bu belge, `03`'teki bulguların açtığı soruları **aynı düzenek üzerinde** test edilebilir iş paketlerine dönüştürür. Her madde mevcut mimariye (`02`) en az değişiklikle eklenecek şekilde planlanmıştır.

## 1. Öncelik Sırası ve Gerekçe

| # | Çalışma | Hangi bulgudan doğdu | Öncelik |
|---|---|---|---|
| GÇ1 | **Hibrit tampon** (RAM + toplu SQLite) | RAM hızlı ama çökmede kaybediyor; SQLite güvenli ama `put` maliyeti 500 msg/s'de ≈50 kat | **Yüksek** |
| GÇ2 | SQLite `synchronous=FULL` ve toplu `put` | Güç kaybı dayanıklılığı ölçülmedi (`03 §7`) | Yüksek |
| GÇ3 | Gerçekçi ağ bozulması (gecikme, jitter, paket kaybı, bant genişliği) | Kesinti yalnız tam kopma olarak modellendi | Orta |
| GÇ4 | Gerçek donanım (Raspberry Pi / SD kart) | Tek makine ve SSD: disk yazma maliyeti iyimser | Orta |
| GÇ5 | Tekrar sayısı ve drain süresi istatistiği | 500 msg/s'de drain GA'ları geniş | Düşük (yalnız profil değişikliği) |
| GÇ6 | Önceliklendirme ve tekilleştirme | Kapasite aşımında en eskiyi düşürmek tek politika; çiftler alıcıda tekilleştiriliyor | Düşük |

## 2. GÇ1 — Hibrit Tampon (ana gelecek çalışma)

**Fikir:** Sensör mesajları önce RAM'deki küçük bir yazma tamponuna eklenir (≈25 µs). Arka plandaki bir *flush* thread'i her **N mesajda** veya **T ms'de** bir, birikenleri **tek bir SQLite işlemiyle** diske yazar. Gönderici her zaman SQLite'tan okur (sakla-ilet sırası korunur).

```
sensör ──put──► RAM yazma tamponu ──(N mesaj / T ms)──► SQLite (tek transaction) ──peek/ack──► uplink
```

**Araştırma sorusu:** Hibrit tampon, çökme kaybını en fazla bir flush penceresiyle (≤ N mesaj ya da ≤ T ms × hız) sınırlarken `put` gecikmesini RAM düzeyine indirebilir mi?

**Hipotezler**
- HG1: `put` p50 ≈ RAM (≤ 50 µs), p99 ≤ 200 µs (500 msg/s).
- HG2: Çökme kaybı ≤ min(N, T × hız); N=100, T=200 ms ve 500 msg/s için ≤ 100 mesaj (kesintideki birikimin %0,5'inden az).
- HG3: Drain süresi SQLite ile aynı ya da daha iyi (okuma yolu aynı, yazma çekişmesi daha az).

**Uygulama planı** (mevcut sözleşmelere uygun)
1. `src/edgebuf/buffers/hybrid.py`: `HybridBuffer(Buffer)`. İçinde bir `RamBuffer` (yazma tamponu) ve bir `SqliteBuffer` (kalıcı katman) bulunur. `put` → RAM; flush thread → `executemany` + tek `COMMIT`; `peek`/`ack` → SQLite. `close()` son flush'ı yapar.
2. `make_buffer("hybrid", path, max_messages, flush_n=100, flush_ms=200)`.
3. `gateway.py`: `--strategy hybrid --flush-n --flush-ms` argümanları.
4. Deney profili `future_hybrid`: stratejiler `ram, sqlite, hybrid`; hız 200, 500, 1000; kesinti 30, 60; senaryolar `outage, crash`; `flush_n` ∈ {10, 100, 1000}; 3 tekrar.
5. Yeni metrik: `crash_loss_window` (kayıp mesajların t_gen aralığı), flush başına yazma süresi.
6. `tests/test_buffers.py`'ye hibrit testleri: FIFO, kalıcılık (flush sonrası yeniden açma), flush öncesi çökmede kaybın ≤ N olduğu.

**Beklenen katkı:** Literatürdeki "dayanıklılık ↔ performans" ödünleşimi için ayarlanabilir bir ara nokta ve bu noktanın deneysel karakterizasyonu (N–kayıp–gecikme eğrisi).

## 3. GÇ2 — SQLite Dayanıklılık Ayarları
- `sqlite_sync ∈ {OFF, NORMAL, FULL}` × toplu `put` (`executemany`, batch 1/10/100).
- Güç kaybı simülasyonu süreç öldürmeyle yapılamaz. Bu yüzden ya sanal makine (VM) anlık durdurma ya da gerçek cihazda güç kesme ile yapılmalı (GÇ4 ile birlikte).

## 4. GÇ3 — Ağ Bozulma Emülasyonu
- `NetEm`'e `delay_ms`, `jitter_ms`, `loss_pct`, `bandwidth_kbps` parametreleri. Proxy her yöndeki parçaları gecikmeli ve kısıtlı iletir. Paket kaybı TCP düzeyinde bağlantı sıfırlamasına çevrilir.
- Senaryo `flaky`: 60 sn boyunca rastgele 1–5 sn'lik kısa kesintiler (yeniden bağlanma maliyetinin baskın olduğu durum).

## 5. GÇ4 — Gerçek Donanım
- Raspberry Pi 4 (SD kart ve USB SSD) üzerinde gateway, ayrı makinede broker ve collector. Aynı `runner` çok makineli çalışacak şekilde `--remote-gateway` (SSH) ile genişletilir.
- Beklenti: SD kartta SQLite `put` maliyeti belirgin artar, hibritin avantajı büyür.

## 6. GÇ5–GÇ6 — İstatistik ve Politikalar
- `full` profilinde 500 msg/s için `repetitions: 10`. Strateji farkları için Mann-Whitney U testi (scipy eklenirse) ya da permütasyon testi (bağımlılıksız).
- Kapasite politikaları: `drop_oldest` (mevcut), `drop_newest`, öncelik etiketli (alarm mesajları korunur). Collector'da kimlik tabanlı tekilleştirme metriği.

## 7. Takvim Önerisi

| Hafta | İş |
|---|---|
| 1 | GÇ1 uygulama + testler |
| 2 | GÇ1 deneyleri (`future_hybrid`, ≈3 saat) + analiz/video güncellemesi |
| 3 | GÇ2 + GÇ3 |
| 4 | GÇ4 (donanım erişimine bağlı), GÇ5 |
