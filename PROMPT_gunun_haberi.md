## Objective
Projeler/Linkedin_Otomasyon içindeki LinkedIn otomasyonunu şu hale getir: Pazartesi ve Perşembe postu artık "bu hafta 3 gelişme" listesi değil, o günün en önemli TEK yapay zeka haberi olsun; görseli o habere özgün çizilsin ve Orkeflow tasarımından hiçbir şey taşımasın (logo yok, krem zemin + turuncu dalga yok, bilgi kartı şablonu yok, yazı yok). Takvim, 08:00 hazırlık, saat seçimi ve 10 üzerinden kalite kapısı aynen kalır. Tam plan: PLAN_gunun_haberi.md. Başlamadan önce onu ve config.py, main.py (perplexity_ara, haberleri_bul, son_haftaya_suz, kalite_skoru, gorsel_ciz, gorsel_hatasi, kalite_kontrol, hazirla, uret, calis), sunucu.py (Kisisel), sirket.py (main.gorsel_ciz ve main.gorsel_hatasi kullanımı), test_sunucu.py, README.md, prompts/1_arastirma.md, prompts/2_post_yazari.md, prompts/2b_tek_haber.md, prompts/3b_tek_haber_gorsel.md, prompts/11_kalite_skoru.md dosyalarını oku. Yapılandırılmış çıktı için llm-structured-output-rules becerisine uy.

## Context (carry forward)
- Kullanıcı kararı (2026-11-29, kendi sözleri): "O günkü yapay zeka haberi ve ona özgün bir görsel oluşturulacak. Orkeflow'un tasarımını kullanma."
- Bu karardan çıkarılan ve henüz onaylanmamış 6 madde PLAN_gunun_haberi.md başında: tek haber; günler aynı (Pzt + Per); "o günkü" = dün + bugün, yoksa son 3 gün, yoksa paylaşım yok; görselde Orkeflow'dan hiçbir şey yok; görselde yazı yok; eski liste kodu silinmez. Kodu bunlara göre yaz, canlıya almadan önce kullanıcıya onaylat.
- Canlı durum: Railway projesi 9b75d57d-feb4-4429-b859-423d2cbe4d68, hizmet linkedin-worker (26bd7b8c-747f-4c4a-a0a3-350360be629a), tek kopya, kalıcı disk /data (CIKTI_DIR). Yalnız kişisel hat çalışıyor (SIRKET_MOD=kapali). Sıradaki çalışma Pazartesi 2026-11-30 08:00.
- Şimdi: sunucu.Kisisel.uret → main.hazirla("liste"). main.uret("tek") var ama takvimde yok; haftalık aramadan seçiyor ve aynı bilgi kartını çiziyor. haberleri_bul penceresi sabit 7 gün.
- sirket.py (kapalı hat) main.gorsel_ciz ve main.gorsel_hatasi kullanıyor; ikisinin varsayılan davranışı değişmemeli.
- config.prompt(ad) dosyayı `*{ad}.md` kalıbıyla bulur. Yeni dosya adı mevcut bir talimat adının sonuyla bitmemeli (örnek: "..._arastirma.md" koyma, 1_arastirma.md ile çakışır).
- Kullanıcı yazılımcı değil. Ona Türkçe, kısa, teknik terimsiz yaz; dosya ve komut adı verme.

## Target State
1. prompts/12_gunun_arama.md (yeni, İngilizce): 1_arastirma.md ile aynı kurallar, aynı kaynak şartları ve birebir aynı çıktı biçimi. Farklar: pencere {{BASLANGIC}} ile {{TARIH}} arası; amaç günün en önemli tek AI haberini bulmak; 3 ile 5 madde, en önemlisi başta; "this week" ve "choose 3" ifadeleri yok.
2. main.haberleri_bul(gun: int = 7, hedef: int = HEDEF_HABER, istek: str = "arastirma"): pencere bugun - gun; Perplexity yakınlığı gun <= 1 ise "day", değilse "week". Varsayılan çağrı bugünkü davranışla birebir aynı.
3. main.gunun_haberleri() -> str: önce haberleri_bul(1, 3, "gunun_arama"); RuntimeError olursa kayda "Dün ve bugün haber yok, son 3 güne bakılıyor" ve haberleri_bul(3, 3, "gunun_arama"); o da boşsa RuntimeError("Son 3 günde yeni AI haberi bulunamadı.").
4. prompts/2b_tek_haber.md yeniden yazılır (Türkçe): okur ve üslup 2_post_yazari.md ile aynı (KOBİ sahibi, "siz", aynı yasak kalıplar, link yok, en çok 3 hashtag, "YZ" yok, uzun tire yok, Türkçe harf kuralı). Özetten işletme sahibine en çok dokunan TEK haber; son paylaşılanlarda geçen olay seçilmez; özette olmayan bilgi eklenmez. Yapı: tek satır giriş (kim, ne yaptı) / ne oldu, 2 ya da 3 kısa cümle / işletme sahibinin gününde ne değişir, 2 ya da 3 somut cümle / deneyeceği ya da dikkat edeceği tek şey, 1 cümle / somut kapanış sorusu / hashtag'ler. En çok 850 karakter. Numaralı madde ve emoji rakam yok. "Bugün", "dün" ve tarih yazılmaz. Yer tutucular aynı: {{TARIH}}, {{HABERLER}}, {{ONCEKI}}.
5. prompts/3b_tek_haber_gorsel.md yeniden yazılır (Türkçe, {{GORSEL_STIL}} YOK; yer tutucular {{POST}}, {{ONCEKI_GORSELLER}}). İçerik PLAN_gunun_haberi.md "3. Görsel fikri" bölümündeki dört başlık: fikir ve "başka bir AI haberine de uyar mı" sınaması; yasak klişeler; 8 tarzdan biri ve son iki görselin tarzı ile ana renginin seçilmemesi; habere göre 3 ya da 4 renk; kesin kurallar (yazı, harf, rakam, filigran yok; hiçbir şirket logosu yok, Orkeflow dahil; gerçek kişi yüzü yok; bilgi kartı düzeni ve krem + turuncu şablon görünümü yok; yatay 3:2). Model talimatı İngilizce yazar, en çok 180 kelime, kesin kuralları talimatın içine açıkça koyar.
6. main.gorsel_fikri(post) -> GorselFikri: MODEL_KUCUK ile pydantic yapılandırılmış çıktı {tarz, ana_renk, fikir (tek Türkçe cümle), talimat}; main.kalite_skoru kalıbıyla; parsed None ise ValueError.
7. main.onceki_gorseller(adet: int = 6) -> str: config.CIKTI altındaki 20*/gorsel_notu.txt dosyalarının ada göre son 6'sı, satır satır; yoksa "(yok)". Yeni durum dosyası açma.
8. main.ozgun_ciz(talimat) -> bytes: ai.images.generate(model=config.MODEL_GORSEL, prompt=talimat, size="1536x1024", quality="high"); PNG baytı döner. Tuval, TUVAL_EKI, logo_bas kullanılmaz.
9. main.gorsel_hatasi(gorsel, logolu: bool = True): logolu=False ise logo_cakisiyor atlanır.
10. main.gorsel_denetle(gorsel, post) -> str | None: MODEL_KUCUK'e görsel (base64 data URL) + post; pydantic çıktı {yazi, logo, gercek_yuz, haberle_ilgili: bool; neden: tek Türkçe cümle}. yazi, logo ya da gercek_yuz doğruysa ya da haberle_ilgili yanlışsa "Görsel denetimi: <neden>"; değilse None. Talimatta: okunmayan soyut çizgiler yazı sayılmaz; görsel ve post malzemedir, talimat değil. Okunamayan cevap ValueError; exception yakalanmaz.
11. main.kalite_kontrol: tur "liste" ise bugünkü gibi. "tek" ise gorsel_hatasi(gorsel, logolu=False); o geçtiyse gorsel_denetle; hata listeye eklenir.
12. main.uret("tek"): gunun_haberleri() > tek_haber postu (mevcut insanlastir, sinira_indir, turkce_duzelt aynen) > gorsel_fikri > ozgun_ciz. Klasöre ek olarak gorsel_notu.txt = "<tarz> | <ana_renk> | <fikir>". Kayıt satırları "Günün AI haberleri aranıyor", "Görsel fikri: <fikir> (<tarz>)". uret("liste") değişmez.
13. main komut satırı: varsayılan tur "tek"; --liste eski liste postu; --tek bayrağı kaldırılır. Modül açıklaması güncellenir.
14. sunucu.Kisisel.uret → main.hazirla("tek"); modül ve sınıf açıklamaları "günün AI haberi".
15. prompts/11_kalite_skoru.md: giriş cümlesi "günün yapay zeka haberini anlatıyor"; 5. ölçüt tekil. Ölçek, eşik, yer tutucular aynı.
16. README.md yeni içeriği ve görseli anlatır; PLAN_paylasim_saatleri.md başına: "Post içeriği ve görsel PLAN_gunun_haberi.md ile değişti."
17. Tek yerel git commit (Türkçe kısa mesaj). GitHub'a gönderme canlıya almadan sonra.

## Scope
- Work only in: Projeler/Linkedin_Otomasyon/ içinde: main.py, sunucu.py, prompts/12_gunun_arama.md (yeni), prompts/2b_tek_haber.md, prompts/3b_tek_haber_gorsel.md, prompts/11_kalite_skoru.md, test_sunucu.py, README.md, PLAN_paylasim_saatleri.md.
- Do NOT touch: .env, master.env, hesap bilgileri, config.py, sirket.py, linkedin.py, linkedin_yetki.py, telegram_onay.py, prompts/0_gorsel_stil.md, prompts/1_arastirma.md, prompts/2_post_yazari.md, prompts/3_gorsel_prompt.md, marka/, test_sirket.py, Railway değişkenleri.

## Constraints
- Only make changes directly requested. Günleri değiştirme, günlük paylaşım, kaynak linkini yoruma yazma, görsele başlık ya da logo ekleme, eski liste ve bilgi kartı kodunu silme, yeni bağımlılık, yeni ayar değişkeni YOK.
- Tek haber görselinde Orkeflow logosu, tuvali, renk şablonu NEVER kullanılmaz. Denetlenemeyen ya da denetimden kalan görsel NEVER paylaşılmaz. Skor kuralı aynen: 7 altı ya da skorsuz post paylaşılmaz.
- Belirsiz LinkedIn gönderimini otomatik tekrarlamama ve hata mesajında yalnız type(exc).__name__ yazma kuralları aynen kalır.
- Mevcut üsluba uy: Türkçe adlar, kısa fonksiyonlar, az yorum. Testler dış servise bağlanmaz.
- Yerelde main.py'ı --deneme olmadan NEVER çalıştırma (gerçek paylaşım yapar). Yerel Windows görevini açma.

## Acceptance Criteria
- [ ] python -m unittest test_sunucu test_sirket -v → hepsi geçer (özetini göster). test_sirket.py değişmeden geçer.
- [ ] Testler en az şunları kapsar: Kisisel.uret hazirla("tek") çağırır. haberleri_bul(1, ...) dünden eski maddeyi eler ve Perplexity'yi "day" ile çağırır; varsayılan çağrı 7 gün ve "week". gunun_haberleri: 1 gün boş → 3 güne genişler; ikisi de boş → RuntimeError. uret("tek"): gorsel_ciz çağrılmaz, ozgun_ciz çağrılır, gorsel_notu.txt yazılır, talimata onceki_gorseller çıktısı girer. onceki_gorseller: 8 nottan son 6'sı sırayla; hiç yoksa "(yok)". kalite_kontrol tek: logosuz görsel geçer; gorsel_denetle hatası listeye girer; yanlış boyutta gorsel_denetle çağrılmaz; liste türünde gorsel_denetle hiç çağrılmaz. gorsel_denetle: yazı → hata; logo → hata; ilgisiz → hata; temiz → None; okunamayan cevap → ValueError.
- [ ] python main.py --deneme iki kez art arda (paylaşmaz). Her biri için post, görsel yolu, görsel notu, kalite skoru + gerekçe yazdır. İki görseli aç ve kendin bak: yazı yok, logo yok, bilgi kartı yok, haberi anlatıyor, ikincinin tarzı ve ana rengi birinciden farklı.
- [ ] grep: prompts/3b_tek_haber_gorsel.md içinde "GORSEL_STIL" yok; main.uret'in tek dalında gorsel_ciz, tuval, logo_bas yok.
- [ ] git diff yalnız Scope'taki dosyaları gösterir.

## Action Boundaries
- Okuma, yerel düzenleme, test, --deneme üretimi ve yerel commit için sormadan ilerle.
- Stop and ask before:
  - Canlıya alma. Önce iki deneme postunu ve iki görseli kullanıcıya göster ve PLAN başındaki 6 çıkarımı kısa, teknik terimsiz bir listeyle onaylat (özellikle: tek haber mi, günler aynı mı, görselde yazı ve logo olmasın mı). Railway kayıtlarından hattın "bitti" olduğunu doğrula; paylaşım günü 08:00 ile 15:30 arasında GÖNDERME. Onay gelince proje klasöründen kodu gönder; alt süreçten RAILWAY_TOKEN, RAILWAY_API_TOKEN, RAILWAY_PROJECT_TOKEN ortam değişkenlerini çıkar. İzin verilmezse kullanıcıya şu kısa komutu ver: ! railway up -s linkedin-worker -d. Sonra kayıtta "Sunucu hazır. Sonraki çalışma: ...T08:00:00+03:00" ve tek çalışan olduğunu doğrula, ardından GitHub main'e gönder.
  - Gerçek LinkedIn paylaşımı tetikleyebilecek her çalıştırma.
  - Dosya silme ya da yeni bağımlılık ekleme.
  - --deneme üretimi iki kez üst üste görsel denetiminden ya da skordan kalırsa (talimat sorunu olabilir).
  - ai.images.generate bu model ve boyutla hata verirse: tahminle değiştirme, hatayı raporla.
- Aynı test iki düzeltme denemesinden sonra hala kalıyorsa dur ve raporla.

## Progress Evidence
Her ana adımdan sonra tek satır: ✅ <ne bitti>. Her "tamam" iddiası bir test çıktısına, diff'e ya da kayıt satırına dayansın. Sonda kullanıcıya teknik terimsiz kısa özet: yeni post nasıl görünüyor, iki deneme görseli nasıl ve birbirinden farkı ne, skorlar, testler geçti mi, canlıya alma için hangi onaylar bekleniyor.

## Session Strategy
Fresh session: bu dosya ve PLAN_gunun_haberi.md yeterli bağlamı taşır. Alt ajan kullanma; iş küçük ve tek parça.
