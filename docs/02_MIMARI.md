# 02 — Sistem Mimarisi ve Modül Sözleşmeleri

Bu belge, modülleri paralel geliştiren ajanların **tek ortak referansıdır**. Arayüzler burada sabittir; değişiklik gerekirse önce bu belge güncellenir.

## 1. Genel Görünüm

```
 ┌──────────── Gateway süreci (gateway.py) ────────────┐
 │ Sensör thread'leri ──put()──► Buffer (RAM|SQLite)    │          ┌──────────── runner.py ────────────┐
 │                                   │ peek/ack         │          │ kesinti/çökme zaman çizelgesi     │
 │                          Uplink sender (paho, QoS1)──┼──TCP──►  NetEm proxy :18831 ──► Broker :18830 ──► Collector süreci
 │ stats thread → gw_stats.csv, produced.csv            │          │ (down/up kontrolü)                │     (received.csv)
 └──────────────────────────────────────────────────────┘          └───────────────────────────────────┘
```

- **Sensör → Gateway** bağlantısı yerel ve güvenilir kabul edilir (aynı süreçte thread). Kesintili olan **Gateway → Merkez (uplink)** bağlantısıdır.
- **Her zaman sakla-ilet:** Her mesaj önce tampona yazılır, sender thread tampondan okuyup gönderir, PUBACK gelince siler. Böylece çevrimiçi durumda da tampon maliyeti ölçülür ve iki strateji aynı yoldan geçer.
- **Kesinti emülasyonu:** `netem.py` TCP proxy'si `down()` ile tüm bağlantıları koparır ve yenilerini reddeder; `up()` ile tekrar kabul eder. Yönetici yetkisi gerektirmez.
- **Broker:** `broker.py` içindeki minimal MQTT 3.1.1 broker (QoS 0/1). Her iki strateji için aynı broker kullanıldığından karşılaştırmayı etkilemez. İsteğe bağlı olarak Mosquitto kullanılabilir (`--external-broker`).

## 2. Klasör Yapısı

```
config/experiments.json      deney profilleri (quick, full)
src/edgebuf/common.py        ortak sabitler, mesaj şeması, CSV başlıkları  (SABİT)
src/edgebuf/buffers/base.py  Buffer soyut sınıfı                             (SABİT)
src/edgebuf/buffers/ram.py, sqlite_buf.py, __init__.py (make_buffer)
src/edgebuf/broker.py        minimal MQTT broker
src/edgebuf/netem.py         kesinti proxy'si
src/edgebuf/sensors.py       sensör üreticileri
src/edgebuf/gateway.py       gateway süreci (CLI)
src/edgebuf/collector.py     merkezi sunucu/toplayıcı süreci (CLI)
src/edgebuf/runner.py        tek koşu + deney matrisi (CLI)
src/edgebuf/analysis.py      metrik hesaplama, grafikler, RESULTS.md (CLI)
src/edgebuf/video.py         test verisinden sonuç videosu (GIF) + video_manifest.json (CLI)
tests/                       pytest (pytest.ini: pythonpath=src)
results/<profil>/raw/<run_id>/   koşu ham verileri
results/<profil>/summary.csv, summary_agg.csv, figures/*.png, RESULTS.md, video/
```

Bağımlılıklar: Python 3.13, `paho-mqtt 2.x`, `psutil`, `pandas`, `matplotlib`, `pytest` (yalnızca bunlar).

## 3. Modül Sözleşmeleri

### 3.1 `buffers` (İP3)
`base.Buffer` arayüzü (`src/edgebuf/buffers/base.py`):
- `put(msg: dict) -> None` — mesajı sona ekler. Kapasite doluysa en eskisini düşürür, `dropped` artar. Thread-safe.
- `peek(n) -> list[tuple[key, dict]]` — en eski n mesajı **silmeden** döndürür (FIFO).
- `ack(keys) -> None` — teslim edilenleri siler.
- `__len__`, `size_bytes()` (RAM: payload bayt toplamı; SQLite: db+wal dosya boyutu), `close()`.
- `make_buffer(strategy, path, max_messages, **opts)` — `strategy ∈ {"ram","sqlite"}`.
- SQLite: `journal_mode=WAL`, `synchronous` varsayılan `NORMAL` (opsiyon), `check_same_thread=False` + `threading.Lock`; tablo `buf(k INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT)`. Var olan dosya açılırsa içerik korunur (çökme senaryosu bunu ölçer).

### 3.2 `broker.py` (İP2)
- `class Broker(host="127.0.0.1", port=18830)`: `start()` (arka plan thread, dönmeden önce dinlemeye hazır), `stop()`.
- MQTT 3.1.1: CONNECT/CONNACK, PUBLISH QoS0/1 + PUBACK, SUBSCRIBE/SUBACK (`#` ve `+` joker), UNSUBSCRIBE, PINGREQ/PINGRESP, DISCONNECT. Retain/QoS2/oturum kalıcılığı yok. Abonelere QoS = min(pub, sub).
- CLI: `python -m edgebuf.broker --port 18830`.

### 3.3 `netem.py` (İP2)
- `class NetEm(listen_port=18831, target_port=18830, host="127.0.0.1")`: `start()`, `stop()`, `down()`, `up()`, `is_up` property, `events` listesi `[(t, "down"|"up")]`.
- `down()`: mevcut tüm proxy bağlantılarını hemen kapatır; down iken gelen bağlantıları kabul edip hemen kapatır.

### 3.4 `sensors.py` + `gateway.py` (İP3)
- `class SensorFleet(n_sensors, total_rate, on_message, instance, payload_bytes)`: her sensör bir thread; mesajlar `common.make_message(...)` ile oluşturulur. `start()`, `stop()`. Zamanlama sapmayı biriktirmeyen (deadline tabanlı) olmalı.
- `gateway.py` CLI:
  ```
  python -m edgebuf.gateway --strategy ram|sqlite|direct --rate 200 --sensors 10 --payload 200
       --broker-port 18831 --run-dir results/raw/<id> --instance 0 --max-messages 0
       --sqlite-sync NORMAL --duration <sn, üretim süresi> --drain-timeout 120
  ```
  Davranış: buffer oluştur (`<run-dir>/buffer.db` SQLite için) → paho istemcisi (client_id `gw-<instance>`, `clean_session=True`, kendi `reconnect_delay_set(0.2, 1)`) → sensörleri başlat → `duration` sonra sensörleri durdur → tampon boşalana veya `drain-timeout` dolana kadar bekle → çık (kod 0).
  - Sender thread: yalnız `is_connected()` iken `peek(max_inflight=100)` → her mesaja `t_send` ekleyip QoS1 publish → PUBACK'leri (on_publish mid) bekle (timeout 5 sn) → onaylananları `ack`. Bağlantı koparsa onaylanmamışlar tamponda kalır ve yeniden gönderilir (en-az-bir-kez; collector çiftleri sayar). Paho'nun kendi kuyruğu kullanılmaz (bağlı değilken publish yok).
  - `produced.csv` (her satır anında flush): `PRODUCED_COLS`.
  - `gw_stats.csv` her 0.5 sn: `GW_STATS_COLS` (psutil ile kendi RSS'i).
  - `SIGTERM/kill` ile ölmesi normaldir (crash senaryosu).
  - `direct` (baseline): tampon ve sender thread'i yok. Sensör callback'i bağlıyken mesaja `t_send` ekleyip doğrudan QoS1 publish eder; bağlı değilken mesajı düşürür (`dropped`). Paho kuyruğu yine kullanılmaz. `put_us` gönderilen mesajda publish çağrısının süresi, düşen mesajda boştur. `buf_len`/`buf_bytes` hep 0. Üretim bitince yoldaki PUBACK'ler en çok 5 sn beklenir.

### 3.5 `collector.py` (İP4)
- CLI: `python -m edgebuf.collector --broker-port 18830 --out results/raw/<id>/received.csv`
- `iot/#` aboneliği QoS1; her mesaj için `RECEIVED_COLS` satırı yazar (flush ≤ 0.5 sn). Doğrudan broker'a bağlanır (proxy'den geçmez). `stop` dosyası (`<out>.stop`) oluşunca veya SIGTERM'de kapanır.

### 3.6 `runner.py` (İP4)
- `python -m edgebuf.runner --profile quick [--only-strategy ram] [--reps N]`
- Her koşu: run_id = `{scenario}_{strategy}_r{rate}_o{outage}_rep{k}` → broker + netem (runner sürecinde thread), collector + gateway (subprocess) → zaman çizelgesi (`01 §4`) → `meta.json` (`META_KEYS`) yazar.
- crash: `t_down + D/2`'de gateway `kill()`, hemen `--instance 1` ile aynı run-dir ve tamponla yeniden başlatılır (kalan süre ile).
- capacity: `--max-messages = capacity_ratio × (rate × outage)`. `direct` stratejisi bu senaryoda atlanır.
- Yalnız bir strateji eklemek için mevcut `raw` klasörüne yazılır, ör. `--profile full --only-strategy direct`; analiz klasördeki tüm koşuları birlikte işler.

### 3.7 `analysis.py` (İP4)
- `python -m edgebuf.analysis [--raw results/raw] [--out results]`
- Her koşu için §6 metrikleri → `results/summary.csv`; gruplanmış ortalama±std → `results/summary_agg.csv`; grafikler `results/figures/`; tablolar + grafik bağlantıları `results/RESULTS.md`.

## 4. Mesaj Şeması (JSON, topic `iot/<sensor_id>`)

```json
{"id": "s03-0-000123", "sensor": "s03", "inst": 0, "seq": 123,
 "t_gen": 1765880000.123456, "t_send": 1765880001.5, "val": 23.41, "pad": "xxxx…"}
```
`t_send` gönderim anında eklenir. Saatler aynı makinede `time.time()`.

## 5. CSV Dosyaları (başlıklar `common.py`'de)

| Dosya | Sütunlar |
|---|---|
| produced.csv | `id, sensor, inst, seq, t_gen, put_us` |
| received.csv | `id, t_gen, t_send, t_recv` |
| gw_stats.csv | `t, inst, rss_bytes, buf_len, buf_bytes, dropped, connected, sent_total, acked_total` |
| meta.json | run_id, scenario, strategy, rate, outage_s, rep, sensors, payload, max_messages, t_start, t_down, t_up, t_kill, t_restart, t_prod_end, t_end |

## 6. Metrik Tanımları

| Metrik | Tanım |
|---|---|
| delivery_rate | benzersiz alınan id ∩ üretilen id / üretilen |
| lost | üretilen − benzersiz alınan |
| duplicates | received satır sayısı − benzersiz id |
| put_us p50/p95/p99 | produced.csv `put_us` |
| residence_s mean/p95 | `t_send − t_gen` (tampondaki bekleme) — tüm mesajlar ve yalnız kesinti sırasında üretilenler |
| e2e_ms p50/p95/p99 | `t_recv − t_gen` — kesinti dışı mesajlar |
| drain_s | `t_gen < t_up` olan mesajların son `t_recv`'i − `t_up` |
| backlog_peak | gw_stats `buf_len` max |
| rss_peak_mb, rss_delta_mb | RSS max ve (max − warmup ortalaması) |
| disk_peak_mb | SQLite için `buf_bytes` max |
| achieved_rate | üretilen / üretim süresi |
| outage_frac | (`t_up` − `t_down`) / (`t_prod_end` − `t_start`); direct için beklenen teslim ≈ 1 − outage_frac |

**Ölçüm notu:** Gateway mesajı önce tampona yazar, sonra `produced.csv`'ye kaydeder. Çökme anı bu iki adımın arasına denk gelirse, SQLite'ta korunmuş ama `produced.csv`'de olmayan 1 mesaj görülebilir (`received_unique` > `produced`). Teslim oranı kesişim üzerinden hesaplandığı için sonuç etkilenmez.
