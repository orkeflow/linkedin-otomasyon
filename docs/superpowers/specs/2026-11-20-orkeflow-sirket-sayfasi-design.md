# LinkedIn Otomasyonu: Orkeflow şirket sayfası hattı ve Çarşamba tek haber postu

Tarih: 2026-11-20. Önceki kararlar: `PLAN.md`, `PLAN_orkeflow_otomatik.md`.

## Kullanıcı kararları (kesin)

1. Kişisel profil Pzt/Çar/Cum 08:30 onaysız paylaşmaya devam eder. Pazartesi ve Cuma bugünkü
   5 maddelik liste postu (yapı ve görsel aynı). **Çarşamba tek bir önemli AI haberi** derinlemesine
   anlatılır (aşağıda "Çarşamba tek haber postu"). Haber aramasına "yeni çıkan AI araçları"
   eklenir. Kişisel profilde otomasyon konusu olmaz.
2. Orkeflow şirket sayfası aynı günlerde 12:00'de paylaşır. Konu günlere göre:
   - Pazartesi `otomasyon`: bir işletmenin elle yaptığı tekrar eden iş ve otomatiğe bağlanınca
     ne değiştiği. Teknik bilgi, araç adı, uydurma rakam yok.
   - Çarşamba `siparis_asistani`: WhatsApp Sipariş Asistanı toptancının gözünden; hangi derdi
     bitirdiği. Teknik detay yok.
   - Cuma `ipucu`: işletmelere kendi müşterilerini kazanmak için pratik ipucu. Orkeflow yalnız
     sonda anılır.
3. Fiyat yazılmaz. Uydurma müşteri, yorum, vaka, yüzde ya da sonuç rakamı yazılmaz.
4. Her şirket postu `https://orkeflow.com` linkiyle biter.
5. Telegram: şirket postunun önizlemesi üretilince gelir, altında "Paylaşma" düğmesi olur.
   Basılmazsa 12:00'de kendiliğinden paylaşılır.
6. Video üretimi yok.
7. Kullanıcı onayı olmadan şirket sayfasında gerçek paylaşım yapılmaz (aşağıda `SIRKET_MOD`).

## Kök sebep (2026-11-20 doğrulandı)

- Kod yalnız `LINKEDIN_PERSON_URN` adına paylaşıyor; şirket adına paylaşan yol hiç yok.
- Canlı erişim anahtarının izinleri `openid,profile,w_member_social`. Şirket sayfasına yazmak için
  `w_organization_social` gerekir. `organizationAcls` sorgusu 403 ACCESS_DENIED döndü.
- Bu izin yalnız "Community Management API" ürünüyle gelir. LinkedIn kuralı: bu ürün bir geliştirici
  uygulamasındaki tek ürün olmalı. Mevcut uygulamada başka ürünler var, bu yüzden **yeni bir
  uygulama** açılır. Başvuruyu LinkedIn inceler (iş e-postası, doğrulanmış Orkeflow sayfası ve alan
  adı). Development tier: 12 ay, 500 çağrı/gün; sonra Standard tier incelemesi gerekir.
- Kişisel anahtar 2027-01-05'te bitiyor (değişmedi).

## Mimari

Tek Railway çalışanı (`sunucu.py`) iki bağımsız **hat** yürütür. Yeni servis açılmaz.

| | kisisel | sirket |
|---|---|---|
| Üretim | 05:00 | kişisel üretimden hemen sonra |
| Paylaşım | `PAYLASIM_SAATI` 08:30 | `SIRKET_PAYLASIM_SAATI` 12:00 |
| Durum dosyası | `/data/sunucu.json` (değişmez, geçiş yok) | `/data/sirket.json` |
| Geçmiş | `/data/paylasilanlar.json` (değişmez) | `/data/sirket_paylasilanlar.json` |
| Yazar | `LINKEDIN_PERSON_URN` | `LINKEDIN_ORG_URN` |
| Anahtar | `LINKEDIN_ACCESS_TOKEN` | `LINKEDIN_ORG_ACCESS_TOKEN` |
| Üretici | `main.hazirla()` | `sirket.hazirla(gun_turu)` |

- Aşamalar iki hatta da aynı: `bitti > uretim > planli > yayinlaniyor > yayinlandi > bitti`.
  Şirket hattına ek olarak `planli` aşamasında "Paylaşma" basılırsa `bitti` (iptal).
- Hatalar hat başına yakalanır. Şirket hattının hatası kişisel hattı durdurmaz, tersi de.
  Her hat kendi hatasını Telegram'a bir kez bildirir, kendi son güvenli durumunu diskten okur.
- Geç kalma (4 saat), en çok 3 üretim denemesi, belirsiz gönderimin tekrarlanmaması: iki hatta aynı.

### `SIRKET_MOD` (Railway değişkeni)

- `kapali` (varsayılan): şirket hattı hiç çalışmaz.
- `onizleme`: üretir, Telegram'a önizleme gönderir, **asla paylaşmaz**. Önizlemede
  "Deneme modu, paylaşılmayacak" yazar.
- `acik`: tam akış. Yalnız kullanıcı ilk gerçek paylaşıma onay verince açılır.
- `acik` iken `LINKEDIN_ORG_ACCESS_TOKEN` ya da `LINKEDIN_ORG_URN` yoksa sunucu açılışta şirket
  hattını kapatır ve Telegram'a bir kez yazar; kişisel hat çalışmaya devam eder.

## Bileşenler

### `linkedin.py`
`paylas(metin, gorsel, yazar=None, anahtar=None)`: varsayılan kişisel değerler; şirket hattı
org URN ve org anahtarını verir. Görsel yükleme `owner` alanı yazarla aynı olur. Başka değişiklik yok.

### `linkedin_yetki.py --sirket`
`LINKEDIN_ORG_CLIENT_ID/SECRET` ile girer, kapsam `LINKEDIN_ORG_SCOPE` (varsayılan
`w_organization_social rw_organization_admin`; uygulamanın aldığı gerçek kapsam adları onaydan sonra
Auth sekmesinde doğrulanır ve gerekirse bu değişkenle değiştirilir).
`organizationAcls?q=roleAssignee&state=APPROVED` ile ADMINISTRATOR ya da CONTENT_ADMIN rolündeki
sayfaları listeler; Orkeflow sayfasını seçip `LINKEDIN_ORG_URN` ve `LINKEDIN_ORG_ACCESS_TOKEN`
değerlerini `.env`'e yazar. Kişisel giriş (bayraksız) aynen kalır. Anahtar 60 günde bir yenilenir.

### `sirket.py` (yeni)
- `gun_turu(tarih)`: Pzt `otomasyon`, Çar `siparis_asistani`, Cum `ipucu`.
- `konu_sec(tur)`: `prompts/sirket_konular.json` içinden, son 8 haftada şirket geçmişinde
  kullanılmamış ilk konuyu seçer. Hepsi kullanılmışsa en eski kullanılanı seçer. Her türde en az
  10 konu bulunur. Konu: `{"id", "baslik", "aci"}` (aci = anlatılacak dert ve çözüm yönü).
- `hazirla(tur)`: konu seç > post yaz (`prompts/7_sirket_post.md`, bilgi notu
  `prompts/orkeflow_bilgi.md`, son 4 şirket postu) > görsel talimatı
  (`prompts/8_sirket_gorsel.md`) > görsel çiz > amblem bas (`main.amblem_bas`) > kalite kontrolü.
  Kalırsa bir kez baştan üretir. `(klasor, konu, post, gorsel, hatalar)` döner.
- Çıktılar `CIKTI/sirket/<tarih_saat>/` altına (post.txt, gorsel_prompt.txt, gorsel.png, konu.txt).
- `python sirket.py --deneme [--tur otomasyon|siparis_asistani|ipucu]`: üretir, kaydeder,
  Telegram ve LinkedIn'e dokunmaz. Örnekler bununla çıkarılır.
- Ortak yardımcılar (`sohbet`, `gorsel_ciz`, `kaydet`, `log`) `main.py`'dan kullanılır, kopyalanmaz.

### `prompts/orkeflow_bilgi.md` (yeni)
Postların dayanabileceği tek bilgi kaynağı. Orkeflow ne yapar (tekrar eden işleri yapay zeka
destekli otomasyonla bağlar, işletmeye özel kurulum, insan onayı noktaları). WhatsApp Sipariş
Asistanı'nın faydaları sade dille (bayi WhatsApp'tan serbest yazar; ürünleri eşleştirir, emin
olmadığını sorar; stok ve iskontoyla özet; bayi düğmeyle onaylar; olağan dışı miktarda son karar
personelde; toptancıya anında bildirim ve gün sonu özeti; tek sayfalık panel; "geçen seferki"
siparişi anlar). Yasaklar: fiyat, müşteri adı/sayısı, yorum, vaka, yüzde, süre kazancı rakamı,
teknik terim ve araç adı.

### `prompts/7_sirket_post.md` (yeni)
Okur: Türkiye'deki KOBİ sahibi ve yöneticisi, teknik değil. Gün türüne göre yapı:
dert cümlesiyle açılış, kısa sahne, ne değişir (en çok 3 madde, ✔ ile), tek cümle kapanış,
`https://orkeflow.com` ile davet, en çok 3 hashtag. En çok 900 karakter. Uzun tire yok,
"YZ" yok, kalıp heyecan cümleleri yok. Bilgi notunda olmayan özellik, rakam, müşteri yazılmaz.

### `prompts/8_sirket_gorsel.md` (yeni)
Kişisel görselle aynı renkler (#FAF7F2, #1A1A1A, #FF6A00, #3A3A3A), amblem için alt %15 düz
zemin, logo çizilmez, Türkçe karakter kuralı. Farklı düzen: üstte büyük başlık (en çok 6 kelime),
altında soldan sağa ya da yukarıdan aşağı 3 adımlık akış (ikon + en çok 4 kelimelik etiket).

### `prompts/sirket_konular.json` (yeni)
Üç tür için konu listesi. Örnek `otomasyon`: teklif isteklerine aynı gün dönüş, randevu
hatırlatma, fatura/ödeme hatırlatma, gelen e-postaları ayırma, stok azalınca haber, haftalık
rapor, yeni müşteri karşılama mesajı, form başvurularını ekibe dağıtma, yorum isteme, tekrar
sipariş hatırlatma. `siparis_asistani`: dağınık WhatsApp siparişleri, yanlış ürün/eksik kalem,
yoğun saat, "geçen seferki" siparişi, olağan dışı miktar kontrolü, gün sonu özeti, bayinin
stok/iskontoyu beklemeden görmesi, personelin elle girişten kurtulması, mesai dışı sipariş,
sipariş takibi. `ipucu`: ilk 5 dakikada dönüş, teklif sonrası takip, memnun müşteriden yorum,
eski müşteriyi geri çağırma, sık sorulana hazır cevap, Google işletme profili, WhatsApp'ta
hızlı cevap düzeni, referans isteme, kampanyayı doğru zamanda duyurma, müşteri listesini düzenli tutma.

### `sirket.kalite_kontrol(post, gorsel)` (onay yerine)
Boş liste = geçti. Kurallar:
- Boş değil, en çok 900 karakter.
- `https://orkeflow.com` tam bir kez geçiyor.
- Fiyat yok: `\d+\s*(TL|₺|lira)` ya da "fiyat", "ücret", "indirim" geçmiyor.
- Yüzde yok (`%\d` ya da `\d+%`); "müşterimiz", "müşterilerimiz" yok (uydurma müşteri).
- Teknik terim yok: API, webhook, entegrasyon, veritabanı, sunucu, yazılım dili, model adı ve
  araç adları (OpenAI, GPT, ChatGPT, Kapso, Railway, n8n, Zapier, Make, Python, LLM) kelime
  sınırıyla.
- "YZ" yok, uzun tire yok, en çok 3 hashtag.
- Görsel 1024x1024 PNG.
- Metin şirket geçmişinde ya da kişisel geçmişte son 60 günde birebir yok.

## Kişisel hat değişikliği

Arama talimatı (`prompts/1_arastirma.md`), iki kişisel post türü için ortak:
- "What counts" listesine: bu hafta çıkan, profesyonellerin deneyebileceği yeni AI araçları ve
  uygulamaları (resmi duyurusu olan).
- "What never counts" listesine: iş süreci otomasyonu, otomasyon platformları (Zapier, n8n, Make)
  ve otomasyon ajansı içerikleri.
Liste postunun yazarı, görseli ve kişisel durum dosyası değişmez.

### Çarşamba tek haber postu

- `main.hazirla(tur)`: `tur` = `"tek"` Çarşamba, diğer günler `"liste"`. Sunucu türü
  `paylasim` tarihinin haftanın gününden belirler. `main.py --deneme --tek` yerelde tek haber üretir.
- Haber araması aynı (`haberleri_bul`, tekrar ayıklama dahil). Böylece önceki postlarda geçen
  haber seçilmez; Çarşamba anlatılan haber de geçmişe yazıldığı için Cuma listesinde tekrar çıkmaz.
- Yazar talimatı `prompts/2b_tek_haber.md` (yeni): listeden en önemli tek gelişmeyi seçer.
  Yapı: tek satırlık çarpıcı giriş, ne oldu (2-3 kısa cümle), Türkiye'deki profesyonel için ne
  anlama geliyor (2-3 kısa cümle), okurun deneyebileceği/dikkat edeceği tek şey, okura soru,
  en çok 3 hashtag. En çok 900 karakter. Özette olmayan bilgi yok, "YZ" yok, uzun tire yok.
- Görsel talimatı `prompts/3b_tek_haber_gorsel.md` (yeni): aynı renkler ve alt %15 düz şerit.
  Düzen: üstte küçük etiket "Haftanın Öne Çıkan AI Gelişmesi", altında büyük başlık (haberin adı,
  en çok 7 kelime), altında 3 kısa önemli nokta kutusu (her biri en çok 4 kelime, turuncu ikonlu).
- `kalite_kontrol(post, gorsel, tur)`: `"tek"` için numaralı madde ve giriş sayısı kuralları
  uygulanmaz, sınır 900 karakter; diğer kurallar (YZ, uzun tire, hashtag, görsel, tekrar) aynı.
  `"liste"` davranışı birebir aynı kalır.

## Telegram "Paylaşma" düğmesi

- Şirket önizlemesi `sendPhoto` + `inline_keyboard` [["Paylaşma", callback_data=`iptal:<paylasim iso>`]].
- Şirket hattı `planli` iken her döngüde `getUpdates` (timeout 0, offset `sirket.json` içinde)
  okunur. Yalnız `TG_CHAT_ID` sohbetinden gelen ve güncel `paylasim` değeriyle eşleşen düğme
  geçerli. Geçerliyse aşama `bitti`, Telegram'a "İptal edildi, bugün Orkeflow sayfasında paylaşım
  yok" yazılır. Eski düğmeye "Bu önizleme eski" cevabı verilir. Paylaşım başladıysa "Zaten
  paylaşıldı" cevabı verilir. Her düğmeye `answerCallbackQuery` ile cevap verilir.
- Bota başka okuyucu bağlı değil (yerel görev kapalı). `getUpdates` hata verirse (ör. webhook
  çakışması) bu kayda bir kez yazılır, şirket hattı düğmesiz devam eder; paylaşım engellenmez.

## Test (dış servise bağlanmaz)

`test_sunucu.py` genişler; mevcut 7+ test aynen geçmeli. Yeni testler:
- Şirket takvimi: Cuma 05:00 üretim, 12:00 paylaşım; gün türü eşlemesi.
- `onizleme` modunda hiçbir aşamada `linkedin.paylas` çağrılmaz.
- `kapali` modunda şirket hattı üretim yapmaz.
- "Paylaşma" düğmesi `planli` aşamasını `bitti` yapar; yanlış sohbet ve eski düğme yok sayılır.
- Şirket hattı hata verince kişisel hat aynı döngüde çalışmaya devam eder.
- Konu seçimi son 8 haftadakileri atlar, hepsi kullanılmışsa en eskiyi seçer.
- Şirket kalite kontrolü her kuralı ayrı yakalar (link, fiyat, yüzde, teknik terim, uzunluk,
  hashtag, tekrar).
- Kişisel `sunucu.json` eski biçimiyle okunmaya devam eder.
- Kişisel hat Çarşamba `hazirla("tek")`, Pazartesi/Cuma `hazirla("liste")` çağırır.
- `kalite_kontrol(..., "tek")` madde sayısı istemez, 900 sınırını uygular; `"liste"` eski testlerle aynı.

## Uygulama sırası ve kapılar

1. Kod + testler (canlıya dokunmadan). Testler geçer.
2. `python main.py --deneme`, `python main.py --deneme --tek` ve her tür için
   `python sirket.py --deneme --tur ...`: kişisel 2 (liste + tek haber), şirket 3 örnek. Kullanıcıya gösterilir. **Kapı: kullanıcı onayı / düzeltme.**
3. Kullanıcıya LinkedIn başvuru adımları verilir (yeni uygulama, sayfa doğrulama, Community
   Management API isteği, yönlendirme adresi). LinkedIn incelemesi beklenir.
4. **Kapı: canlıya alma onayı.** Railway'e `SIRKET_MOD=kapali` ile gönderilir (kişisel arama
   değişikliği canlıya girer). Pzt/Çar/Cum 05:00-08:35 arasında gönderilmez.
5. İzin gelince `linkedin_yetki.py --sirket`, `organizationAcls` okuma testi, Railway
   değişkenleri, `SIRKET_MOD=onizleme`.
6. **Kapı: ilk gerçek şirket paylaşımı onayı.** Sonra `SIRKET_MOD=acik`.
7. README, hafıza notu güncellenir; değişiklik raporu verilir.

## Riskler

- LinkedIn başvuruyu reddedebilir ya da geciktirebilir. Bu sürede şirket hattı `kapali` kalır,
  kişisel hat etkilenmez.
- Development tier 12 ay; uzatmak için Standard tier incelemesi (ekran kaydı) gerekir.
- Şirket anahtarı 60 gün; bitince hata Telegram'a düşer, `linkedin_yetki.py --sirket` yeniden koşulur.
- Onaysız şirket postu yanlış iddia içerebilir. Bilgi notu + kalite kontrolü + "Paylaşma" düğmesi
  bunu azaltır, sıfırlamaz.

## Ek: Şirket sayfası iptal, müşteri içeriği kişisel profile (2026-11-20, kullanıcı kararı)

LinkedIn Community Management API başvurusu yapıldı ama kullanıcı şirket sayfası işini iptal etti.
Müşteri içeriği hattı kişisel profile paylaşır. Kullanıcının onayladığı takvim, hepsi 08:30:
Pzt AI listesi, Sal Sipariş Asistanı, Çar tek AI haberi, Per yeni blog yazısının tanıtımı (yoksa
otomasyon/ipucu sırayla), Cum AI listesi. Müşteri içeriği kullanıcının ağzından (birinci tekil).
Blog akışı: https://orkeflow.com/blog/rss.xml (blog oturumu yayınlar; guid = yazı URL'si,
description = tek cümle özet; yalnız yayınlanmış yazılar). Son 14 günden eski yazı tanıtılmaz,
tanıtılan yazı `blog:<guid>` konusuyla geçmişe yazılır. Blog tanıtımında tek link yazının
kendisidir. `hatlari_kur` artık şirket yetkisi istemez.
