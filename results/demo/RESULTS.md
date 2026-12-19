# Sonuclar (otomatik uretildi)

Toplam kosu sayisi: **4**; kosulan senaryolar: crash, outage; stratejiler: ram, sqlite.

## Toplulastirilmis temel metrikler (ortalama ± %95 GA)

| senaryo | strateji | hiz | kesinti s | n | teslim | kayip | cift | put p50 us | put p99 us | drain s | e2e p95 ms | birikim | RSS+ MB | disk MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| crash | ram | 200 | 20 | 1 | 0.7125 | 2001 | 0 | 27.5 | 89 | 1.03 | 288 | 2027 | 1.39 | - |
| crash | sqlite | 200 | 20 | 1 | 1 | 0 | 0 | 227 | 718 | 1.21 | 479 | 4033 | 1.32 | 4.76 |
| outage | ram | 200 | 20 | 1 | 1 | 0 | 0 | 31 | 92 | 1.05 | 314 | 4117 | 2.65 | - |
| outage | sqlite | 200 | 20 | 1 | 1 | 0 | 0 | 248 | 1.51e+03 | 1.13 | 387 | 4122 | 1.21 | 4.76 |

## Grafikler

![delivery_rate.png](figures/delivery_rate.png)

![drain_vs_rate.png](figures/drain_vs_rate.png)

![put_latency.png](figures/put_latency.png)

![resources_vs_backlog.png](figures/resources_vs_backlog.png)

![e2e_p95.png](figures/e2e_p95.png)

![timeline_crash_ram.png](figures/timeline_crash_ram.png)

![timeline_crash_sqlite.png](figures/timeline_crash_sqlite.png)

![timeline_outage_ram.png](figures/timeline_outage_ram.png)

![timeline_outage_sqlite.png](figures/timeline_outage_sqlite.png)

## Hipotez kontrolu (olculen degerler)

- **H1** (kesintide ikisi ~%100, cokmede SQLite ustun) - ortalama teslim orani: outage/ram: 100%; outage/sqlite: 100%; crash/ram: 71.25%; crash/sqlite: 100%
- **H2** (RAM put daha dusuk) - put p50: ram=29.2 us, sqlite=238 us (sqlite/ram = 8.12); p99: ram=90.5 us, sqlite=1.11e+03 us
- **H3** (drain birikimle dogrusal, SQLite biraz yavas) - outage senaryosu: ram: ort. drain=1.05 sn, korelasyon(backlog, drain)=- (n=1); sqlite: ort. drain=1.13 sn, korelasyon(backlog, drain)=- (n=1)
- **H4** (RAM'de RSS artar, SQLite'ta disk artar) - ram: RSS artisi=2.02 MB, birikim tepesi=3.07e+03, disk tepesi=- MB; sqlite: RSS artisi=1.26 MB, birikim tepesi=4.08e+03, disk tepesi=4.76 MB
- **H5** (kapasite asiminda en eski dusurulur) - capacity senaryosu: veri yok
