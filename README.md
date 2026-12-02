# LinkedIn Otomasyonu

## Railway çalışanı

2026-11-08 tarihinde `linkedin-otomasyon` / `linkedin-worker` üzerinde canlıya alındı.
Yerel Windows görevi kapalıdır. Yönetim ayarı `.railway/railway.ts` içindedir;
`npm ci` yalnız yönetim SDK'sını kurar. Sunucunun kendisi Python ile çalışır.
Hesap bilgileri bu ayarda yönetilmez; Railway gizli değişkenlerinde korunur.

`sunucu.py` Linux üzerinde tek süreç olarak çalışır. Haftada iki gün (pazartesi, perşembe)
Europe/Istanbul 08:00'de üretir, aynı gün seçilen saatte onaysız paylaşır; ayrıca Railway cron
kurulmaz. Paylaşım saatini bot `ADAY_SAATLER` (11:00, 13:00, 15:30) arasından o günün güncel
araştırmasıyla seçer (Perplexity, `prompts/10_saat_sec.md`); olmazsa `PAYLASIM_SAATI` (13:00).
Saatler `URETIM_SAATI`, `ADAY_SAATLER`, `PAYLASIM_SAATI` ve `GEC_KALMA_SAAT` (varsayılan 4) ile
değişir. Açılışta `bitti` durumundaki ileri tarihli takvim yeni gün ve saate göre yeniden kurulur. İlk açılışta bir sonraki zamanı bekler, hemen içerik üretmez. Kesinti sonrası
paylaşım saatinden 4 saatten fazla geçmişse o günün postu atlanır ve Telegram'a yazılır.
Üretim hatası en çok 3 kez denenir.

- Dockerfile ile Python 3.12; tek kopya, uyku kapalı, yeniden başlatma açık.
- Kalıcı disk `/data` konumuna bağlanır; `CIKTI_DIR=/data`.
- Projeye özel OpenAI, Telegram ve LinkedIn ayarları Railway gizli değişkenlerine
  aktarılır. `.env` ve ortak hesap dosyaları yüklenmez.
- Aşamalar (`uretim > planli > yayinlaniyor > yayinlandi > bitti`) ve paylaşım saati
  atomik olarak saklanır. Sonucu belirsiz LinkedIn gönderimi otomatik tekrarlanmaz;
  kullanıcı profilden kontrol eder.
- Onaylı eski sürümden kalan bekleyen durum ilk açılışta kapatılır.
- Taşırken mevcut `paylasilanlar.json` kalıcı diske aktarılır. Yerel zamanlanmış
  görev ve çalışan yerel kopya sunucu açılmadan önce durdurulur.
- LinkedIn erişim yetkisi süresi dolduğunda yeniden yetkilendirme gerekir.
  Hatalar Telegram'a bildirilir; anahtar içerebilen hata adresleri kayda yazılmaz.

Tek hat çalışır, **kişisel profile** paylaşır. Haftada iki post: Pazartesi ve Perşembe
(2026-11-25 kullanıcı kararı; ayrıntı `PLAN_paylasim_saatleri.md`).
**AI hattı** (okur KOBİ sahibi): Pazartesi günün tek AI haberi; Perşembe (2026-12-02 kararı) haftanın AI
asistanları ve modelleri özeti: Claude, ChatGPT, Copilot, Gemini, Meta AI, Grok, DeepSeek/Qwen/Mistral
yeniliklerinden 3-5 madde, şirket başına bir yenilik, "Benim görüşüm" bölümü (`main.model_haberleri`,
`prompts/15_model_arama.md`, `prompts/14_model_ozeti.md`, `--deneme --model`). İkisinde de habere özgün görsel
(2026-11-29 kullanıcı kararı, ayrıntı `PLAN_gunun_haberi.md`; hangi gün hangi biçim: `main.GUN_TURU`).
Eski haftalık liste postu ve Orkeflow bilgi kartı, `--liste`, kodda duruyor ama takvimde yok.
2026-11-27'den beri: girişi her post farklı ve somut bir sonuçla başlar (aynı giriş 14 gün içinde
tekrar edilemez), postlar 900-1200 karakter ve yazarın kısa görüşünü içerir (uydurma deneyim yasak),
sınır 1300. Telegram önizlemesi uzun postu ayrı mesajla gönderir.
**Müşteri içeriği hattı 2026-11-25'ten beri kapalı** (`SIRKET_MOD=kapali`; blog tanıtımı ve Sipariş
Asistanı durdu). Kod duruyor, açılırsa şöyle çalışır. `sirket.py` (ad ilk tasarımdaki şirket sayfasından kalma): her Cuma
WhatsApp Sipariş Asistanı; Çarşamba orkeflow.com blogunda son 14 günde yayınlanmış ve henüz tanıtılmamış
yazılar varsa (en çok 3, hepsi tek postta) onların tanıtımı (`BLOG_RSS`, varsayılan https://orkeflow.com/blog/rss.xml,
`prompts/9_blog_tanitim.md`), yoksa sırayla otomasyon ya da müşteri kazanma ipucu. Yazı kullanıcının
ağzından. Konular `prompts/sirket_konular.json` içinden en uzun süredir kullanılmayan seçilir; tek
bilgi kaynağı `prompts/orkeflow_bilgi.md`. Fiyat, yüzde, uydurma müşteri, teknik terim kalite
kontrolünde yakalanır. Postta link olmaz: LinkedIn linkli postu daha az kişiye gösterir. Paylaşımdan sonra
link ilk yoruma yazılır (`linkedin.yorum_yaz`; blog için "Yazının tamamı: <link>", diğerleri
"Ayrıntılar: https://orkeflow.com"). Yorum bir kez denenir; olmazsa post bozulmaz, Telegram linki elle
eklemeyi söyler. Önizleme Telegram'a "Paylaşma" düğmesiyle gelir; önizleme
gitmeden paylaşılmaz, iptal için en az 30 dakika kalır. `SIRKET_MOD`: `kapali` (varsayılan),
`onizleme` (üretir, paylaşmaz), `acik` (paylaşır). Durum `/data/sirket.json`, geçmiş
`/data/sirket_paylasilanlar.json`. Bir hattın hatası ötekini durdurmaz.
Deneme: `python main.py --deneme [--liste]`, `python sirket.py --deneme --tur siparis_asistani|otomasyon|ipucu|blog`.

Kontrol: `python -m unittest test_sunucu test_sirket -v`. Bu testler dış hizmetlere bağlanmaz.
Gerçek Telegram teslimatı ve sunucunun yeniden başlatılması ayrıca doğrulanmalıdır.

Pazartesi ve Perşembe 08:00'de dün ve bugün yayımlanan AI haberlerini web'de arar (Pazartesi son 3
gün, çünkü hafta sonu duyuru çıkmaz; haber yoksa son 3 güne genişler, yine yoksa o gün paylaşım
olmaz; `main.gunun_haberleri`, `prompts/12_gunun_arama.md`). Aynı sayfayı kaynak gösteren maddeler ve
gün derleme sayfaları haber sayılmaz. İşletme sahibine en çok dokunan TEK haberi anlatan postu yazar
(`prompts/2b_tek_haber.md`: 2 satırlık somut giriş, ne oldu, işletme için anlamı, yazarın görüşü,
tek adım, kapanış sorusu; 900-1200 karakter) ve o habere özgün yatay 1536x1024
bir görsel çizer. Görselde Orkeflow tasarımı yoktur: logo, krem zemin, turuncu ana renk, bilgi kartı
düzeni ve yazı kullanılmaz. Art direktör talimatı (`prompts/3b_tek_haber_gorsel.md`,
`main.gorsel_fikri`) haberin konusundan tek bir sahne, sekiz tarzdan biri ve bir renk paleti seçer;
son görsellerin notlarını (`cikti/<tarih>/gorsel_notu.txt`) görür ve son iki görselin tarzını ve renk
ailesini tekrar etmez. Çizim boş sayfadan yapılır (`main.ozgun_ciz`). Çizilen görsele bir model bakar
(`main.gorsel_denetle`): okunabilen yazı, şirket logosu ya da gerçekçi insan yüzü varsa ya da görsel
haberle ilgisizse post kalır. Eski liste postunda (`--liste`) ve kapalı müşteri içeriği hattında
Orkeflow bilgi kartı (`prompts/0_gorsel_stil.md`) ve logosu (`marka/orkeflow-logo-yatay.png`) aynen
durur. Her post (müşteri içeriği dahil) yazıldıktan sonra humanizer
becerisinin Türkçe kurallarıyla (`prompts/insan_kurallari.md`, `prompts/6_insanlastir.md`) elden geçer:
yapay zeka kalıpları ayıklanır, bilgi ve biçim korunur; olmazsa post aynen kalır. Post otomatik kalite kontrolünden geçer (uzunluk, paragraf
düzeni, "YZ", uzun tire, hashtag, görsel boyutu, görsel denetimi, tekrar); kalırsa bir kez baştan üretilir,
yine kalırsa paylaşılmaz. Biçim denetimini geçen post 10 üzerinden puanlanır (`main.kalite_skoru`,
`prompts/11_kalite_skoru.md`, yapılandırılmış çıktı). Skor `KALITE_ESIGI` (7) altındaysa post bir kez
baştan üretilir; yine altındaysa paylaşılmaz ve Telegram'a skor ile neden yazılır. Skorlanamayan post
paylaşılmaz (üretim hatası sayılır, en çok 3 deneme). Geçen post seçilen saatte onaysız paylaşılır.
Telegram yalnız bilgi verir: 08:00 civarı önizleme (saat, kalite skoru, saat seçiminin gerekçesi),
paylaşınca link.

n8n akışının (`LinkedIn Otomasyonu (2).json`) Python karşılığıdır. İlk kararlar: `PLAN.md`;
Orkeflow tasarımı ve onaysız akış: `PLAN_orkeflow_otomatik.md`. Pzt+Per takvimi, saat kararı ve
kalite skoru: `PLAN_paylasim_saatleri.md`. Günün tek haberi ve habere özgün görsel: `PLAN_gunun_haberi.md`.
Yapay zeka talimatları `prompts/` klasöründedir; davranışı değiştirmek için oraları düzenle.

## Stack

- Python 3.12, `openai`, `requests`, `python-dotenv`, `pillow` (logo)
- Perplexity Agent API (`/v1/responses`, effort medium, son 1 hafta): haber aramasında ana kaynak.
  Hata verirse ya da elemeden sonra 6'dan az haber kalırsa OpenAI web araması tamamlar.
- OpenAI: gpt-4.1 + web araması (yedek haber araması), gpt-4.1 (post, revize), gpt-4.1-mini (görsel talimatı,
  tekrar ayıklama), gpt-image-2 (görsel)
- Telegram Bot API (bilgi), LinkedIn REST API (paylaşım)

## Kurulum

1. `python -m venv .venv` ve `.venv\Scripts\pip install -r requirements.txt`
2. `.env.example` dosyasını `.env` olarak kopyala, `OPENAI_API_KEY` yaz.
3. Telegram: BotFather'dan bot aç, anahtarı `LINKEDIN_TG_BOT_TOKEN` olarak yaz, bota "merhaba"
   yaz, `python telegram_kimlik.py` çalıştır.
4. LinkedIn: developer.linkedin.com'da uygulama aç (bir LinkedIn sayfası gerekir), "Share on
   LinkedIn" ve "Sign In with LinkedIn using OpenID Connect" ürünlerini ekle, Auth sekmesine
   `http://localhost:8765/callback` yönlendirmesini ekle. Client ID ve Secret'ı `.env`'e yaz,
   `python linkedin_yetki.py` çalıştır. 60 günde bir tekrarla.
5. Deneme: `python main.py --deneme` (paylaşmaz, `cikti/` klasörüne kaydeder).
   Son üretilen postu yeniden üretmeden paylaşmak: `python main.py --son` (gerçekten paylaşır).
6. Zamanlama: `powershell -File zamanla.ps1`

## Çalışma şekli

Canlıda `sunucu.py` çalışır. Yerel `main.py` düz çalıştırılırsa onaysız hemen paylaşır. Her koşunun çıktısı `cikti/<tarih>/` altında, akış kaydı
`cikti/kayit.log` dosyasında durur.

Paylaşılan postlar `cikti/paylasilanlar.json` dosyasına yazılır. Yeni post yazılmadan önce son 14 günde
anlatılmış haberler listeden çıkarılır; aynı haber iki kez paylaşılmaz.

## Radar: haberin ilk kaynağı (2026-11-29 kullanıcı kararı, ayrıntı `PLAN_radar_kaynagi.md`)

Günün haberi önce AI şirketlerinin kendi X hesaplarında aranır (`radar.py`, hesaplar `radar.HESAPLAR`;
haber derleyen hesap yoktur). Paylaşımlar Apify `xquik/x-tweet-scraper` ile okunur, `MODEL_YAZAR`
`prompts/13_radar_ozet.md` ölçütüyle işletme sahibini ilgilendiren duyuruları seçer. Çıktı arama
çıktısıyla aynı biçimdedir; kaynak adresi ve tarih modelden değil paylaşımın kendisinden gelir.

Sıra: Radar > Perplexity > OpenAI (`main.haberleri_bul`, yalnız `radar_acik=True` iken; haftalık liste
ve müşteri hattı radar kullanmaz). Radar 2 güncel ve daha önce paylaşılmamış haber bulursa arama
yapılmaz; azını bulursa arama tamamlar; hata verirse kayda `Radar araması hata verdi: <tür>` yazılır
ve arama çalışır, paylaşım durmaz.

Post kalite kontrolünden kalırsa ikinci üretim radarsızdır (`main.hazirla`): aynı paylaşımlar yeniden
okunmaz, haber aramayla bulunur. Kayıtta her okuma `Radar: <N> paylaşım okundu (<M> hesap)` satırını
bırakır; paylaşımların çoğu okunamıyorsa (kaynak alan adlarını değiştirdiyse) radar boş dönmez, hata verir.

Kapatmak için sunucudan `APIFY_API_KEY` ve `APIFY_API_KEY_2` değişkenlerini kaldırmak yeter.
Ücret: paylaşım başına 0,00015 dolar (2026-11-29), okuma başına en çok 130 paylaşım; tek okuma
`radar.UST_SINIR_USD` (0,25 dolar) ile sınırlıdır. Elle bakmak için: `python radar.py 3`.
