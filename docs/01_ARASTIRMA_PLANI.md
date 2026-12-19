# 01 — Araştırma Planı

**Başlık:** Kesintili Ağ Bağlantılarında Edge Buffering Stratejilerinin IoT Veri İletim Güvenilirliğine Etkisinin Karşılaştırmalı Analizi

## 1. Konumlandırma

Bu çalışma yeni bir yöntem önermez; literatürde bilinen **store-and-forward** (sakla-ilet) yaklaşımının iki yaygın uygulamasını — **bellek içi (RAM) kuyruk** ve **disk tabanlı (SQLite) kuyruk** — *kontrollü, tekrarlanabilir ve ölçülebilir* bir deney düzeneğinde karşılaştırır. Tamponlamanın kazancını görünür kılmak için bu iki strateji, tamponsuz **doğrudan iletim (direct)** ile bir kontrol grubu (baseline) olarak da karşılaştırılır. Katkı, sistematik deney tasarımı ve açık ölçüm metodolojisidir.

Literatür taramasında kullanılabilecek anahtar kelimeler: *store-and-forward IoT gateway*, *MQTT QoS reliability intermittent connectivity*, *edge buffering persistent queue*, *delay tolerant networking IoT*, *SQLite WAL embedded performance*. Temel referanslar: MQTT v3.1.1 OASIS Standardı (QoS 0/1/2 semantiği), SQLite WAL dokümantasyonu.

## 2. Araştırma Soruları (AS) ve Hipotezler (H)

| # | Araştırma sorusu | Hipotez |
|---|---|---|
| AS1 | Ağ kesintisinde hangi strateji daha yüksek teslim oranı sağlar? | H1: Yalnız ağ kesintisinde ikisi de ~%100; **gateway çökmesinde** SQLite belirgin üstündür. |
| AS2 | Tamponlama işleminin (put) maliyeti nedir? | H2: RAM put gecikmesi SQLite'tan 1–2 kat büyüklük mertebesi düşüktür. |
| AS3 | Bağlantı geri geldiğinde biriken veri ne kadar sürede iletilir (drain time)? | H3: Drain süresi birikmiş mesaj sayısıyla doğrusal artar; SQLite okuma/silme maliyeti nedeniyle biraz daha yavaştır. |
| AS4 | Kaynak tüketimi nasıl değişir? | H4: RAM stratejisinde süreç belleği (RSS) birikimle doğrusal artar; SQLite'ta RSS sabit kalır, disk kullanımı artar. |
| AS5 | Sınırlı kapasitede davranış nasıldır? | H5: Kapasite aşıldığında her iki strateji de en eski veriyi düşürür; kayıp oranı kapasite/birikim oranıyla belirlenir. |
| AS6 | Tamponlama olmasaydı ne kaybedilirdi? | H6: Tamponsuz doğrudan iletimde kesinti boyunca üretilen veri kaybolur; teslim oranı ≈ 1 − kesinti süresi / üretim süresi olur ve üretim hızından bağımsızdır. Tamponlama (RAM/SQLite) bu kaybı ağ kesintisinde sıfıra indirir. |

## 3. Değişkenler

**Bağımsız değişkenler**
- Strateji: `ram`, `sqlite`, `direct` (tamponsuz baseline: mesaj üretildiği anda QoS1 ile gönderilir, bağlantı yoksa düşürülür; tamponu olmadığı için `capacity` senaryosunda koşulmaz)
- Veri üretim hızı (toplam mesaj/sn): ör. 50, 200, 500
- Kesinti süresi (sn): ör. 10, 30, 60
- Senaryo: `outage` (yalnız ağ kesintisi), `crash` (kesinti sırasında gateway çökmesi + yeniden başlama), `capacity` (sınırlı tampon kapasitesi)

**Sabit tutulanlar:** sensör sayısı (10), mesaj boyutu (~200 B), MQTT QoS 1, broker, makine, Python sürümü.

**Bağımlı değişkenler (metrikler)** — tanımlar `02_MIMARI.md §6`'da.
1. Teslim başarı oranı (benzersiz alınan / üretilen), kayıp, çift (duplicate) sayısı
2. Tamponlama gecikmesi: `put` işlem süresi (µs) ve tamponda bekleme süresi (t_send − t_gen)
3. Yeniden iletim (drain) süresi: bağlantı dönüşünden birikmiş son mesajın sunucuya ulaşmasına kadar
4. Bellek: gateway süreç RSS tepe değeri ve artışı; SQLite dosya boyutu
5. Uçtan uca gecikme p50/p95/p99

## 4. Deney Protokolü

Her koşu (run) aynı zaman çizelgesini izler:

```
|-- warmup (çevrimiçi) --|-- KESİNTİ (D sn) --|-- toparlanma (üretim sürer) --|-- drain + cooldown --|
                         t_down               t_up                             üretim durur
crash senaryosu: t_down + D/2 anında gateway süreci zorla öldürülür ve hemen yeniden başlatılır.
```

- Her kombinasyon **R kez tekrarlanır** (full profilde R=3), sonuçlar ortalama ± standart sapma ve %95 GA ile raporlanır.
- Koşular sıralı çalıştırılır; her koşu temiz bir broker, temiz tampon dosyası ve yeni süreçlerle başlar.
- Profiller (`config/experiments.json`): `quick` (doğrulama, ~5 dk) ve `full` (makale sonuçları).

## 5. Geçerlilik Tehditleri (raporda tartışılacak)

- Tek makine: sensör, gateway, broker aynı host'ta → mutlak gecikmeler gerçek ağdan düşük; **göreli** karşılaştırma geçerlidir.
- Kesinti TCP proxy ile simüle edilir (bağlantı koparma + reddetme); paket kaybı/jitter modellenmez.
- Windows zamanlayıcı çözünürlüğü ve arka plan yükü → tekrarlar ve GA ile hafifletilir.
- Python GIL: yüksek hızlarda üretici iş parçacıkları ölçümü etkileyebilir; hedef hız ile gerçekleşen hız raporlanır.

## 6. İş Paketleri ve Çıktılar

| İP | İçerik | Çıktı |
|---|---|---|
| İP1 | Planlama, mimari sözleşmeler | `docs/01`, `docs/02`, `src/edgebuf/common.py`, `buffers/base.py` |
| İP2 | Altyapı: MQTT broker + ağ kesinti emülatörü | `broker.py`, `netem.py` + testler |
| İP3 | Edge gateway: RAM/SQLite tampon, sensörler, uplink | `buffers/*`, `sensors.py`, `gateway.py` + testler |
| İP4 | Ölçüm: collector, deney yürütücü, analiz & grafik | `collector.py`, `runner.py`, `analysis.py` + testler |
| İP5 | Entegrasyon, deneylerin koşulması, görsel kontrol | `results/` |
| İP6 | Bulguların değerlendirilmesi | `docs/03_SONUCLAR_DEGERLENDIRME.md` |
| İP7 | Proje rehberi | `docs/04_PROJE_REHBERI.md` |
