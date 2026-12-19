# 07 — Sunum Planı

Sunum: https://claude.ai/artifact/Emz5Qdd1FeMSf3ssoWMGjw (10 slayt, konuşmacı notları ve hedef süreler her slaytta)

**Süre:** 15 dk (≈12:30 anlatım + ≈2:30 pay) · **Slayt:** 10 · **Ana mesaj:** "Çökme riski varsa SQLite, yoksa RAM; güvenliğin bedeli yazma hızı." **Destekleyici mesaj:** "Tampon olmasa kesintide üretilen her şey gider; tamponlama tartışmasız gerekli, soru yalnızca nerede."

## Anlatı Yayı

1. **Problem** (senaryoyla açılış) → 2. **İki strateji, kontrol grubu (direct) ve hipotez** → 3. **Nasıl ölçtük** → 4. **Üç ana bulgu** (teslim, çökme anı, yazma maliyeti) → 5. **Diğer bulgular tek slaytta** → 6. **Karar** → 7. **Sınırlılıklar, hibrit tampon, sorular**

## Slayt Akışı

| # | Slayt | Söylenecek tek cümle | Görsel | Süre |
|---|---|---|---|---|
| 1 | Kapak | "Bağlantı koptuğunda veri nerede beklemeli?" | — | 0:20 |
| 2 | Problem | "500 msg/s, 1 dk kesinti, gateway yeniden başladı: RAM'de 15 bin mesaj kaybolur, diskte hiçbiri; tampon olmasa 30 bin." | Akış şeması | 1:00 |
| 3 | İki strateji + kontrol grubu + hipotez | "RAM hızlı ama uçucu, SQLite kalıcı ama yavaş; ikisini tamponsuz doğrudan iletimle de kıyasladık." | İki kart + altta gri "direct (tampon yok)" şeridi + hipotez satırı | 1:15 |
| 4 | Yöntem | "Gerçek MQTT, kontrollü kesinti, kasıtlı çökme, 216 koşu." | Akış şeridi + zaman çizelgesi + matris | 1:30 |
| 5 | Bulgu 1: Teslim | "Tampon yoksa 60 sn kesintide verinin %80'i gidiyor; tamponla kesintide kayıp sıfır. Çökmede ise RAM %20–40 kaybediyor, SQLite hiçbirini." | Sütun grafiği; direct gri sütun olarak referans | 1:45 |
| 6 | Çökmenin anatomisi | "Kayıp tam bu anda oluyor." | `timeline_crash_ram.png` | 1:15 |
| 7 | Bulgu 2: Yazma maliyeti | "Güvenliğin bedeli: yük arttıkça 7 ile 50 kat yavaş yazma." | Tablo | 1:15 |
| 8 | Diğer bulgular | "RAM belleği şişiriyor; iletme ve kapasitede fark küçük." | Üç sayı kartı | 1:00 |
| 9 | Karar | "Seçim riskin türüne bağlı." (yavaşlayın) | Dört kart | 1:45 |
| 10 | Sınırlılıklar, sonraki adım, sorular | "Kesinti varsa ikisi de iş görür; çökme varsa yalnız disk." | Hibrit şema + liste + pano bağlantısı | 1:00 |

Toplam ≈12:05–12:30. Süre aşılırsa önce 8. slaydı tek cümleye indirin.

## Demo Yerleşimi

- Canlı deney çalıştırılmaz (kurulum + 40 sn bekleme 15 dakikada riskli).
- 6. slaytta, zaman kalırsa, **gerçek ekran kaydı** (`results/screenrec/screen_demo.gif`, ≈60 sn). Kalmazsa grafik aynı şeyi anlatır.
- Soru-cevapta **etkileşimli pano**: yerelde `results/full/dashboard.html` (üretimi README'de). "Tampon olmasaydı" kartı, seçilen hızda 10/30/60 sn kesinti için direct ile RAM/SQLite'ı yan yana ve tamponun kurtardığı mesaj sayısını gösterir; 5. slayttaki soruya canlı yanıt olarak kullanılabilir. (claude.ai'deki yayımlanmış sürüm direct öncesi veriyi gösterir.)

## Sunum Teknikleri

- Her slaytta: başlık cümlesini söyle → grafikte nereye bakılacağını göster → nedenini tek cümleyle açıkla. Grafiği okuma.
- Sayıları yuvarlak söyle (%60, 1,4 ms, 19 MB). İstatistiği bir kez söyle: "3 tekrar, aralıklar dar".
- Ekipseniz: biri 1–4, diğeri 5–10; tek geçiş.
- Bir kez yüksek sesle, süre tutarak prova yapın.

## Tasarım İlkeleri

- Her bulgu slaytının başlığı bulgunun kendisidir ("Çökmede RAM verinin %40'ını kaybediyor"), konu adı değil.
- Slayt başına tek mesaj, en fazla bir grafik. Sayılar `results/full` verisinden alınır.
- Renkler grafiklerle aynı: RAM mavi, SQLite turuncu, direct gri. Direct her zaman referans olarak, geri planda gösterilir; ana karşılaştırma RAM–SQLite.
- Konuşmacı notları her slaytta: söylenecek 2–3 cümle.

## Olası Sorular (hazırlık)

| Soru | Kısa yanıt |
|---|---|
| Neden kendi MQTT broker'ınızı yazdınız? | Kurulum ve yönetici yetkisi gerektirmemek için. İki strateji aynı broker'ı kullandığı için karşılaştırma etkilenmez. Mosquitto ile de çalışır. |
| Tek makinede ölçüm gerçekçi mi? | Mutlak gecikmeler daha düşük çıkar, ama göreli karşılaştırma geçerlidir. Gerçek donanım GÇ4'te planlandı. |
| Güç kesintisinde SQLite da veri kaybeder mi? | `synchronous=NORMAL` ayarında son işlemler kaybolabilir. GÇ2'de `FULL` ayarı ölçülecek. |
| Çift mesajlar neden oluştu? | En-az-bir-kez teslim: yeniden bağlanmada onaylanmamış pencere tekrar gönderilir. Alıcı tarafta kimlikle tekilleştirilir. |
| Neden hibrit tampon? | RAM hızını SQLite'ın kalıcılığıyla birleştirmek ve kaybı bir yazma penceresiyle sınırlamak için. |
| Tamponsuz iletim (direct) neden var? | Kontrol grubu: tamponlamanın kazancını ölçmek için. Kesintide üretilen veri kaybolur; teslim ≈ 1 − kesinti süresi / üretim süresi ve hızdan bağımsız. |
| Direct kapasite senaryosunda neden yok? | Tamponu olmadığı için kapasite sınırı anlamsız; o senaryoda koşulmadı. |
| MQTT istemcisinin kendi kuyruğu direct'te veri saklamaz mı? | Saklayabilir; bu yüzden bağlantı yokken publish çağrılmıyor, mesaj doğrudan düşürülüyor. Böylece direct gerçekten "tampon yok" durumunu temsil ediyor. |
