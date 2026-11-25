> Takvim, saat ve kalite kapısı `PLAN_paylasim_saatleri.md` ile değişti.

# LinkedIn Otomasyonu: Orkeflow tasarımı + tam otomatik paylaşım

Tarih: 2026-11-12. Önceki taşıma planı `PLAN.md` içinde, bu dosya onun üstüne gelen değişikliktir.

## Kullanıcı kararları (kesin)

1. **Onay yok.** Post hazırlanır ve kendiliğinden paylaşılır. Telegram yalnız bilgi verir.
2. **Saat otomatik.** Pazartesi, Çarşamba, Cuma 05:00'te hazırlanır, aynı gün 08:30'da
   (Europe/Istanbul) paylaşılır. 08:30, Türkiye'de LinkedIn'in en çok okunduğu sabah dilimi.
3. **Tasarım.** Bugünkü görsel düzeni kalır (üstte başlık, altta ikonlu 5 satır). Renkler
   Orkeflow'a geçer, köşeye gerçek Orkeflow amblemi konur.

## Şimdiki durum

- Railway üzerinde tek çalışan (`sunucu.py`), Pzt/Çar/Cum 05:00 üretir, Telegram'dan butonlu
  onay bekler (24 saat), en çok 3 revize turu, onayla LinkedIn'e atar.
- Görsel: krem zemin, lacivert yazı, yeşil ikon. Logo yok.
- Durum `/data/sunucu.json` içinde atomik saklanıyor. Belirsiz gönderim tekrarlanmıyor.

## Yeni akış

```
05:00  uretim     haber ara > post yaz > görsel talimatı > görsel çiz > amblemi bas
       kontrol    otomatik kalite kontrolü (aşağıda). Kalmazsa 1 kez yeniden üret.
       planli     "paylasim" = bugün 08:30 kaydedilir. Telegram: "Hazır, 08:30'da paylaşılacak" + önizleme
08:30  yayinlaniyor > yayinlandi > bitti   Telegram: "Paylaşıldı ✅" + link
```

- Geç kalma kuralı: sunucu kapalı kaldıysa paylaşım saatinden en çok 4 saat sonrasına kadar
  paylaşır. Daha geçse paylaşmaz, Telegram'a "kaçırıldı" yazar, sonraki güne geçer.
- Üretim 08:30'u geçerse hazır olur olmaz paylaşır (aynı 4 saat sınırıyla).
- Belirsiz LinkedIn gönderimi yine otomatik tekrarlanmaz.
- Eski durum dosyası (`bitti` + `sonraki`) yeni sürümle uyumlu okunur. Bekleyen eski onay
  aşamaları (`hazir`, `bekliyor`, `karar`, `revize`) güvenle `bitti`ye çevrilir.

## Otomatik kalite kontrolü (insan onayının yerine)

Paylaşmadan önce hepsi geçmeli:
- Post en çok 700 karakter (kodda SINIR), boş değil.
- 1️⃣ ile başlayan madde sayısı ile giriş cümlesindeki sayı tutarlı (en az 3 madde).
- "YZ" ve uzun tire (—) yok. En çok 3 hashtag.
- Görsel var, 1024x1024, amblem basılmış.
- Son 14 günde paylaşılan bir postla birebir aynı değil.
Kalmazsa bir kez baştan üretilir. Yine kalmazsa paylaşılmaz, Telegram'a sebebiyle yazılır.

## Tasarım kararları

| Konu | Karar | Neden |
|---|---|---|
| Zemin | Sıcak kırık beyaz `#FAF7F2` | Grafit amblem koyu zeminde kaybolur |
| Yazı | Grafit `#1A1A1A` | Orkeflow grafit tonu |
| Vurgu | Turuncu `#FF6A00` (ikonlar, ayırıcı çizgi, satır kenarı) | Orkeflow turuncusu |
| İkincil | Açık grafit `#3A3A3A` ince çerçeveler | 3 renk sınırı korunur |
| Logo | Gerçek amblem PNG'si, sağ alt köşe, 96 px, 32 px kenar boşluğu | Görsel modeli logoyu doğru çizemez; sonradan yapıştırılır |
| Logo alanı | Görsel talimatı alt şeridin sağ köşesini boş bırakır | Amblem yazının üstüne binmez |
| Araç | Pillow (sabit sürüm) | Şeffaf PNG'yi bindirmek için |

Logo kaynağı: `Projeler/Orkeflow_Web_Sitesi/Emblema Triádico Laranja e Grafite.png`.
Proje içine `marka/orkeflow-amblem.png` olarak kopyalanır ki sunucuya gitsin.
Eski camgöbeği halka logo kullanılmaz.

## Değişecek dosyalar

- `prompts/3_gorsel_prompt.md`: Orkeflow renkleri, logo için boş köşe, "logo çizme" kuralı.
- `prompts/6_gorsel_revize.md` ve `prompts/4_siniflandirici.md`: onay kalkınca kullanılmaz, silinir.
- `main.py`: `amblem_bas()`, `kalite_kontrol()`. Onay döngüsü ve sınıflandırıcı çıkar.
  Yerel çalıştırma: `--deneme` paylaşmaz; düz çalıştırma direkt paylaşır.
- `sunucu.py`: yeni aşamalar (`uretim > planli > yayinlaniyor > yayinlandi > bitti`), 08:30 bekleme,
  4 saat geç kalma sınırı, eski durumdan geçiş.
- `telegram_onay.py`: yalnız bilgi ve önizleme gönderimi kalır (butonlar, cevap okuma çıkar).
- `config.py`: `PAYLASIM_SAATI` (varsayılan 08:30), `URETIM_SAATI` (05:00), `GEC_KALMA_SAAT` (4).
- `test_sunucu.py`: onay testleri yerine zamanlama, geç kalma, kalite kontrolü, amblem testleri.
- `Dockerfile`, `.dockerignore`, `requirements.txt`: `marka/` klasörü ve Pillow.
- `README.md`, `PLAN.md` başı: yeni akış.

## Canlıya alma

Kullanıcı onayı ile Railway'e gönderilir. Bugün Perşembe; canlıya alınırsa ilk otomatik
paylaşım Cuma 2026-11-13 08:30 olur. Ondan önce bir deneme üretimi yapılıp görsel kullanıcıya
gösterilir.

## Riskler

- İnsan onayı yok: yanlış haber çıkarsa ancak paylaşımdan sonra fark edilir. Kalite kontrolü
  biçimi yakalar, içeriği yakalamaz.
- LinkedIn anahtarı ~2027-01-05'te biter; bitince paylaşım durur, hata Telegram'a düşer.
