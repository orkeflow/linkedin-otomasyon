# LinkedIn Otomasyonu

## Railway çalışanı

2026-11-08 tarihinde `linkedin-otomasyon` / `linkedin-worker` üzerinde canlıya alındı.
Yerel Windows görevi kapalıdır. Yönetim ayarı `.railway/railway.ts` içindedir;
`npm ci` yalnız yönetim SDK'sını kurar. Sunucunun kendisi Python ile çalışır.
Hesap bilgileri bu ayarda yönetilmez; Railway gizli değişkenlerinde korunur.

`sunucu.py` Linux üzerinde tek süreç olarak çalışır. Pazartesi, çarşamba, cuma ve
pazar Europe/Istanbul 05:00 zamanlamasını kendi yönetir; ayrıca Railway cron kurulmaz.
İlk açılışta bir sonraki zamanı bekler, hemen içerik üretmez. Kesinti sırasında
kaçırılan son görev geri gelince bir defa çalışır; eski görevler topluca üretilmez.

- Dockerfile ile Python 3.12; tek kopya, uyku kapalı, yeniden başlatma açık.
- Kalıcı disk `/data` konumuna bağlanır; `CIKTI_DIR=/data`.
- Projeye özel OpenAI, Telegram ve LinkedIn ayarları Railway gizli değişkenlerine
  aktarılır. `.env` ve ortak hesap dosyaları yüklenmez.
- Onay, Telegram okuma konumu, revize ve paylaşım durumu atomik olarak saklanır.
  Yeniden başlatmada bekleme süresi uzatılmaz. Sonucu belirsiz LinkedIn gönderimi
  otomatik tekrarlanmaz; kullanıcı profilden kontrol eder.
- Telegram gönderimi ile durum kaydı arasındaki ani kesinti onay mesajının tekrar
  gönderilmesine yol açabilir; yalnız son kaydedilmiş mesajın onayı geçerlidir.
- Taşırken mevcut `paylasilanlar.json` kalıcı diske aktarılır. Yerel zamanlanmış
  görev ve çalışan yerel kopya sunucu açılmadan önce durdurulur.
- LinkedIn erişim yetkisi süresi dolduğunda yeniden yetkilendirme gerekir.
  Hatalar Telegram'a bildirilir; anahtar içerebilen hata adresleri kayda yazılmaz.

Kontrol: `python -m unittest test_sunucu -v`. Bu testler dış hizmetlere bağlanmaz.
Gerçek Telegram teslimatı ve sunucunun yeniden başlatılması ayrıca doğrulanmalıdır.

Haftada dört kez (Pazartesi, Çarşamba, Cuma ve Pazar 05:00) çalışır. Haberler sabit 7 gün
yerine bir önceki haber gününden bu yana aranır (Pzt > Cuma, Çar > Pzt, Cuma > Çar, Paz > Cuma);
daha önce paylaşılan haberler elenir. "En önemli 5 AI gelişmesi" postunu ve görselini üretir,
Telegram'dan onaya gönderir. Cevaba göre metni ya da görseli yeniden yapar (en çok 3 tur), onay
gelince LinkedIn'de görselli paylaşır. "iptal" ya da 24 saat sessizlik postu paylaşmadan bitirir.

Pazar günü önce `https://orkeflow.com/blog/rss.xml` okunur (`BLOG_RSS_URL` ile değişir). Son 7
günde yayınlanmış ve daha önce paylaşılmamış bir blog yazısı varsa AI haberi yerine o yazıyı
tanıtan post hazırlanır; görsel olarak sitenin yazı için ürettiği paylaşım görseli kullanılır
(alınamazsa çizilir). Yeni yazı yoksa ya da akış okunamazsa o Pazar AI haberi çıkar. Paylaşılan
yazılar `/data/blog_paylasilanlar.json` içinde tutulur; aynı yazı iki kez tanıtılmaz.

n8n akışının (`LinkedIn Otomasyonu (2).json`) Python karşılığıdır. Farklar ve kararlar: `PLAN.md`.
Yapay zeka talimatları `prompts/` klasöründedir; davranışı değiştirmek için oraları düzenle.

## Stack

- Python 3.12, `openai`, `requests`, `python-dotenv`
- OpenAI: gpt-4.1 + web araması (haber), gpt-4.1 (post, revize), gpt-4.1-mini (görsel talimatı,
  cevap sınıflandırma), gpt-image-2 (görsel)
- Telegram Bot API (onay), LinkedIn REST API (paylaşım)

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
   Son üretilen postu yeniden üretmeden tekrar onaya göndermek: `python main.py --son`.
6. Zamanlama: `powershell -File zamanla.ps1`

## Çalışma şekli

Görev Zamanlayıcı `main.py`'ı çalıştırır. Program onay gelene kadar açık bekler, bu yüzden
bilgisayar o sırada açık olmalı. Her koşunun çıktısı `cikti/<tarih>/` altında, akış kaydı
`cikti/kayit.log` dosyasında durur.

Paylaşılan postlar `cikti/paylasilanlar.json` dosyasına yazılır. Yeni post yazılmadan önce son 14 günde
anlatılmış haberler listeden çıkarılır; aynı haber iki kez paylaşılmaz.

Telegram onay mesajında butonlar var: Paylaş, Paylaşma, Metni / Görseli / İkisini de değiştir.
Değiştir butonundan sonra bot ne değişeceğini sorar. Butonsuz yazılan cevap da yapay zekayla sınıflanır.
