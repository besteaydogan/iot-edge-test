# 07 — Sunum Planı

Sunum: https://claude.ai/artifact/Emz5Qdd1FeMSf3ssoWMGjw (10 slayt, konuşmacı notları ve hedef süreler her slaytta)

**Süre:** 15 dk (≈12:30 anlatım + ≈2:30 pay) · **Slayt:** 10 · **Ana mesaj:** "Çökme riski varsa SQLite, yoksa RAM; güvenliğin bedeli yazma hızı."

## Anlatı Yayı

1. **Problem** (senaryoyla açılış) → 2. **İki strateji ve hipotez** → 3. **Nasıl ölçtük** → 4. **Üç ana bulgu** (teslim, çökme anı, yazma maliyeti) → 5. **Diğer bulgular tek slaytta** → 6. **Karar** → 7. **Sınırlılıklar, hibrit tampon, sorular**

## Slayt Akışı

| # | Slayt | Söylenecek tek cümle | Görsel | Süre |
|---|---|---|---|---|
| 1 | Kapak | "Bağlantı koptuğunda veri nerede beklemeli?" | — | 0:20 |
| 2 | Problem | "500 msg/s, 1 dk kesinti, gateway yeniden başladı: RAM'de 18 bin, diskte 30 bin mesaj ulaşır." | Akış şeması | 1:00 |
| 3 | İki strateji + hipotez | "RAM hızlı ama uçucu, SQLite kalıcı ama yavaş; bunu ölçtük." | İki kart + hipotez satırı | 1:15 |
| 4 | Yöntem | "Gerçek MQTT, kontrollü kesinti, kasıtlı çökme, 162 koşu." | Akış şeridi + zaman çizelgesi + matris | 1:30 |
| 5 | Bulgu 1: Teslim | "Çökmede RAM verinin %20–40'ını kaybediyor, SQLite hiçbirini." | Sütun grafiği | 1:30 |
| 6 | Çökmenin anatomisi | "Kayıp tam bu anda oluyor." | `timeline_crash_ram.png` | 1:15 |
| 7 | Bulgu 2: Yazma maliyeti | "Güvenliğin bedeli: yük arttıkça 7 ile 50 kat yavaş yazma." | Tablo | 1:15 |
| 8 | Diğer bulgular | "RAM belleği şişiriyor; iletme ve kapasitede fark küçük." | Üç sayı kartı | 1:15 |
| 9 | Karar | "Seçim riskin türüne bağlı." (yavaşlayın) | Dört kart | 1:45 |
| 10 | Sınırlılıklar, sonraki adım, sorular | "Kesinti varsa ikisi de iş görür; çökme varsa yalnız disk." | Hibrit şema + liste + pano bağlantısı | 1:00 |

Toplam ≈12:05–12:30. Süre aşılırsa önce 8. slaydı tek cümleye indirin.

## Demo Yerleşimi

- Canlı deney çalıştırılmaz (kurulum + 40 sn bekleme 15 dakikada riskli).
- 6. slaytta, zaman kalırsa, **gerçek ekran kaydı** (`results/screenrec/screen_demo.gif`, ≈60 sn). Kalmazsa grafik aynı şeyi anlatır.
- Soru-cevapta **etkileşimli pano** (herkese açılabilir sürüm): https://claude.ai/artifact/VRuUAt93Cv5cVtGXadDU9w

## Sunum Teknikleri

- Her slaytta: başlık cümlesini söyle → grafikte nereye bakılacağını göster → nedenini tek cümleyle açıkla. Grafiği okuma.
- Sayıları yuvarlak söyle (%60, 1,4 ms, 19 MB). İstatistiği bir kez söyle: "3 tekrar, aralıklar dar".
- Ekipseniz: biri 1–4, diğeri 5–10; tek geçiş.
- Bir kez yüksek sesle, süre tutarak prova yapın.

## Tasarım İlkeleri

- Her bulgu slaytının başlığı bulgunun kendisidir ("Çökmede RAM verinin %40'ını kaybediyor"), konu adı değil.
- Slayt başına tek mesaj, en fazla bir grafik. Sayılar `results/full` verisinden alınır.
- Renkler grafiklerle aynı: RAM mavi, SQLite turuncu.
- Konuşmacı notları her slaytta: söylenecek 2–3 cümle.

## Olası Sorular (hazırlık)

| Soru | Kısa yanıt |
|---|---|
| Neden kendi MQTT broker'ınızı yazdınız? | Kurulum ve yönetici yetkisi gerektirmemek için. İki strateji aynı broker'ı kullandığı için karşılaştırma etkilenmez. Mosquitto ile de çalışır. |
| Tek makinede ölçüm gerçekçi mi? | Mutlak gecikmeler daha düşük çıkar, ama göreli karşılaştırma geçerlidir. Gerçek donanım GÇ4'te planlandı. |
| Güç kesintisinde SQLite da veri kaybeder mi? | `synchronous=NORMAL` ayarında son işlemler kaybolabilir. GÇ2'de `FULL` ayarı ölçülecek. |
| Çift mesajlar neden oluştu? | En-az-bir-kez teslim: yeniden bağlanmada onaylanmamış pencere tekrar gönderilir. Alıcı tarafta kimlikle tekilleştirilir. |
| Neden hibrit tampon? | RAM hızını SQLite'ın kalıcılığıyla birleştirmek ve kaybı bir yazma penceresiyle sınırlamak için. |
