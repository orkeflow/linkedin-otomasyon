# LinkedIn Otomasyonu: Pzt + Per AI haberleri, saat kararı otomasyonda, 10 üzerinden kalite skoru

Post içeriği ve görsel PLAN_gunun_haberi.md ile değişti (2026-11-29).

Tarih: 2026-11-25. Önceki plan `PLAN_orkeflow_otomatik.md`; bu dosya takvimi, saat seçimini ve
paylaşım kapısını değiştirir.

## Kullanıcı kararları (kesin, 2026-11-25)

1. **Haftada 2 post: Pazartesi ve Perşembe.** İkisi de "en önemli AI haberleri" postu: metin +
   görsel üretilir, paylaşılır (bugünkü Pazartesi liste biçimi, `main.hazirla("liste")`).
2. **Blog tanıtımı iptal. Müşteri içeriği hattı tamamen durur** (Çarşamba blog/ipucu ve Cuma
   Sipariş Asistanı dahil). Kod silinmez; hat `SIRKET_MOD=kapali` ile kapanır.
3. Post paylaşım günü **08:00**'de hazırlanır (Europe/Istanbul).
4. **Saat kararını otomasyon verir.** Adaylar yalnız **11:00, 13:00, 15:30**. Post hazırlandıktan
   sonra o gün için en yüksek etkileşimi alan adayı güncel web araştırmasıyla kendisi seçer.
   Araştırma olmazsa yedek saat **13:00**.
5. **Her posta 10 üzerinden kalite skoru verilir. 7 ve üstü paylaşılır, altı paylaşılmaz.**
6. Paylaşım onaysız, otomatik. Bot kullanıcıya soru sormaz. Telegram yalnız bilgi verir.
7. İlk yoruma link, biçim denetimi, humanizer, logo, görsel tasarımı aynen kalır.

Not: 2026-11-22'de "Salı/Perşembe yok" kararı vardı; 2026-11-25 kararı onu geçersiz kılar.

## Neden araştırmayla saat seçiyor

LinkedIn'de yalnız `w_member_social` (paylaşma) izni var; botun kendi postlarının etkileşimini
okuma izni yok. Karar, haber aramasında zaten kullanılan Perplexity ile yapılan güncel web
araştırmasına dayanır. Yedek saat 13:00: 2026-11-25 elle araştırma (Buffer 2026, 4,8 milyon
post; Sprout Social 2026) Pazartesi için 13:00 ile 14:00'ı, Salı ile Perşembe için öğle ve
öğleden sonrayı gösteriyor. Kaynaklar:
- https://buffer.com/resources/best-time-to-post-on-linkedin/
- https://sproutsocial.com/insights/best-times-to-post-on-linkedin/

## Yeni akış (Pazartesi ve Perşembe)

```
08:00  uretim   haber ara > post yaz > humanizer > görsel > logo
       biçim    mevcut kalite_kontrol (uzunluk, madde, YZ, uzun tire, hashtag, görsel, tekrar)
       skor     yeni: 10 üzerinden kalite skoru. 7 altı = kaldı.
                Biçim ya da skor kalırsa 1 kez baştan üret; yine kalırsa paylaşma, Telegram'a skor + neden.
       saat     yeni: 11:00 / 13:00 / 15:30'dan biri araştırmayla seçilir; olmazsa 13:00
       planli   Telegram önizleme: "<saat>'da paylaşılacak" + "Kalite skoru: 8/10" + "Saat seçimi: <gerekçe>"
<saat> yayinlaniyor > yayinlandi > bitti   Telegram: "Paylaşıldı ✅" + link
```

## Şimdiki durum

- `sunucu.GUNLER = (0,)` (Kisisel, yalnız Pazartesi). `Sirket.gunler = (2, 4)`.
- `hatlari_kur()`: `SIRKET_MOD == "kapali"` ise yalnız `[KISISEL]`. Railway'de `SIRKET_MOD`
  açık değerde tanımlı; kapatmak için Railway değişkeni değişmeli (kullanıcı onayıyla).
- `config.py`: `URETIM_SAATI=05:00`, `PAYLASIM_SAATI=08:30`. Railway'de saat değişkeni yok.
- `main.hazirla(tur)`: `uret` + `kalite_kontrol`; kalırsa bir kez baştan üretir,
  `(klasor, post, gorsel, hatalar)` döner. `sunucu.adim` hatalar doluysa paylaşmadan bitirir ve
  Telegram'a yazar. `uret` içinde exception olursa sunucu üretimi en çok 3 kez dener.
- `main.perplexity_ara(istek)` hazır; `PERPLEXITY_API_KEY` Railway'de tanımlı.
- Canlı `/data/sunucu.json` muhtemelen `{"asama":"bitti","sonraki":"2026-11-30T05:00:00+03:00"}`.
  Mevcut `gecis` yalnız günü takvim dışındaysa yeniden hesaplar; Pazartesi takvimde olduğu için
  Perşembe 26 Kasım atlanırdı. Aşağıdaki geçiş kuralı bunu düzeltir.

## Değişiklik

### 1. Ayarlar (`config.py`, `.env.example`)
- `URETIM_SAATI` → `08:00`; `PAYLASIM_SAATI` → `13:00` (yorum: yedek saat).
- Yeni `ADAY_SAATLER = os.getenv("ADAY_SAATLER", "11:00,13:00,15:30").split(",")`.
- Yeni `KALITE_ESIGI = int(os.getenv("KALITE_ESIGI", "7"))`.
- `SIRKET_MOD` yorumu: hat 2026-11-25'ten beri kapalı.

### 2. Takvim (`sunucu.py`)
- `GUNLER = (0, 3)`: Pazartesi, Perşembe. Modül ve sınıf açıklamaları yeni takvime göre.
- `Sirket` sınıfı ve `sirket.py` dokunulmadan kalır (ileride `SIRKET_MOD` ile açılabilir).

### 3. Kalite skoru (`main.py`, yeni `prompts/11_kalite_skoru.md`)
- `kalite_skoru(post: str, haberler: str) -> tuple[int, str]`: `MODEL_YAZAR` ile yapılandırılmış
  çıktı (JSON şeması: `skor` 1..10 tam sayı, `gerekce` tek Türkçe cümle). Şemaya uymayan cevap
  exception sayılır.
- Puanlama ölçütleri talimatta: (a) ilk satır dikkat çekiyor mu, (b) KOBİ sahibine somut fayda,
  (c) haberlere sadakat, uydurma bilgi yok (haber özeti talimata verilir), (d) sade Türkçe, AI
  kalıbı yok, (e) seçilen haberler gerçekten önemli ve güncel mi, (f) kapanış sorusu doğal mı.
  Kalibrasyon: 10 = örnek gösterilecek post, 7 = paylaşılabilir iyi post, 5 = sıradan ve genel,
  3 ve altı = hatalı ya da yanıltıcı. Puan cömert verilmez.
- `hazirla` içinde: biçim denetimi geçtiyse `kalite_skoru` çağrılır. `skor < KALITE_ESIGI` ise
  hatalar listesine "Kalite skoru <s>/10: <gerekçe>" eklenir ve mevcut "bir kez baştan üret"
  döngüsü çalışır. Kayıt: "Kalite skoru: <s>/10 (<gerekçe>)".
- `hazirla` dönüşüne skor eklenir: `(klasor, post, gorsel, hatalar, skor)`; çağıranlar
  (`sunucu.Kisisel.uret`, `main.calis`) güncellenir. Skor exception verirse yukarı fırlar;
  sunucu mevcut 3 deneme kuralıyla üretimi tekrarlar (skorsuz post asla paylaşılmaz).

### 4. Saat kararı (`main.py`, yeni `prompts/10_saat_sec.md`)
- `en_iyi_saat(gun: date) -> tuple[str, str] | None`: anahtar yoksa çağrı yapmadan `None`.
  Talimatı `{{GUN}}` (Türkçe gün adı) ve `{{ADAYLAR}}` ile doldurup `perplexity_ara`'ya sorar.
  `SAAT: HH:MM` satırı `ADAY_SAATLER` içinde değilse `None`. `GEREKCE:` satırı en çok 160
  karakter. Her exception `None`, kayda yalnız `type(exc).__name__`.
- Talimat: Türkiye'deki KOBİ sahiplerine kişisel profilden B2B paylaşım; o gün için yalnız
  verilen adaylardan seç; son 12 ayın büyük örneklemli çalışmalarına dayan; cevap tam iki satır.

### 5. Akış (`sunucu.adim` "uretim", `Kisisel.onizle`)
- Post hatasız hazırlandıktan sonra, `planli`ya geçmeden önce `main.en_iyi_saat(gun)`; varsa
  `s["paylasim"]` aynı günün seçilen saati, `s["saat_gerekce"]` kaydedilir; yoksa 13:00 kalır.
  `s["skor"]` kaydedilir.
- Önizleme: mevcut başlık + "Kalite skoru: <s>/10" + varsa "Saat seçimi: <gerekçe>".
- Skor kalırsa `bitir` mesajı: "Post kalite kontrolünden geçmedi, paylaşılmadı:" + skor satırı.

### 6. Canlı durum geçişi (`sunucu.gecis()`)
- `asama == "bitti"` ise `sonraki` her açılışta `sonraki(simdi, hat.gunler)` ile yeniden
  hesaplanır; değiştiyse yazılır ve kayda "Takvim güncellendi: <yeni>" düşer. Bu, eski
  "günler değişti" dalının yerine geçer ve hem gün hem saat değişikliğini kapsar.
  `bitti` bekleyen iş olmadığı için güvenlidir. Diğer aşamalara dokunulmaz.

### 7. Testler (`test_sunucu.py`, `test_sirket.py`)
- Dış servis yok: `perplexity_ara`, `kalite_skoru` modeli, `uret`, LinkedIn, Telegram sahte.
- Takvim: Pazartesi `baslat` → `paylasim` T13:00, `sonraki` Perşembe T08:00; Perşembe sonrası
  `sonraki` Pazartesi T08:00. Çarşamba ve Cuma günü üretim yok.
- `gecis`: bitti + `2026-11-30T05:00` ve şimdi Çarşamba 2026-11-25 12:00 → `2026-11-26T08:00`;
  planli değişmez.
- `en_iyi_saat`: "SAAT: 11:00" → ("11:00", gerekçe); "SAAT: 22:00" → None; bozuk → None;
  exception → None; anahtar yok → çağrı yok.
- Akış: karar 11:00 → `paylasim` T11:00, önizlemede "11:00", "Kalite skoru: 8/10", "Saat seçimi:".
  Karar None → T13:00.
- Skor: 8 → paylaşılır; 6 → bir kez baştan üretilir; ikincide 8 → paylaşılır; iki kez 6 →
  paylaşılmaz, Telegram mesajında "6/10" geçer; skor 7 tam sınırda geçer; skor exception →
  üretim hata sayılır, paylaşım olmaz.
- `hatlari_kur`: `SIRKET_MOD=kapali` → yalnız Kisisel.
- Müşteri içeriği hattı testleri `SIRKET_MOD=acik` ile çalışmaya devam eder (kod duruyor).

### 8. Belgeler
- `README.md`: takvim (Pzt + Per, AI haberleri), 08:00 hazırlık, saat kararı, kalite skoru,
  müşteri içeriği hattının kapalı olduğu.
- `PLAN_orkeflow_otomatik.md` başına: "Takvim, saat ve kalite kapısı PLAN_paylasim_saatleri.md
  ile değişti."

## Maliyet

Post başına 1 kısa Perplexity araması (saat) + 1 ya da 2 skor çağrısı. Haftada 2 post; toplam
maliyet bugünküyle aynı düzeyde (müşteri içeriği hattının iki postu kalktı).

## Canlıya alma

1. Testler geçer. Bir kez `python main.py --deneme` (paylaşmaz) ile gerçek üretim + skor + saat
   kararı; post, görsel, skor ve seçilen saat kullanıcıya gösterilir.
2. Railway kayıtlarından iki hattın da `bitti` olduğu doğrulanır.
3. Kullanıcı onayıyla: Railway'de `SIRKET_MOD=kapali` yapılır, sonra kod gönderilir. Otomatik
   izin vermezse kullanıcıya kısa komut: `! railway up -s linkedin-worker -d` (proje klasöründen).
4. Kayıtta yalnız tek hat için "Sunucu hazır. Sonraki çalışma: 2026-11-26T08:00:00+03:00"
   (bugün 2026-11-25 gönderilirse) ve tek çalışan görülür.
5. GitHub `orkeflow/linkedin-otomasyon` main'e gönderilir.

## Doğrulama takvimi

- Perşembe 2026-11-26: 08:00 hazırlık; kayıtta "Kalite skoru" ve "Saat kararı"; önizlemede
  skor + saat + gerekçe; seçilen saatte paylaşım. Cuma 27 Kasım'da paylaşım olmaz.
- Pazartesi 2026-11-30: aynı kontroller.
