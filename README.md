# LinkedIn Otomasyonu

## Railway çalışanı

2026-11-08 tarihinde `linkedin-otomasyon` / `linkedin-worker` üzerinde canlıya alındı.
Yerel Windows görevi kapalıdır. Yönetim ayarı `.railway/railway.ts` içindedir;
`npm ci` yalnız yönetim SDK'sını kurar. Sunucunun kendisi Python ile çalışır.
Hesap bilgileri bu ayarda yönetilmez; Railway gizli değişkenlerinde korunur.

`sunucu.py` Linux üzerinde tek süreç olarak çalışır. Haftada üç gün (pazartesi, çarşamba, cuma)
Europe/Istanbul 05:00'te üretir, aynı gün 08:30'da onaysız paylaşır; ayrıca Railway cron
kurulmaz. Saatler `URETIM_SAATI`, `PAYLASIM_SAATI` ve `GEC_KALMA_SAAT` (varsayılan 4) ile
değişir. İlk açılışta bir sonraki zamanı bekler, hemen içerik üretmez. Kesinti sonrası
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

İki hat çalışır, ikisi de **kişisel profile** paylaşır (05:00 üretim, 08:30 paylaşım). Haftada üç post:
Pazartesi, Çarşamba, Cuma. Salı ve Perşembe paylaşım yok (kullanıcı kararı).
**AI hattı**: Pazartesi "Bu hafta yapay zekada işletmenizi ilgilendiren 3 gelişme" listesi (okur KOBİ sahibi).
(Tek haber biçimi, `--tek`, kodda duruyor
ama takvimde yok; OpenAI maliyeti için haftada üç paylaşım.)
**Müşteri içeriği hattı** (`sirket.py`, ad ilk tasarımdaki şirket sayfasından kalma): her Cuma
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
Deneme: `python main.py --deneme [--tek]`, `python sirket.py --deneme --tur siparis_asistani|otomasyon|ipucu|blog`.

Kontrol: `python -m unittest test_sunucu test_sirket -v`. Bu testler dış hizmetlere bağlanmaz.
Gerçek Telegram teslimatı ve sunucunun yeniden başlatılması ayrıca doğrulanmalıdır.

Pazartesi 05:00'te bu haftanın AI haberlerini web'de arar,
işletme sahibine en yakın 3 gelişmeyi anlatan postu ve Orkeflow renklerinde (kırık beyaz, grafit,
turuncu #FF6A00) yatay 1536x1024 bir bilgi kartı görseli üretir (başlık, özet kutucukları,
numaralı kartlar, akış şeridi; ortak tasarım `prompts/0_gorsel_stil.md`). Görselin sol üst köşesine
gerçek Orkeflow logosu (`marka/orkeflow-logo-yatay.png`: amblem + "orkeflow.com") basılır. Her post (müşteri içeriği dahil) yazıldıktan sonra humanizer
becerisinin Türkçe kurallarıyla (`prompts/insan_kurallari.md`, `prompts/6_insanlastir.md`) elden geçer:
yapay zeka kalıpları ayıklanır, bilgi ve biçim korunur; olmazsa post aynen kalır. Post otomatik kalite kontrolünden geçer (uzunluk, madde
sayısı, "YZ", uzun tire, hashtag, görsel boyutu, tekrar); kalırsa bir kez baştan üretilir,
yine kalırsa paylaşılmaz. Geçen post 08:30'da onaysız paylaşılır. Telegram yalnız bilgi verir:
05:00'te önizleme, paylaşınca link.

n8n akışının (`LinkedIn Otomasyonu (2).json`) Python karşılığıdır. İlk kararlar: `PLAN.md`;
Orkeflow tasarımı ve onaysız akış: `PLAN_orkeflow_otomatik.md`.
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
