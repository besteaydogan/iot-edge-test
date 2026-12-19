# Sonuclar (otomatik uretildi)

Toplam kosu sayisi: **12**; kosulan senaryolar: capacity, crash, outage; stratejiler: ram, sqlite.

## Toplulastirilmis temel metrikler (ortalama ± %95 GA)

| senaryo | strateji | hiz | kesinti s | n | teslim | kayip | cift | put p50 us | put p99 us | drain s | e2e p95 ms | birikim | RSS+ MB | disk MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| capacity | ram | 50 | 10 | 1 | 0.6878 | 281 | 0 | 43 | 101 | 0.655 | 253 | 250 | 0.33 | - |
| capacity | ram | 300 | 10 | 1 | 0.6876 | 1687 | 0 | 36 | 79 | 0.745 | 349 | 1500 | 1.16 | - |
| capacity | sqlite | 50 | 10 | 1 | 0.6889 | 280 | 0 | 202 | 748 | 0.635 | 232 | 250 | 0.344 | 4 |
| capacity | sqlite | 300 | 10 | 1 | 0.6912 | 1667 | 0 | 674 | 3.58e+03 | 0.709 | 318 | 1500 | 0.638 | 4.27 |
| crash | ram | 50 | 10 | 1 | 0.7188 | 250 | 0 | 43 | 114 | 0.775 | 379 | 255 | 0.639 | - |
| crash | ram | 300 | 10 | 1 | 0.7186 | 1502 | 0 | 31 | 80 | 0.944 | 549 | 1673 | 1.29 | - |
| crash | sqlite | 50 | 10 | 1 | 1 | 0 | 0 | 256 | 751 | 0.845 | 429 | 529 | 0.593 | 4.05 |
| crash | sqlite | 300 | 10 | 1 | 1 | 0 | 0 | 1.03e+03 | 3.58e+03 | 1.07 | 700 | 3169 | 1.05 | 4.6 |
| outage | ram | 50 | 10 | 1 | 1 | 0 | 0 | 33 | 119 | 0.658 | 252 | 517 | 0.44 | - |
| outage | ram | 300 | 10 | 1 | 1 | 0 | 0 | 39 | 85 | 0.869 | 473 | 3133 | 2.19 | - |
| outage | sqlite | 50 | 10 | 1 | 1 | 0 | 0 | 256 | 718 | 0.673 | 258 | 521 | 0.311 | 4.05 |
| outage | sqlite | 300 | 10 | 1 | 1 | 0 | 0 | 1.04e+03 | 6.25e+03 | 0.899 | 512 | 3128 | 1 | 4.58 |

## Grafikler

![delivery_rate.png](figures/delivery_rate.png)

![drain_vs_rate.png](figures/drain_vs_rate.png)

![put_latency.png](figures/put_latency.png)

![resources_vs_backlog.png](figures/resources_vs_backlog.png)

![e2e_p95.png](figures/e2e_p95.png)

![timeline_capacity_ram.png](figures/timeline_capacity_ram.png)

![timeline_capacity_sqlite.png](figures/timeline_capacity_sqlite.png)

![timeline_crash_ram.png](figures/timeline_crash_ram.png)

![timeline_crash_sqlite.png](figures/timeline_crash_sqlite.png)

![timeline_outage_ram.png](figures/timeline_outage_ram.png)

![timeline_outage_sqlite.png](figures/timeline_outage_sqlite.png)

## Hipotez kontrolu (olculen degerler)

- **H1** (kesintide ikisi ~%100, cokmede SQLite ustun) - ortalama teslim orani: outage/ram: 100%; outage/sqlite: 100%; crash/ram: 71.87%; crash/sqlite: 100%
- **H2** (RAM put daha dusuk) - put p50: ram=37.5 us, sqlite=576 us (sqlite/ram = 15.4); p99: ram=96.4 us, sqlite=2.6e+03 us
- **H3** (drain birikimle dogrusal, SQLite biraz yavas) - outage senaryosu: ram: ort. drain=0.763 sn, korelasyon(backlog, drain)=- (n=2); sqlite: ort. drain=0.786 sn, korelasyon(backlog, drain)=- (n=2)
- **H4** (RAM'de RSS artar, SQLite'ta disk artar) - ram: RSS artisi=1.01 MB, birikim tepesi=1.22e+03, disk tepesi=- MB; sqlite: RSS artisi=0.655 MB, birikim tepesi=1.52e+03, disk tepesi=4.26 MB
- **H5** (kapasite asiminda en eski dusurulur) - capacity senaryosu: ram: teslim orani=68.77%, ort. dusen (dropped)=986, ort. kayip=984; sqlite: teslim orani=69.01%, ort. dusen (dropped)=976, ort. kayip=974
