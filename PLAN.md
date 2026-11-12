# LinkedIn Otomasyonu: Python'a taşıma planı

> 2026-11-12: Onay kaldırıldı, Orkeflow tasarımı geldi. Güncel plan: `PLAN_orkeflow_otomatik.md`.

Kaynak: `LinkedIn Otomasyonu (2).json` (n8n akışı). Aynı işi n8n olmadan, bilgisayarda
çalışan küçük bir Python programı yapar.

## n8n akışında ne var

1. Pazar ve Çarşamba 05:00'te tetiklenir.
2. Perplexity bu haftanın AI haberlerini bulur ve özetler.
3. GPT-4.1 "haftanın en önemli 5 AI gelişmesi" postunu yazar (en çok 700 karakter).
4. GPT-4.1-mini posta uygun görsel talimatı yazar, gpt-image-2 görseli çizer.
5. Telegram'dan görsel + metin gelir, "Onaylıyor musun?" diye sorar, cevabı bekler.
6. Cevap 4 sınıfa ayrılır: onay / sadece metin değişsin / sadece görsel değişsin / ikisi de.
7. İstenen parça yeniden yazılır, tekrar onaya gönderilir, sonra LinkedIn'de paylaşılır.

## n8n akışındaki hatalar (Python'da düzeltilir)

- Revize sonrası paylaşım düğümlerinden ikisi revize metni değil **ilk metni** paylaşıyor.
- Revizeden sonra gelen ikinci cevap hiç okunmuyor; ne yazılırsa yazılsın paylaşıyor.
- Yalnız bir tur revize var.
- "Paylaşma" demenin yolu yok; her cevap ya onay ya revize sayılıyor.
- Telegram sohbet kimliği ve LinkedIn kişi kimliği elle gömülü.

## Python tasarımı (teknik kararlar)

| Konu | Karar | Neden |
|---|---|---|
| Haber araştırma | OpenAI web araması (gpt-4.1 + web_search) | Perplexity anahtarı yok; tek anahtarla iş biter |
| Post yazarı | gpt-4.1 | n8n ile aynı |
| Görsel talimatı | gpt-4.1-mini | n8n ile aynı |
| Görsel | gpt-image-2, 1024x1024, high | n8n ile aynı |
| Cevap sınıflandırma | gpt-4.1-mini, zorunlu JSON şeması | Serbest metin yerine kesin etiket |
| Etiketler | onay / metin / gorsel / ikisi / iptal | "iptal" eklendi: paylaşmadan durma yolu |
| Revize | Döngü, en çok 3 tur (ayarlanır) | Her turda yeni cevap gerçekten okunur |
| Onay kanalı | Telegram bot, uzun bekleme (getUpdates) | Sunucu gerekmez; yalnız kayıtlı sohbetten gelen cevap sayılır |
| Cevap süresi | 24 saat, gelmezse paylaşmadan çıkar | Unutulan post kendiliğinden yayına girmez |
| LinkedIn | Resmi REST API: görsel yükle + post at | n8n'deki "Share on LinkedIn" ile aynı izin |
| LinkedIn yetkisi | Tek seferlik yardımcı: tarayıcıda giriş, anahtar `.env`'e yazılır | 60 gün geçerli; bitince yardımcı yeniden koşulur |
| Zamanlama | Windows Görev Zamanlayıcı, Pazar + Çarşamba 05:00 | n8n tetikleyicisiyle aynı |
| Deneme modu | `--deneme`: üretir, Telegram ve LinkedIn'e dokunmaz | Anahtarsız güvenli test |

## Dosyalar

```
Linkedin_Otomasyon/
  main.py               akışın tamamı (araştır > yaz > görsel > onay döngüsü > paylaş)
  telegram_onay.py      mesaj/görsel gönder, cevap bekle
  linkedin.py           görsel yükleme + post
  linkedin_yetki.py     tek seferlik LinkedIn girişi
  telegram_kimlik.py    tek seferlik sohbet kimliği bulma
  prompts/              6 yazı talimatı (prompt master ile)
  .env.example, requirements.txt, README.md, zamanla.ps1
```

## Gereken anahtarlar (iş gerçekten gerektirince sorulur)

- `OPENAI_API_KEY`: var (master.env).
- `LINKEDIN_TG_BOT_TOKEN` + `LINKEDIN_TG_CHAT_ID`: bu işe özel yeni bot (mevcut bot anahtarı çalışmıyor).
- `LINKEDIN_CLIENT_ID` + `LINKEDIN_CLIENT_SECRET`: LinkedIn geliştirici uygulamasından.

## Dikkat

`Projeler/LinkedIn_Text_Paylasim` zaten haftada iki AI postu atıyor. İkisi birden açık
kalırsa aynı hafta iki ayrı AI haber postu çıkar. Hangisinin çalışacağı kullanıcı kararı.
