Projeler/Linkedin_Otomasyon içindeki LinkedIn otomasyonunu iki yönde değiştir: (1) görsel Orkeflow logosu ve renkleriyle çıksın, (2) Telegram onayı kalksın, post 05:00'te hazırlanıp aynı gün 08:30'da (Europe/Istanbul) kendiliğinden paylaşılsın. Tam plan: PLAN_orkeflow_otomatik.md. Önce onu ve şu dosyaları oku: sunucu.py, main.py, telegram_onay.py, config.py, test_sunucu.py, prompts/3_gorsel_prompt.md, Dockerfile, .dockerignore.

<context>
- Canlı: Railway projesi linkedin-otomasyon, hizmet linkedin-worker, tek kopya, kalıcı disk /data (CIKTI_DIR=/data). Durum /data/sunucu.json, atomik yazılıyor. Yerel Windows görevi kapalı; AÇMA.
- Takvim Pzt/Çar/Cum. Bugün 2026-11-12 Perşembe; canlı durum dosyası "bitti" + sonraki=2026-11-13T05:00+03:00 olabilir.
- Belirsiz LinkedIn gönderimi asla otomatik tekrarlanmaz ("yayinlaniyor" aşaması). Bu kural aynen kalır.
- Hata mesajları anahtar içerebilen URL'yi loglamaz (yalnız type(exc).__name__). Kural aynen kalır.
- Orkeflow logosu YALNIZ şu dosya: Projeler/Orkeflow_Web_Sitesi/Emblema Triádico Laranja e Grafite.png (turuncu + grafit üç parçalı amblem, şeffaf, yazısız). Eski camgöbeği/mor halka logo ve #4ff0db/#4f8cff/#a078ff paleti YASAK.
- Görsel modeli gpt-image-2, 1024x1024, quality high. Değişmez.
</context>

<task>
1. Logo: amblemi marka/orkeflow-amblem.png olarak projeye kopyala. main.py'a amblem_bas(png_bytes) -> bytes ekle: Pillow ile amblemi en-boy oranını koruyarak 96 px yüksekliğe indir, sağ alt köşeye 32 px kenar boşluğuyla alfa kanalıyla bindir. gorsel_ciz() çıktısı her zaman buradan geçsin.
2. Görsel talimatı (prompts/3_gorsel_prompt.md): mevcut düzeni koru (üstte başlık, alt alta ikonlu 5 somut etiket). Renkleri şuna çevir: zemin #FAF7F2, yazı grafit #1A1A1A, ikon/ayırıcı/vurgu turuncu #FF6A00, ince çerçeveler #3A3A3A. Talimata açıkça şunu ekle: sağ alt köşede yaklaşık 160x160 px düz zemin boş kalsın, içine hiçbir şey çizilmesin; görselde hiç logo, amblem ya da marka adı çizilmesin. 120 kelime sınırı ve Türkçe karakter kuralı kalır.
3. Kalite kontrolü: main.py'a kalite_kontrol(post, gorsel) -> list[str] (boş liste = geçti) ekle. Kurallar: post boş değil ve ≤650 karakter; numaralı madde (1️⃣..5️⃣) sayısı ≥3 ve giriş cümlesindeki sayıyla tutarlı; "YZ" kelimesi ve "—" yok; ≤3 hashtag; görsel 1024x1024 PNG; post son 14 gündeki paylaşımlarla birebir aynı değil. Kalmazsa bir kez baştan üret; yine kalmazsa paylaşma, sebepleri Telegram'a yaz.
4. Zamanlama (sunucu.py + config.py): config'e URETIM_SAATI="05:00", PAYLASIM_SAATI="08:30", GEC_KALMA_SAAT=4 ekle (env ile değişebilir). Aşamalar: bitti → uretim → planli → yayinlaniyor → yayinlandi → bitti.
   - uretim: üret + amblem + kalite kontrolü; geçerse s["paylasim"] = bugünün PAYLASIM_SAATI'ni yaz, Telegram'a önizleme gönder ("Hazır, 08:30'da paylaşılacak"), aşama planli.
   - planli: saat gelince yayinlaniyor yaz, sonra LinkedIn'e at. Şimdiki zaman paylasim + GEC_KALMA_SAAT'i geçmişse paylaşma, "Paylaşım saati kaçırıldı" bildir, bitti.
   - Üretim paylaşım saatini geçerse hazır olur olmaz paylaş (aynı geç kalma sınırıyla).
   - Eski durum geçişi: okunan durumda asama hazir/bekliyor/karar/revize ise bitti'ye çevir (sonraki korunur), Telegram'a tek satır bilgi ver. bitti + sonraki formatı aynen çalışmaya devam etsin.
5. Onayı kaldır: telegram_onay.py'da yalnız bilgi(metin) ve yeni onizleme(metin, gorsel) kalsın (sendPhoto, buton yok). main.py'dan onay_dongusu, cevabi_sinifla, SINIF_SEMASI çıkar; yerel çalıştırmada --deneme paylaşmaz, düz çalıştırma kalite kontrolünden sonra direkt paylaşır, --son korunur. prompts/4_siniflandirici.md ve prompts/6_gorsel_revize.md dosyalarını sil (bu iki dosya için silme izni verildi). prompts/5_metin_revize.md KALIR (sinira_indir kullanıyor).
6. Paketleme: requirements.txt'e Pillow'u sabit sürümle ekle (Python 3.12 için kurulan güncel kararlı sürüm, ==). Dockerfile'a COPY marka ./marka, .dockerignore'a !marka/ ve !marka/** ekle. .venv'e kur.
7. Testler (test_sunucu.py): onay/buton testlerini yeni davranış testleriyle değiştir. Dış servise bağlanma; main.uret, linkedin.paylas, tg.bilgi, tg.onizleme sahte olsun. En az şunlar: takvim (Cuma 05:00 üretim, 08:30 paylaşım); planli aşamada saat gelmeden paylaşmaz; 4 saatten geç paylaşmaz; belirsiz gönderim tekrarlanmaz; yayın geçmişi tekrarlanmaz; kalite kontrolü her kuralı ayrı yakalar; eski "bekliyor" durumu bitti'ye geçer; amblem_bas 1024x1024 çıktı verir ve sağ alt köşe pikselleri değişir.
8. Belgeler: README.md'yi yeni akışa göre güncelle (onay ve revize anlatımını çıkar). PLAN.md'nin başına tek satır: yeni plan PLAN_orkeflow_otomatik.md.
</task>

<constraints>
- Yalnız Projeler/Linkedin_Otomasyon içinde değişiklik yap. Orkeflow_Web_Sitesi içindeki logo dosyasına dokunma, yalnız kopyala.
- .env, master.env ve hesap bilgilerini okuma, yazdırma, değiştirme. Railway değişkenlerine dokunma (yeni ayarların kod içi varsayılanı yeter).
- linkedin.py, linkedin_yetki.py, haber araştırma ve post yazarı talimatlarına dokunma.
- Sadece istenen değişiklikleri yap. Yeni özellik, yeniden düzenleme, ek soyutlama ekleme.
- Mevcut kod üslubuna uy: Türkçe adlar, kısa fonksiyonlar, az yorum.
</constraints>

<verification>
- python -m unittest test_sunucu -v → hepsi geçmeli; çıktıyı göster.
- python main.py --deneme → bir gerçek üretim yap (OpenAI kullanır, paylaşmaz). Oluşan gorsel.png'yi aç ve kontrol et: Orkeflow renkleri, amblem sağ altta ve yazının üstüne binmiyor, Türkçe karakterler doğru, eski logo yok. Kalite kontrolü sonucunu yazdır.
- Görseli kullanıcıya göster ve beğenip beğenmediğini sor.
</verification>

<stop_and_ask>
Şunlardan önce DUR ve kullanıcıya sor:
- Railway'e gönderme (canlıya alma). Onay gelirse: mevcut .railway/railway.ts düzeniyle gönder; alt süreçten RAILWAY_TOKEN/RAILWAY_API_TOKEN/RAILWAY_PROJECT_TOKEN ortam değişkenlerini çıkar, doğrulanmış CLI oturumunu kullan. Sonra kayıtta "Sunucu hazır. Sonraki çalışma: ..." satırını ve tek çalışan olduğunu doğrula.
- Gerçek LinkedIn paylaşımı tetikleyecek her çalıştırma (main.py'ı --deneme olmadan çalıştırmak dahil).
- Yukarıda izin verilen iki talimat dosyası dışında dosya silme, Pillow dışında yeni bağımlılık ekleme.
- Deneme üretimi iki kez üst üste kalite kontrolünden kalırsa (talimat sorunu olabilir).
</stop_and_ask>

<output_format>
Her ana adımdan sonra tek satır: ✅ <ne bitti>. Sonda: değişen dosyalar listesi, test çıktısı özeti, deneme görselinin yolu, kalite kontrol sonucu ve canlıya alma için bekleyen onay. Kanıtı olmayan bir şeyi "çalışıyor" diye bildirme.
</output_format>
