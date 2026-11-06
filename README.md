# LinkedIn Otomasyonu

Haftada üç kez (Pazartesi, Çarşamba ve Cuma 05:00) bu haftanın AI haberlerini web'de arar,
"Haftanın en önemli 5 AI gelişmesi" postunu ve ona uygun bir görseli üretir, Telegram'dan
onaya gönderir. Cevaba göre metni ya da görseli yeniden yapar (en çok 3 tur), onay gelince
LinkedIn'de görselli paylaşır. "iptal" ya da 24 saat sessizlik postu paylaşmadan bitirir.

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
