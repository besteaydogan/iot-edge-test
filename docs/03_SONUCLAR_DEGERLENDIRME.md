# 03 — Sonuçların Değerlendirilmesi

> **Veri:** `full` profili, toplam **216 koşu**. Tamponlu stratejiler: 2 strateji × 3 senaryo × 3 hız (50/200/500 msg/s) × 3 kesinti süresi (10/30/60 sn) × **3 tekrar** = 162 koşu (≈ 2,4 saat). Kontrol grubu **direct** (tamponsuz): 2 senaryo (outage, crash; tamponu olmadığı için capacity yok) × 3 × 3 × 3 = 54 koşu (≈ 48 dk), aynı düzenekle sonradan eklendi. Hatalı koşu yok.
> Ham ve özet veriler: `results/full/summary.csv`, `results/full/summary_agg.csv` (ortalama, std, %95 GA). Otomatik rapor ve grafikler: `results/full/RESULTS.md`, `results/full/figures/`. Doğrulama koşuları ayrıca `results/quick` (12 koşu) ve `results/demo` (4 koşu, video) klasörlerinde.
> Gerçekleşen üretim hızı tüm koşularda hedefin ±%1'i içinde kaldı (ör. 500 → 499,6–504,5 msg/s).

## 1. Teslim Başarı Oranı (ortalama, n=3; GA ≤ ±0,2 puan)

| Senaryo | Kesinti | RAM | SQLite | Direct (tampon yok) |
|---|---|---|---|---|
| outage (yalnız ağ) | 10 / 30 / 60 sn | %100 / %100 / %100 | %100 / %100 / %100 | %57,5 / %31,3 / %19,5 |
| crash (kesinti + çökme) | 10 / 30 / 60 sn | **%79,8 / %66,5 / %59,9** | **%100 / %100 / %100** | %57,4 / %31,4 / %19,9 |
| capacity (kapasite = birikimin %50'si) | 10 / 30 / 60 sn | %77,5 / %65,0 / %59,4 | %77,5 / %64,6 / %59,4 | — (koşulmadı) |

Oranlar üretim hızından bağımsız (3 hızda aynı). Çökmede RAM'in kaybı tam olarak *hız × kesinti / 2* kadar. Örneğin 500 msg/s ve 60 sn kesintide 15 002 mesaj kayboldu: çökme anına kadar tamponda biriken her şey.

### 1.1 Kontrol grubu: tamponlama ne kazandırıyor?

Direct'te kesinti boyunca üretilen her mesaj kayboluyor. Teslim oranı yalnızca kesinti payına bağlı: üretim süresi 15 + kesinti sn olduğu için beklenen değer %60 / %33,3 / %20. Ölçülen değerler bunun 0,5–2,5 puan altında. Aradaki fark, bağlantı döndükten sonra MQTT istemcisinin yeniden bağlanmasını beklerken (0,2–1 sn) düşen mesajlar. Oranlar üretim hızından bağımsız. Çökme direct'e ek kayıp getirmiyor, çünkü zaten tutulan bir şey yok.

| Kayıp mesaj (outage, ort.) | 10 sn | 30 sn | 60 sn |
|---|---|---|---|
| 50 msg/s — direct / RAM, SQLite | 532 / 0 | 1 545 / 0 | 3 019 / 0 |
| 200 msg/s — direct / RAM, SQLite | 2 135 / 0 | 6 194 / 0 | 12 081 / 0 |
| 500 msg/s — direct / RAM, SQLite | 5 293 / 0 | 15 405 / 0 | **30 154 / 0** |

Bu tablo çalışmanın çıkış noktasını sayıyla gösteriyor: 500 msg/s'de 60 sn'lik bir kesinti, tampon yoksa verinin %80'i (≈30 000 mesaj) demek. İki tampon da yalnız ağ kesintisinde bu kaybın tamamını önlüyor. Çökmede RAM bu kazancın bir kısmını geri veriyor (60 sn'de direct %19,9, RAM %59,9, SQLite %100).

**Tamponun bedeli, gecikme:** Kesinti dışında üretilen mesajlarda uçtan uca gecikme p95 değeri direct'te 1–2 ms. Tamponlu stratejilerde ise birikimle birlikte onlarca ms'den birkaç saniyeye çıkıyor (50 msg/s × 10 sn'de ≈7 ms; 500 msg/s × 60 sn'de RAM ≈3,1 sn, SQLite ≈4,5 sn). Bunun nedeni, bağlantı döndükten sonra üretilen yeni verinin FIFO tamponda birikimin arkasında beklemesi. Direct kaybettiği veriyi bu gecikmeyle takas ediyor. Birikim olmayan normal çalışmada da p50 farkı ≈3 ms (direct 0,6–1,1 ms, RAM ≈4 ms). Bu fark sakla-ilet yaklaşımının kendisinden değil, göndericinin tasarımından geliyor: tampon boşken 5 ms bekliyor ve mesajları 100'lük paketlerle gönderip onay bekliyor. En güncel değerin önemli olduğu uygulamalarda bu fark dikkate alınmalı (bkz. `figures/e2e_p95.png`).

**Not:** Direct'te `put_us` değeri bir tampon yazması değil, MQTT publish çağrısının süresi (p50 ≈ 135–620 µs, hızla artıyor). Bu yüzden §2'deki tampon karşılaştırmasına dahil edilmedi.

## 2. Tamponlama Maliyeti: `put` Gecikmesi (µs, outage senaryosu)

| Hız | RAM p50 / p99 | SQLite p50 / p99 | Oran (p50) |
|---|---|---|---|
| 50 msg/s | 24–29 / 77–81 | 187–201 / 551–755 | ≈ 7× |
| 200 msg/s | 22–25 / 63–77 | 435–559 / 1672–2162 | ≈ 20× |
| 500 msg/s | 25–29 / 68–77 | 1311–1451 / 8177–9668 | ≈ 50× |

RAM'in maliyeti hızdan bağımsız ve sabit (~25 µs). SQLite'ın maliyeti ise hızla birlikte süper-doğrusal artıyor. Bunun nedeni, sensör yazmalarıyla göndericinin okuma ve silme işlemlerinin aynı kilit ve WAL dosyası için yarışması. 500 msg/s'de p99 değeri 8–13 ms'ye ulaşıyor, yani sensör başına mesaj aralığı olan 20 ms'nin yarısına yaklaşıyor. Bu hız, bu tasarımda SQLite'ın pratik sınırına yakın.

## 3. Yeniden İletim (Drain) Süresi (sn, outage senaryosu)

| Hız \ Kesinti | 10 sn | 30 sn | 60 sn |
|---|---|---|---|
| 50 — RAM / SQLite | 0,65 / 0,64 | 1,08 / 1,08 | 0,71 / 0,69 |
| 200 — RAM / SQLite | 0,83 / 0,85 | 1,62 / 1,82 | 1,78 / 1,91 |
| 500 — RAM / SQLite | 1,20 / 1,24 | 1,95 / 2,34 | **3,83 / 5,15** |

En büyük birikimde (≈30 000 mesaj) RAM ≈ 7 900 msg/s, SQLite ≈ 5 900 msg/s hızla boşaltıyor. Fark yük arttıkça açılıyor. Düşük birikimde süreyi MQTT yeniden bağlanma gecikmesi (0,2–1 sn) belirliyor ve iki strateji eşit. 50 msg/s satırındaki monoton olmayan değerler (30 sn > 60 sn) bu yeniden bağlanma zamanlamasının etkisi. 500 msg/s'de güven aralıkları geniş (bkz. `figures/drain_vs_rate.png`).

## 4. Kaynak Tüketimi (outage senaryosu)

| Hız × Kesinti (birikim) | RAM ΔRSS | SQLite ΔRSS | SQLite disk |
|---|---|---|---|
| 50 × 60 (≈3 000) | +1,9 MB | +0,8 MB | 4,5 MB |
| 200 × 60 (≈12 000) | +7,5 MB | +2,3 MB | 6,3 MB |
| 500 × 60 (≈30 000) | **+18,9 MB** | **+2,4 MB** | 9,9 MB |

RAM'de bellek birikimle doğrusal artıyor: mesaj başına ≈ 0,63 KB (200 baytlık yük + Python nesne yükü). SQLite'ta RSS neredeyse sabit, büyüyen disk oluyor. WAL ön tahsisi nedeniyle diskte ≈4 MB'lık bir taban maliyet var.

## 5. Hipotezlerin Sınanması

| H | Sonuç | Kanıt |
|---|---|---|
| H1 Teslim | ✅ Desteklendi | Ağ kesintisinde iki strateji de %100. Çökmede RAM %59,9–79,8, SQLite 27/27 koşuda %100. |
| H2 put maliyeti | ✅ Desteklendi, öngörülenden güçlü | 7×'ten 50×'e. SQLite maliyeti hızla birlikte artıyor. |
| H3 Drain | ✅ Büyük birikimde desteklendi | Birikimle artıyor. SQLite 500×60'ta %34 daha yavaş. Küçük birikimde yeniden bağlanma gecikmesi baskın. |
| H4 Kaynak | ✅ Desteklendi | RAM ΔRSS birikimle doğrusal (≈0,63 KB/mesaj). SQLite RSS sabit, disk büyüyor. |
| H5 Kapasite | ✅ Desteklendi | Kayıp iki stratejide aynı (fark ≤ 0,1 puan). Kaybı belirleyen kapasite/birikim oranı. |
| H6 Kontrol grubu | ✅ Desteklendi | Direct teslim oranı %57,5 / %31,3 / %19,5 (10/30/60 sn). Beklenen kesinti payının 0,5–2,5 puan altında, hızdan bağımsız. Tampon bu kaybı ağ kesintisinde sıfıra indiriyor. |

**Çift mesajlar:** En-az-bir-kez semantiği gereği nadir çiftler oluştu. Tamponlu 162 koşunun toplamında 628 çift var (direct'in 54 koşusunda ise 11), bunların 611'i tek bir RAM koşusunda, yeniden bağlanma anında onaylanmamış pencerenin tekrar gönderilmesinden. Collector benzersiz kimlik saydığı için teslim oranını etkilemiyor. Uygulamada alıcı tarafında kimliğe dayalı tekilleştirme gerekir.

## 6. Pratik Çıkarımlar

| Durum | Öneri |
|---|---|
| Güç kesintisi, yeniden başlatma, yazılım çökmesi riski | **SQLite.** Kayıp sıfır. RAM'de kayıp = çökmeye kadar biriken tüm veri. |
| Çok yüksek frekans (≳500 msg/s/gateway), kararlı donanım | **RAM** ya da toplu (batch) SQLite yazımı. Tek tek SQLite `put` p99 değeri ms mertebesine çıkıyor. |
| Uzun kesinti ve kısıtlı bellek (ör. 60 sn × 500 msg/s) | **SQLite.** RAM +19 MB'a karşı SQLite +2,4 MB RSS ve 10 MB disk. |
| Kayıp kabul edilebilir, yalnız en güncel değer önemli (ör. canlı gösterge) | **Direct** yeterli olabilir. Gecikmesi en düşük, ama kesinti süresince üretilen veri tamamen kaybolur (60 sn'de %80). |
| Kapasitesi sınırlı tampon | Kapasiteyi *hız × beklenen en uzun kesinti* ile boyutlandırın. Strateji kaybı değiştirmez. |

**İleri çalışma:** Hibrit tampon (RAM'de toplayıp N mesajda bir tek işlemle SQLite'a yazma) çökme kaybını N mesajla sınırlarken `put` maliyetini RAM düzeyine indirebilir. `synchronous=FULL` ile güç kaybı dayanıklılığı da ölçülebilir.

## 7. Geçerlilik ve Sınırlılıklar

- **Tek makine ve loopback:** Mutlak gecikmeler gerçek ağdan düşük. Göreli karşılaştırma geçerli.
- **Kesinti modeli:** Bağlantı kopması olarak modellendi. Paket kaybı, jitter ve bant genişliği kısıtı modellenmedi.
- **Çökme modeli:** Süreç sonlandırma olarak modellendi. İşletim sistemi düzeyinde güç kaybı değil; `synchronous=NORMAL` güç kaybında son işlemleri kaybedebilir.
- **Tekrar sayısı:** n=3. Teslim oranında GA çok dar (≤0,2 puan). Drain süresinde 500 msg/s'de GA geniş; daha fazla tekrar önerilir.
- **Ölçüm ayrıntısı:** Çökme anı "tampona yazıldı ama `produced.csv`'ye henüz kaydedilmedi" aralığına denk gelirse 1 mesaj fazla alınmış görünebilir (bkz. `02 §6`). Teslim oranını etkilemiyor.
