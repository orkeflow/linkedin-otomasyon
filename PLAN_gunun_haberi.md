# LinkedIn Otomasyonu: günün tek AI haberi + habere özgün görsel (Orkeflow tasarımı yok)

Tarih: 2026-11-29. Önceki plan `PLAN_paylasim_saatleri.md`; bu dosya postun içeriğini ve görselini
değiştirir. Takvim, saat seçimi ve kalite kapısı aynen kalır.

## Kullanıcı kararı (2026-11-29)

"O günkü yapay zeka haberi ve ona özgün bir görsel oluşturulacak. Orkeflow'un tasarımını kullanma."

## Bu karardan çıkardıklarım (kullanıcı onayı bekliyor, canlıya almadan önce sorulur)

1. **Liste yerine tek haber.** Post "bu hafta 3 gelişme" değil, günün en önemli tek AI haberi.
2. **Günler aynı:** Pazartesi ve Perşembe. 08:00 hazırlık, 11:00 / 13:00 / 15:30 saat seçimi, 10
   üzerinden kalite skoru (7 altı paylaşılmaz), onaysız paylaşım aynen kalır.
3. **"O günkü" = dün ve bugün yayımlanan haber.** Hazırlık 08:00'de olduğu için ABD duyuruları
   Türkiye'de bir önceki akşama düşer. Bu aralıkta haber yoksa son 3 güne genişler (Pazartesi için
   Cuma dahil). Yine yoksa o gün paylaşım olmaz, Telegram bilgi verir.
4. **Görselde Orkeflow'dan hiçbir şey yok:** logo yok, krem zemin + turuncu dalga yok, bilgi kartı
   şablonu yok.
5. **Görselde yazı yok.** Görsel haberi sahneyle anlatır; yazı postun kendisinde. (Türkçe yazım
   hatası riski de kalkar.)
6. Eski liste postu ve bilgi kartı tasarımı silinmez; yalnız takvimden çıkar (`--deneme --liste`).

## Uygulama sırasında değişenler (2026-11-29, denemelerden)

- **Pazartesi doğrudan son 3 güne bakar.** Hafta sonu duyuru çıkmıyor; dün + bugün penceresi
  Pazartesi sabahı zayıf haber seçtiriyordu. Perşembe dün + bugün, yoksa son 3 gün.
- **Hedef 2 haber** (3 değil): Perplexity 2 haber bulduysa yedek aramaya gidilmez. Yedek arama
  derleme sitelerinden doğrulanamayan madde getiriyordu.
- **Derleme sayfası süzgeci:** aynı sayfayı kaynak gösteren birden çok madde ve son parçası yalnız
  tarih olan adresler haber sayılmaz (`son_haftaya_suz`, `kaynak_haber_mi`). Liste postunu da kapsar.
- **Paragraf denetimi:** tek haber postu en az 4 paragraf olmalı; ilk denemede yazar tek blok yazdı.
- **Ülke kuralı:** haber yalnız belirli ülkelerde geçerliyse post bunu söyler, Türkiye'de varmış
  gibi anlatmaz.
- **Renk kuralı:** turuncu ana renk olamaz, zemin krem ya da kırık beyaz olamaz; aynı renk ailesinin
  başka tonu da tekrar sayılır. Bir denemede görsel turuncu + krem çıktı ve Orkeflow'u çağrıştırdı.
- Görsel fikrini `MODEL_YAZAR` yazar (`MODEL_KUCUK` değil); fikir bu işin özü.
- Görsel denetimi yalnız post biçim denetiminden geçtiyse çalışır.
- **27 Kasım erişim değişiklikleriyle birleştirildi** (GitHub'da olup bilgisayarda olmayan a3acf77 ve
  7755dee): 2 satırlık somut giriş, 900-1200 karakter, "Benim görüşüm", somut kapanış sorusu, aynı
  girişin 14 günde tekrar edilmemesi, sıkı puanlama ve uzun Telegram önizlemesi aynen duruyor. Tek
  haber postunun yapısı o sürümden alındı; bu plandaki 850 karakterlik 5 paragraf yapısı geçersiz.
  `main.GUN_TURU` iki günü de `tek` yapar.

## Şimdiki durum

- `sunucu.Kisisel.uret` → `main.hazirla("liste")`. `main.uret("tek")` var ama takvimde yok; haftalık
  haberlerden seçiyor ve aynı Orkeflow bilgi kartını çiziyor.
- `haberleri_bul()`: pencere sabit 7 gün, hedef 6 haber, `prompts/1_arastirma.md` ("this week").
  `perplexity_ara(istek, yakinlik="week")`.
- Görsel: `gorsel_ciz` logolu tuvalden `images.edit` ile çizer, `logo_bas` logoyu basar;
  `gorsel_hatasi` boyut + `logo_cakisiyor` denetler. Tasarım `prompts/0_gorsel_stil.md`.
- `sirket.py` (kapalı hat) `main.gorsel_ciz` ve `main.gorsel_hatasi` kullanıyor; davranışı değişmemeli.
- `config.prompt(ad)` dosyayı `*{ad}.md` ile bulur: yeni dosya adı mevcut bir adın sonuyla bitmemeli.

## Yeni akış (Pazartesi ve Perşembe)

```
08:00  haber    dün + bugün (yoksa son 3 gün) AI haberleri; daha önce paylaşılanlar çıkar
       post     tek haber postu > humanizer > sınır > ğ düzeltme
       fikir    art direktör: bu habere özel sahne + tarz + renk (son görsellerden farklı)
       görsel   logosuz, şablonsuz, yazısız çizim (boş tuval yok)
       biçim    uzunluk, YZ, uzun tire, hashtag, tekrar, görsel boyutu
       göz      yeni: görselde yazı / logo / gerçek yüz var mı, haberle ilgili mi
       skor     10 üzerinden; 7 altı kaldı. Kalırsa 1 kez baştan üret; yine kalırsa paylaşma
       saat     aynen
<saat> paylaşım aynen
```

## Değişiklik

### 1. Günün haberleri (`main.py`, yeni `prompts/12_gunun_arama.md`)
- `perplexity_ara` değişmez. `haberleri_bul(gun: int = 7, hedef: int = HEDEF_HABER, istek: str = "arastirma")`:
  pencere `bugun - gun`; Perplexity yakınlığı `gun <= 1` ise `"day"`, değilse `"week"`. Varsayılanlarla
  eski davranış birebir aynı.
- `gunun_haberleri() -> str`: sırayla `haberleri_bul(1, 3, "gunun_arama")`, sonra
  `haberleri_bul(3, 3, "gunun_arama")`. İlki `RuntimeError` verirse kayda "Dün ve bugün haber yok, son
  3 güne bakılıyor" düşer. İkisi de boşsa `RuntimeError("Son 3 günde yeni AI haberi bulunamadı.")`.
- `12_gunun_arama.md`: `1_arastirma.md` ile aynı kurallar ve aynı çıktı biçimi (kod aynı ayrıştırıcıyı
  kullanır). Farklar: pencere `{{BASLANGIC}}` ile `{{TARIH}}` arası; amaç "the single most important AI
  news of the day for small business owners in Turkey"; 3 ile 5 madde, en önemlisi başta; "this week"
  ve "choose 3" ifadeleri yok.

### 2. Tek haber postu (`prompts/2b_tek_haber.md` yeniden yazılır)
- Okur ve üslup `2_post_yazari.md` ile aynı: Türkiye'deki KOBİ sahibi, "siz", günlük Türkçe, aynı
  yasak kalıplar, link yok, en çok 3 hashtag, "YZ" yok, uzun tire yok.
- Seçim: özetten işletme sahibine en çok dokunan TEK haber (öncelik sırası liste postundakiyle aynı).
  Son paylaşılan postlarda geçen olay seçilmez. Özette olmayan bilgi, rakam, ad eklenmez.
- Yapı (en çok 850 karakter; kod sınırı `TEK_SINIR = 900`):
  1. Haberi tek satırda söyleyen giriş: kim, ne yaptı.
  2. Ne oldu: 2 ya da 3 kısa cümle.
  3. İşletme sahibinin gününde ne değişir: kim, hangi iş, ne yapabilir; 2 ya da 3 somut cümle.
  4. Bugün deneyebileceği ya da dikkat edeceği tek şey: 1 cümle.
  5. İşiyle ilgili somut kapanış sorusu, sonra hashtag'ler.
- Numaralı madde ve emoji rakam yok. "Bugün", "dün" ve tarih yazılmaz (haber 1 ile 3 günlük olabilir).

### 3. Görsel fikri (`main.py`, `prompts/3b_tek_haber_gorsel.md` yeniden yazılır)
- `{{GORSEL_STIL}}` kullanılmaz. Yer tutucular: `{{POST}}`, `{{ONCEKI_GORSELLER}}`.
- `gorsel_fikri(post) -> GorselFikri`: `MODEL_KUCUK` ile yapılandırılmış çıktı (pydantic, `Skor`
  kalıbı): `tarz`, `ana_renk`, `fikir` (tek Türkçe cümle), `talimat` (İngilizce, en çok 180 kelime).
  Okunamayan cevap `ValueError`.
- `onceki_gorseller(adet=6) -> str`: `cikti/20*/gorsel_notu.txt` dosyalarının son 6'sı, satır satır;
  yoksa "(yok)". Yeni durum dosyası yok; notlar üretim klasöründe durur, 30 günde silinir.
- Talimat dosyasının içeriği:
  - **Fikir:** haberin somut konusunu bul (hangi araç, kim kullanıyor, hangi iş değişiyor). Görsel o
    işi gösteren tek sahne ya da metafor. Sınama: "Bu görsel başka bir AI haberine de uyar mı?"
    Uyarsa geneldir, değiştir. Tek odak, en çok 3 ana nesne, akışta küçük boyutta anlaşılır.
  - **Yasak klişeler:** insansı robot, parlayan beyin, devre kartı, mavi ışıklı ağ, robotla el
    sıkışan insan, havada hologram ekranlar, dişli çark.
  - **Tarz (biri seçilir):** düz editoryal illüstrasyon; yumuşak 3D (kil, oyuncak görünümü); kağıt
    kesme kolaj; izometrik minyatür sahne; stüdyo ışığında gerçekçi nesne fotoğrafı; risograf baskı;
    tek vurgu renkli çizgi çizim; retro afiş. Son iki görselin tarzı ve ana rengi seçilmez.
  - **Renk:** haberin konusundan 3 ya da 4 renk, adlarıyla.
  - **Kesin kurallar (talimatta açıkça yazılır):** hiçbir yazı, harf, rakam, filigran yok (ekran ve
    kağıtlar yazısız, soyut çizgili); hiçbir şirket logosu ya da amblemi yok, Orkeflow dahil; gerçek
    kişi yüzü yok; bilgi kartı düzeni yok (başlık bloğu, etiket, kart ızgarası, numaralı kutu, akış
    şeridi, köşe dalgası); krem zemin + turuncu vurgulu şablon görünümü yok; yatay 3:2, kenarlarda
    nefes payı.

### 4. Çizim (`main.py`)
- `ozgun_ciz(talimat) -> bytes`: `ai.images.generate(model=MODEL_GORSEL, prompt=talimat,
  size="1536x1024", quality="high")`, sonucu PNG baytı. Tuval, `TUVAL_EKI`, `logo_bas` yok.
- `gorsel_ciz`, `tuval`, `logo_bas`, `logo_cakisiyor` dokunulmadan kalır (liste ve kapalı hat).

### 5. Görsel denetimi (`main.py`)
- `gorsel_hatasi(gorsel, logolu: bool = True)`: `logolu=False` ise yalnız biçim ve boyut. Varsayılan
  eski davranış; `sirket.py` etkilenmez.
- Yeni `gorsel_denetle(gorsel, post) -> str | None`: `MODEL_KUCUK`'e görsel + post verilir,
  yapılandırılmış çıktı: `yazi`, `logo`, `gercek_yuz`, `haberle_ilgili` (bool) ve `neden` (tek
  cümle). İlk üçünden biri doğru ya da sonuncusu yanlışsa "Görsel denetimi: <neden>" döner. Okunmayan
  soyut çizgiler yazı sayılmaz. Okunamayan cevap `ValueError`; hata yukarı fırlar (denetlenemeyen
  görsel paylaşılmaz, sunucunun 3 deneme kuralı çalışır).
- `kalite_kontrol(post, gorsel, tur)`: `tur == "liste"` ise bugünkü gibi. `tek` ise
  `gorsel_hatasi(gorsel, logolu=False)`; o geçtiyse `gorsel_denetle`. Hata listeye eklenir, mevcut
  "bir kez baştan üret" döngüsü çalışır.

### 6. Akış (`main.uret`, `main.calis`, `sunucu.py`)
- `uret("tek")`: `gunun_haberleri()` > `tek_haber` postu > `gorsel_fikri` > `ozgun_ciz`. Klasöre ek
  olarak `gorsel_notu.txt` ("<tarz> | <ana_renk> | <fikir>") yazılır; `gorsel_prompt.txt` talimattır.
- Komut satırı: varsayılan `tek`; `--liste` eski liste postunu üretir. Modül açıklaması güncellenir.
- `sunucu.Kisisel.uret` → `main.hazirla("tek")`. Modül ve sınıf açıklamaları: "günün AI haberi".
- `prompts/11_kalite_skoru.md`: "haftanın önemli yapay zeka gelişmeleri" → "günün yapay zeka haberi";
  5. ölçüt tekil ("Seçilen haber gerçekten önemli ve güncel mi"). Ölçek ve eşik aynı.

### 7. Testler (`test_sunucu.py`)
Dış servis yok: arama, yazar, `gorsel_fikri` modeli, `ozgun_ciz`, `gorsel_denetle` sahte.
- `Kisisel.uret` `hazirla("tek")` çağırır.
- `haberleri_bul(1, ...)`: dünden eski madde elenir; Perplexity `"day"` ile çağrılır. Varsayılan
  çağrı eskisi gibi 7 gün ve `"week"`.
- `gunun_haberleri`: 1 gün boş → 3 güne genişler; ikisi de boş → `RuntimeError`.
- `uret("tek")`: `gorsel_ciz` çağrılmaz, `ozgun_ciz` çağrılır; `gorsel_notu.txt` yazılır; talimata
  `onceki_gorseller` çıktısı girer.
- `onceki_gorseller`: 8 nottan son 6'sı sırayla; hiç yoksa "(yok)".
- `kalite_kontrol` tek: logosuz görsel geçer; `gorsel_denetle` hata dönerse listeye girer; yanlış
  boyutta `gorsel_denetle` çağrılmaz. Liste: `gorsel_denetle` hiç çağrılmaz.
- `gorsel_denetle`: yazı var → hata; logo var → hata; ilgisiz → hata; temiz → `None`; okunamayan
  cevap → `ValueError`.
- Mevcut tek haber testleri (`kalite_kontrol(tek, png(), "tek")`) `gorsel_denetle` sahtesiyle geçer.
- Liste ve müşteri içeriği testleri değişmeden geçer.

### 8. Belgeler
- `README.md`: AI hattı "günün tek AI haberi"; görsel bölümü "habere özgün, logosuz, yazısız çizim;
  bilgi kartı tasarımı yalnız eski liste postunda".
- `PLAN_paylasim_saatleri.md` başına: "Post içeriği ve görsel PLAN_gunun_haberi.md ile değişti."

## Maliyet

Post başına: 1 ya da 2 küçük arama (haftalık aramadan kısa), 1 çizim (bugünküyle aynı fiyat), 1 küçük
görsel denetimi (yeni, çok düşük). Toplam bugünküyle aynı düzeyde.

## Canlıya alma

1. Testler geçer. `python main.py --deneme` iki kez (paylaşmaz): iki post, iki görsel, iki skor.
   İkinci görselin tarzı ve ana rengi birinciden farklı olmalı.
2. İki post ve iki görsel kullanıcıya gösterilir; yukarıdaki 6 çıkarım tek tek onaylatılır.
3. Railway kaydında hattın `bitti` olduğu doğrulanır. Paylaşım günü 08:00 ile 15:30 arasında gönderilmez.
4. Kullanıcı onayıyla kod gönderilir (yol `PLAN_paylasim_saatleri.md` ile aynı). Kayıtta "Sunucu
   hazır. Sonraki çalışma: ...T08:00:00+03:00" görülür. Sonra GitHub main.

## Doğrulama

İlk paylaşım gününde: kayıtta "Günün AI haberleri aranıyor", görsel notu ve "Kalite skoru"; Telegram
önizlemesinde tek haber postu ve logosuz, yazısız görsel; seçilen saatte paylaşım.
