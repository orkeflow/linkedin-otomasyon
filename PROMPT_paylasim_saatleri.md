## Objective
Projeler/Linkedin_Otomasyon içindeki LinkedIn otomasyonunu şu hale getir: haftada yalnız Pazartesi ve Perşembe, en önemli AI haberleri postu (metin + görsel) 08:00'de hazırlansın; her posta 10 üzerinden kalite skoru verilsin, 7 ve üstü ise paylaşılsın, altıysa paylaşılmasın; paylaşım saatini 11:00, 13:00, 15:30 adaylarından otomasyon güncel web araştırmasıyla kendisi seçsin (Europe/Istanbul). Blog tanıtımı ve tüm müşteri içeriği hattı dursun. Tam plan: PLAN_paylasim_saatleri.md. Başlamadan önce onu ve config.py, main.py (perplexity_ara, sohbet, hazirla, kalite_kontrol, uret, calis), sunucu.py (GUNLER, Kisisel, baslat, adim, gecis, hatlari_kur), test_sunucu.py, test_sirket.py, .env.example, README.md, prompts/2_post_yazari.md dosyalarını oku. Yapılandırılmış çıktı için llm-structured-output-rules becerisine uy.

## Context (carry forward)
- Kullanıcı kararları kesin, yeniden tartışma: Pzt + Per; müşteri içeriği hattı (Çarşamba blog/ipucu, Cuma Sipariş Asistanı) kapanır ama kodu SİLİNMEZ; hazırlık 08:00; saat adayları yalnız 11:00/13:00/15:30, yedek 13:00; kalite eşiği 7/10; onaysız otomatik paylaşım; bot kullanıcıya soru sormaz; Telegram yalnız bilgi verir.
- 2026-11-22'deki "Salı/Perşembe yok" kararı bu kararla geçersiz.
- LinkedIn'de yalnız paylaşma izni var (w_member_social); etkileşim okunamaz. Saat kararı Perplexity araştırmasına dayanır (main.perplexity_ara hazır, PERPLEXITY_API_KEY Railway'de tanımlı).
- Şimdi: GUNLER=(0,), URETIM_SAATI 05:00, PAYLASIM_SAATI 08:30. Railway'de saat değişkeni yok. Railway'de SIRKET_MOD açık değerde tanımlı; hatlari_kur() "kapali" görünce yalnız [KISISEL] çalıştırır.
- main.hazirla mevcut kalıp: üret + kalite_kontrol, kalırsa bir kez baştan üret, (klasor, post, gorsel, hatalar) döner. sunucu.adim hatalar doluysa paylaşmadan bitir + Telegram. uret içinde exception olursa sunucu üretimi en çok 3 kez dener.
- Canlı /data/sunucu.json muhtemelen {"asama":"bitti","sonraki":"2026-11-30T05:00:00+03:00"}. Mevcut gecis bunu düzeltmez; Perşembe 26 Kasım atlanır. Yeni gecis kuralı düzeltmeli.
- Canlı: Railway projesi 9b75d57d-feb4-4429-b859-423d2cbe4d68, hizmet linkedin-worker (26bd7b8c-747f-4c4a-a0a3-350360be629a), tek kopya, kalıcı disk /data.
- Kullanıcı yazılımcı değil. Ona Türkçe, kısa, teknik terimsiz yaz; dosya ve komut adı verme.

## Target State
1. config.py ve .env.example: URETIM_SAATI "08:00"; PAYLASIM_SAATI "13:00" (yorum: yedek saat); ADAY_SAATLER = os.getenv("ADAY_SAATLER", "11:00,13:00,15:30").split(","); KALITE_ESIGI = int(os.getenv("KALITE_ESIGI", "7")); SIRKET_MOD yorumu "2026-11-25'ten beri kapalı".
2. sunucu.py: GUNLER = (0, 3). Modül ve Kisisel açıklamaları yeni akışı söyler. Sirket sınıfı ve sirket.py değişmez.
3. prompts/11_kalite_skoru.md (yeni, Türkçe): {{POST}} ve {{HABERLER}} yer tutucuları. Ölçütler: ilk satırın dikkat çekmesi; KOBİ sahibine somut fayda; haberlere sadakat, uydurma yok; sade Türkçe, AI kalıbı yok; haberlerin önemi ve güncelliği; doğal kapanış sorusu. Kalibrasyon: 10 örnek gösterilecek post, 7 paylaşılabilir iyi post, 5 sıradan ve genel, 3 ve altı hatalı ya da yanıltıcı; cömert puan verme.
4. main.kalite_skoru(post, haberler) -> tuple[int, str]: MODEL_YAZAR ile JSON şemalı yapılandırılmış çıktı {skor: 1..10 tam sayı, gerekce: tek Türkçe cümle}. Şemaya uymayan cevap exception. Kayıt: "Kalite skoru: <s>/10 (<gerekçe>)".
5. main.hazirla: biçim denetimi geçince kalite_skoru çağrılır; skor < KALITE_ESIGI ise hatalar listesine "Kalite skoru <s>/10: <gerekçe>" eklenir ve mevcut bir-kez-baştan-üret döngüsü çalışır. Dönüş (klasor, post, gorsel, hatalar, skor). Çağıranlar (sunucu.Kisisel.uret, main.calis) güncellenir. Skor exception'ı yakalanmaz; skorsuz post asla paylaşılmaz. Haber metni uret'in döndürdüğü değerden alınır (yeniden arama yapma).
6. prompts/10_saat_sec.md (yeni, Türkçe): {{GUN}}, {{ADAYLAR}}. Türkiye'deki KOBİ sahiplerine kişisel profilden B2B paylaşım; o gün için yalnız verilen adaylardan en yüksek etkileşimi alanı seç; son 12 ayın büyük örneklemli çalışmalarına dayan; cevap tam iki satır: "SAAT: HH:MM" ve "GEREKCE: <tek Türkçe cümle, kaynak adıyla>".
7. main.en_iyi_saat(gun: date) -> tuple[str, str] | None: anahtar yoksa çağrı yapmadan None; saat ADAY_SAATLER dışındaysa None; GEREKCE en çok 160 karakter; her exception None ve kayda yalnız type(exc).__name__. Kayıt: "Saat kararı: <gün> <saat> (<gerekçe>)" ya da "Saat kararı yapılamadı, yedek saat kullanılıyor".
8. sunucu.adim "uretim": post hatasız hazırlanınca, planli'ya geçmeden önce en_iyi_saat(<paylasim tarihi>); varsa s["paylasim"] aynı günün seçilen saati ve s["saat_gerekce"]; yoksa 13:00 kalır. s["skor"] kaydedilir. Geç kalma ve hemen paylaşma kuralları aynen.
9. Kisisel.onizle: mevcut başlık + yeni satırda "Kalite skoru: <s>/10" + varsa "Saat seçimi: <gerekçe>".
10. sunucu.gecis: asama "bitti" ise sonraki her açılışta sonraki(simdi, hat.gunler) ile yeniden hesaplanır; değiştiyse yazılır, main.log("Takvim güncellendi: <yeni>"). Eski "paylaşım günleri değişti" dalının yerine geçer. Diğer aşamalar değişmez.
11. README.md yeni akışı anlatır; PLAN_orkeflow_otomatik.md başına: "Takvim, saat ve kalite kapısı PLAN_paylasim_saatleri.md ile değişti."
12. Tek yerel git commit (Türkçe kısa mesaj). GitHub'a gönderme canlıya almadan sonra.

## Scope
- Work only in: Projeler/Linkedin_Otomasyon/ — config.py, main.py, sunucu.py, prompts/10_saat_sec.md (yeni), prompts/11_kalite_skoru.md (yeni), test_sunucu.py, test_sirket.py, .env.example, README.md, PLAN_orkeflow_otomatik.md.
- Do NOT touch: .env, master.env, hesap bilgileri, sirket.py, linkedin.py, linkedin_yetki.py, telegram_onay.py, mevcut prompts/ dosyaları, Railway değişkenleri (canlıya alma adımı hariç, onayla).

## Constraints
- Only make changes directly requested. Etkileşim okuma, LinkedIn izin başvurusu, gün bazlı saat tablosu, kullanıcıya soru, yeni bağımlılık, müşteri içeriği kodunu silme YOK.
- Seçilen saat MUST be one of ADAY_SAATLER. Skoru KALITE_ESIGI altında olan ya da skorlanamayan post NEVER paylaşılmaz.
- Belirsiz LinkedIn gönderimini otomatik tekrarlamama ve hata mesajında yalnız type(exc).__name__ yazma kuralları aynen kalır.
- Mevcut üsluba uy: Türkçe adlar, kısa fonksiyonlar, az yorum. Testler dış servise bağlanmaz.
- Yerelde main.py'ı --deneme olmadan NEVER çalıştırma (gerçek paylaşım yapar). Yerel Windows görevini açma.

## Acceptance Criteria
- [ ] python -m unittest test_sunucu test_sirket -v → hepsi geçer (özetini göster). Müşteri içeriği testleri SIRKET_MOD=acik ile geçmeye devam eder.
- [ ] Testler en az şunları kapsar: Pzt baslat → paylasim T13:00, sonraki Per T08:00; Per sonrası sonraki Pzt T08:00; Çar/Cuma üretim yok. gecis: bitti+2026-11-30T05:00, şimdi 2026-11-25 12:00 → 2026-11-26T08:00; planli değişmez. en_iyi_saat: 11:00 → kabul; 22:00 → None; bozuk → None; exception → None; anahtar yok → çağrı yok. Akış: karar 11:00 → T11:00, önizlemede "11:00", "Kalite skoru: 8/10", "Saat seçimi:"; karar None → T13:00. Skor: 8 geçer; 7 tam sınırda geçer; 6 → bir kez baştan üretilir, ikincide 8 → paylaşılır; iki kez 6 → paylaşılmaz ve Telegram mesajında "6/10"; skor exception → paylaşım yok. hatlari_kur: kapali → yalnız Kisisel.
- [ ] python main.py --deneme → bir gerçek üretim (paylaşmaz). Post, görsel yolu, kalite skoru + gerekçe ve en_iyi_saat(date(2026, 11, 26)) sonucunu yazdır.
- [ ] grep: .superpowers/ ve eski PLAN/PROMPT dosyaları hariç projede "05:00" ve "08:30" kalmadı.
- [ ] git diff yalnız Scope'taki dosyaları gösterir.

## Action Boundaries
- Okuma, yerel düzenleme, test, --deneme üretimi ve yerel commit için sormadan ilerle.
- Stop and ask before:
  - Canlıya alma. Önce deneme postunu, görseli, skoru ve seçilen saati kullanıcıya göster. Railway kayıtlarından iki hattın da "bitti" olduğunu doğrula; paylaşım günü 08:00 ile 15:30 arasında GÖNDERME. Onay gelince: Railway'de SIRKET_MOD=kapali yap, sonra proje klasöründen kodu gönder; alt süreçten RAILWAY_TOKEN, RAILWAY_API_TOKEN, RAILWAY_PROJECT_TOKEN ortam değişkenlerini çıkar. İzin verilmezse kullanıcıya şu kısa komutu ver: ! railway up -s linkedin-worker -d. Sonra kayıtta yalnız tek hat için "Sunucu hazır. Sonraki çalışma: ...T08:00:00+03:00" ve tek çalışan olduğunu doğrula, ardından GitHub main'e gönder.
  - Gerçek LinkedIn paylaşımı tetikleyebilecek her çalıştırma.
  - Dosya silme ya da yeni bağımlılık ekleme.
  - --deneme üretimi iki kez üst üste 7 altında skor alırsa (talimat ya da ölçüt sorunu olabilir).
- Aynı test iki düzeltme denemesinden sonra hâlâ kalıyorsa dur ve raporla.

## Progress Evidence
Her ana adımdan sonra tek satır: ✅ <ne bitti>. Her "tamam" iddiası bir test çıktısına, diff'e ya da kayıt satırına dayansın. Sonda kullanıcıya teknik terimsiz kısa özet: yeni takvim, deneme postunun skoru ve nedeni, Perşembe için seçilen saat ve nedeni, testler geçti mi, canlıya alma için onay bekleniyor mu.

## Session Strategy
Continue: bu oturumdaki kararlar ve Railway bilgisi geçerli. Alt ajan kullanma; iş küçük ve tek parça.
