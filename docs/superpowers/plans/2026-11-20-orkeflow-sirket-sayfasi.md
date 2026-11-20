# Orkeflow Şirket Sayfası Hattı ve Çarşamba Tek Haber Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mevcut Railway çalışanına, Orkeflow LinkedIn şirket sayfasına Pzt/Çar/Cum 12:00'de özgün post atan ikinci bir hat eklemek; kişisel profilde Çarşamba postunu tek-haber biçimine çevirmek.

**Architecture:** `sunucu.py` tek süreçte iki "hat" nesnesi (`Kisisel`, `Sirket`) yürütür; aşama makinesi ortak, üretici/paylaşıcı/geçmiş hatta özgüdür. Şirket içeriği yeni `sirket.py` modülünde (konu bankası + bilgi notu + kendi kalite kontrolü) üretilir. Şirket hattı `SIRKET_MOD` (`kapali|onizleme|acik`) ile kapılanır; `acik` dışındaki her değerde asla paylaşmaz.

**Tech Stack:** Python 3.12, openai 1.82.0, requests, Pillow, Telegram Bot API, LinkedIn REST API (`/rest/posts`, `/rest/images`, `/rest/organizationAcls`), Railway.

**Spec:** `docs/superpowers/specs/2026-11-20-orkeflow-sirket-sayfasi-design.md`

**Çalışma dizini:** `C:\Users\secca\Desktop\d\Antigravity\Projeler\Linkedin_Otomasyon` (git deposu, dal `master`). Python: `.venv/Scripts/python.exe`. Testler dış servise bağlanmaz.

## Global Constraints

- Kişisel paylaşım saati `PAYLASIM_SAATI` 08:30, şirket `SIRKET_PAYLASIM_SAATI` 12:00, üretim 05:00, günler Pzt/Çar/Cum, Europe/Istanbul.
- Kişisel `/data/sunucu.json` ve `/data/paylasilanlar.json` biçimi değişmez, geçiş yazılmaz.
- Şirket postu: en çok 900 karakter, `https://orkeflow.com` tam bir kez, fiyat/ücret/indirim yok, yüzde yok, "müşterimiz/müşterilerimiz" yok, teknik terim/araç adı yok, "YZ" yok, uzun tire (—) yok, en çok 3 hashtag, görsel 1024x1024 PNG.
- Kişisel tek haber postu en çok 900 karakter; liste postu kuralları (700, madde sayısı) birebir aynı kalır.
- `SIRKET_MOD` varsayılan `kapali`; yalnız tam olarak `acik` değeri paylaşıma izin verir.
- Belirsiz LinkedIn gönderimi (`yayinlaniyor`) asla otomatik tekrarlanmaz.
- Hata kaydına yalnız `type(exc).__name__` yazılır (URL anahtar taşıyabilir).
- `.env`, `master.env` değerleri okunmaz, yazdırılmaz. Video üretimi eklenmez.
- Kod üslubu: Türkçe adlar, kısa fonksiyonlar, az yorum. Yeni bağımlılık yok.
- Kullanıcıya giden Telegram metinlerinde uzun tire yok.

## Review Focus

- `SIRKET_MOD` yanlış yazılırsa ("ACIK", "açık") şirket hattı önizleme gibi davranmalı, asla paylaşmamalı. Test: Task 5 `test_bilinmeyen_mod_paylasmaz`.
- "Paylaşma" düğmesine paylaşımdan sonra basılırsa durum bozulmamalı, "Zaten paylaşıldı" cevabı gitmeli. Test: Task 5 `test_paylasimdan_sonra_dugme`.
- Bayi alıntısındaki rakamlar ("5 koli") ve "müşterileriniz" kalite kontrolüne takılmamalı (yanlış alarm). Test: Task 3 `test_yanlis_alarm_yok`.
- Telegram güncelleme okuma hata verirse (ör. 409 webhook çakışması) şirket postu yine 12:00'de paylaşılmalı. Test: Task 5 `test_dugme_okuma_hatasi_paylasimi_engellemez`.
- Şirket durumu dosyası yokken ilk açılış hemen üretim yapmamalı, kişisel dosyaya dokunmamalı. Test: Task 5 `test_sirket_ilk_acilis`.

---

### Task 1: LinkedIn paylaşımı yazar ve anahtar alır; şirket ayarları

**Files:**
- Modify: `linkedin.py` (tamamı)
- Modify: `config.py:15-25`
- Create: `test_sirket.py`

**Interfaces:**
- Produces: `linkedin.paylas(metin: str, gorsel: bytes, yazar: str | None = None, anahtar: str | None = None) -> str`; `linkedin._basliklar(anahtar: str | None = None) -> dict`; `config.LI_ORG_CLIENT_ID, LI_ORG_CLIENT_SECRET, LI_ORG_TOKEN, LI_ORG_URN, LI_ORG_SCOPE, SIRKET_MOD, SIRKET_PAYLASIM_SAATI` (str).

- [ ] **Step 1: Write the failing test** — `test_sirket.py` oluştur:

```python
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

import linkedin


def png(boyut=(1024, 1024), renk=(250, 247, 242)):
    cikti = io.BytesIO()
    Image.new("RGB", boyut, renk).save(cikti, "PNG")
    return cikti.getvalue()


class LinkedinTest(unittest.TestCase):
    def paylas(self, **kw):
        cevap = MagicMock(status_code=201, headers={"x-restli-id": "urn:li:share:3"})
        cevap.json.return_value = {"value": {"uploadUrl": "https://yukle", "image": "urn:li:image:1"}}
        with patch.object(linkedin.requests, "post", return_value=cevap) as post, \
                patch.object(linkedin.requests, "put") as put:
            sonuc = linkedin.paylas("metin", b"png", **kw)
        return sonuc, post, put

    def test_sirket_adina_paylasir(self):
        sonuc, post, put = self.paylas(yazar="urn:li:organization:9", anahtar="org-t")
        self.assertEqual(sonuc, "urn:li:share:3")
        yukleme, gonderi = post.call_args_list
        self.assertEqual(yukleme.kwargs["json"]["initializeUploadRequest"]["owner"], "urn:li:organization:9")
        self.assertEqual(gonderi.kwargs["json"]["author"], "urn:li:organization:9")
        self.assertTrue(all(c.kwargs["headers"]["Authorization"] == "Bearer org-t" for c in post.call_args_list))
        self.assertEqual(put.call_args.kwargs["headers"]["Authorization"], "Bearer org-t")

    def test_varsayilan_kisisel(self):
        with patch.object(linkedin.config, "LI_PERSON_URN", "urn:li:person:x"), \
                patch.object(linkedin.config, "LI_TOKEN", "kisi-t"):
            _, post, _ = self.paylas()
        self.assertEqual(post.call_args_list[1].kwargs["json"]["author"], "urn:li:person:x")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer kisi-t")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m unittest test_sirket -v`
Expected: `test_sirket_adina_paylasir` FAIL/ERROR (`paylas() got an unexpected keyword argument 'yazar'`).

- [ ] **Step 3: Implement** — `linkedin.py` içinde `_basliklar` ve `paylas`:

```python
def _basliklar(anahtar: str | None = None) -> dict:
    return {
        "Authorization": f"Bearer {anahtar or config.LI_TOKEN}",
        "LinkedIn-Version": _surum(),
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }
```

```python
def paylas(metin: str, gorsel: bytes, yazar: str | None = None, anahtar: str | None = None) -> str:
    """Varsayılan kişisel profil; şirket sayfası için yazar=org URN, anahtar=org erişim anahtarı."""
    yazar, anahtar = yazar or config.LI_PERSON_URN, anahtar or config.LI_TOKEN
    if not (yazar and anahtar):
        raise RuntimeError("LinkedIn yetkisi yok: önce linkedin_yetki.py çalıştırılmalı.")
    r = requests.post("https://api.linkedin.com/rest/images?action=initializeUpload",
                      headers=_basliklar(anahtar), timeout=30,
                      json={"initializeUploadRequest": {"owner": yazar}})
    r.raise_for_status()
    yukleme = r.json()["value"]
    requests.put(yukleme["uploadUrl"], data=gorsel, timeout=120,
                 headers={"Authorization": f"Bearer {anahtar}"}).raise_for_status()

    r = requests.post("https://api.linkedin.com/rest/posts", headers=_basliklar(anahtar), timeout=30, json={
        "author": yazar,
        "commentary": _kacis(metin),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                         "thirdPartyDistributionChannels": []},
        "content": {"media": {"id": yukleme["image"]}},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    })
    if r.status_code >= 300:
        raise RuntimeError(f"LinkedIn post hatası {r.status_code}: {r.text[:300]}")
    return r.headers.get("x-restli-id", "")
```

`config.py` içinde `LI_PERSON_URN` satırından sonra:

```python
# Orkeflow şirket sayfası: yalnız Community Management API ürünü olan ayrı LinkedIn uygulaması.
LI_ORG_CLIENT_ID = os.getenv("LINKEDIN_ORG_CLIENT_ID", "")
LI_ORG_CLIENT_SECRET = os.getenv("LINKEDIN_ORG_CLIENT_SECRET", "")
LI_ORG_TOKEN = os.getenv("LINKEDIN_ORG_ACCESS_TOKEN", "")
LI_ORG_URN = os.getenv("LINKEDIN_ORG_URN", "")
LI_ORG_SCOPE = os.getenv("LINKEDIN_ORG_SCOPE", "w_organization_social rw_organization_admin")
# kapali: şirket hattı çalışmaz; onizleme: üretir ve Telegram'a gösterir, paylaşmaz; acik: paylaşır.
SIRKET_MOD = os.getenv("SIRKET_MOD", "kapali").strip()
```

ve `GEC_KALMA_SAAT` satırından sonra:

```python
SIRKET_PAYLASIM_SAATI = os.getenv("SIRKET_PAYLASIM_SAATI", "12:00")
```

- [ ] **Step 4: Run tests** — `.venv/Scripts/python.exe -m unittest test_sunucu test_sirket -v` → hepsi PASS (15 eski + 2 yeni).

- [ ] **Step 5: Commit**

```bash
git add linkedin.py config.py test_sirket.py
git commit -m "LinkedIn paylasimi yazar ve anahtar alir, sirket sayfasi ayarlari"
```

---

### Task 2: Kişisel hat: Çarşamba tek haber postu ve AI araçları araması

**Files:**
- Modify: `main.py` (`SINIR` yanı, `sinira_indir`, `kalite_kontrol`, `hazirla`, `uret`, `calis`, `__main__`)
- Modify: `prompts/1_arastirma.md`
- Create: `prompts/2b_tek_haber.md`, `prompts/3b_tek_haber_gorsel.md`
- Test: `test_sunucu.py` (`KaliteTest`)

**Interfaces:**
- Produces: `main.TEK_SINIR = 900`; `main.hazirla(tur: str = "liste") -> (Path, str, bytes, list[str])`; `main.uret(tur: str = "liste") -> (Path, str, str, str, bytes)`; `main.kalite_kontrol(post: str, gorsel: bytes, tur: str = "liste") -> list[str]`; `main.gorsel_hatasi(gorsel: bytes) -> str | None`; `main.sinira_indir(post: str, haberler: str, sinir: int = SINIR, ek: str = "") -> str`. `tur` değerleri: `"liste"`, `"tek"`. Üretim klasörüne `tur.txt` yazılır.

- [ ] **Step 1: Write the failing tests** — `test_sunucu.py` `KaliteTest` sınıfına ekle:

```python
    def test_tek_haber_kalitesi(self):
        tek = ("OpenAI yeni bir model çıkardı.\n\nNe oldu?\nA oldu.\n\nNeden önemli?\nB.\n\n"
               "Siz deneyecek misiniz?\n\n#AI")
        self.assertEqual(w.main.kalite_kontrol(tek, png(), "tek"), [])
        self.assertTrue(w.main.kalite_kontrol(tek, png()))  # liste kuralı numaralı madde ister
        self.assertEqual(w.main.kalite_kontrol(tek + "x" * 750, png(), "tek"), [])
        self.assertTrue(w.main.kalite_kontrol(tek + "x" * 900, png(), "tek"))
        self.assertTrue(w.main.kalite_kontrol(tek.replace("A oldu", "YZ oldu"), png(), "tek"))
        self.assertTrue(w.main.kalite_kontrol(tek, png((512, 512)), "tek"))

    def test_tek_haber_talimatlari(self):
        istekler = []

        def sahte(model, metin):
            istekler.append(metin)
            return "post"
        with patch.object(w.main, "haberleri_bul", return_value="1. X"), \
                patch.object(w.main, "sohbet", side_effect=sahte), \
                patch.object(w.main, "onceki_postlar", return_value="(yok)"), \
                patch.object(w.main, "gorsel_ciz", return_value=png()), \
                patch.object(w.main, "kaydet") as kaydet, patch.object(w.main, "log"):
            w.main.uret("tek")
        self.assertIn("TEK AI gelişmesini", istekler[0])
        self.assertIn("Haftanın Öne Çıkan AI Gelişmesi", istekler[1])
        self.assertIn(("tur.txt", "tek"), [c.args[1:] for c in kaydet.call_args_list])

    def test_arastirma_ai_araclarini_ister_otomasyonu_dislar(self):
        metin = w.main.config.prompt("arastirma", TARIH="2026-11-20", BASLANGIC="2026-11-13")
        self.assertIn("New AI tools", metin)
        self.assertIn("Zapier, n8n, Make", metin)
```

- [ ] **Step 2: Run to verify fail** — `.venv/Scripts/python.exe -m unittest test_sunucu.KaliteTest -v` → 3 yeni test FAIL/ERROR.

- [ ] **Step 3: Implement `main.py`**

`SINIR = 700` satırının altına: `TEK_SINIR = 900`

`sinira_indir` yerine:

```python
def sinira_indir(post: str, haberler: str, sinir: int = SINIR, ek: str = "") -> str:
    """Post sınırı aşarsa en çok iki kez kısalttırır."""
    for _ in range(2):
        if len(post) <= sinir:
            break
        log(f"Post {len(post)} karakter, kısaltılıyor")
        post = sohbet(config.MODEL_YAZAR, config.prompt(
            "metin_revize", HABERLER=haberler, POST=post,
            ISTEK=f"Postu {sinir} karakterin altına indir. Yapıyı, maddeleri ve sondaki hashtag'leri koru, yalnız cümleleri kısalt." + ek))
    return post
```

`kalite_kontrol` yerine (görsel denetimi ayrı fonksiyona alınır, Task 3 kullanır):

```python
def gorsel_hatasi(gorsel: bytes) -> str | None:
    try:
        resim = Image.open(io.BytesIO(gorsel))
        if resim.format != "PNG" or resim.size != (1024, 1024):
            return f"Görsel {resim.format} {resim.size}, 1024x1024 PNG olmalı."
    except Exception:
        return "Görsel açılamadı."
    return None


def kalite_kontrol(post: str, gorsel: bytes, tur: str = "liste") -> list[str]:
    """Onay yerine geçen biçim denetimi. Boş liste: paylaşılabilir. tur: liste ya da tek."""
    hatalar = []
    if not post.strip():
        return ["Post boş."]
    sinir = SINIR if tur == "liste" else TEK_SINIR
    if len(post) > sinir:
        hatalar.append(f"Post {len(post)} karakter, sınır {sinir}.")
    if tur == "liste":
        madde = madde_sayisi(post)
        if madde < 3:
            hatalar.append(f"Numaralı madde sayısı {madde}, en az 3 olmalı.")
        giris = re.search(r"(?<![\w-])(\d{1,2})(?![\w-])", post.strip().splitlines()[0])
        if giris and int(giris.group(1)) != madde:
            hatalar.append(f"Girişte {giris.group(1)} yazıyor ama {madde} madde var.")
    if re.search(r"\bYZ\b", post):
        hatalar.append("Postta 'YZ' geçiyor, 'AI' olmalı.")
    if "—" in post:
        hatalar.append("Postta uzun tire var.")
    if len(re.findall(r"#\w+", post)) > 3:
        hatalar.append("3'ten fazla hashtag var.")
    if hata := gorsel_hatasi(gorsel):
        hatalar.append(hata)
    try:
        sinir_tarih = (datetime.now() - timedelta(days=14)).isoformat()
        if any(k["tarih"] >= sinir_tarih and k["post"].strip() == post.strip()
               for k in json.loads(GECMIS.read_text(encoding="utf-8"))):
            hatalar.append("Aynı post son 14 günde paylaşılmış.")
    except (FileNotFoundError, ValueError):
        pass
    return hatalar
```

`calis` başı ve `hazirla`, `uret`, `__main__` yerine:

```python
def calis(deneme: bool, son: bool = False, tur: str = "liste") -> None:
    if not config.OPENAI_API_KEY.startswith("sk-"):
        raise SystemExit("OpenAI anahtarı yok ya da yer tutucu duruyor: .env içine OPENAI_API_KEY yazılmalı.")
    if son:
        klasor, _, post, _, gorsel = son_uretimi_yukle()
        tur = (klasor / "tur.txt").read_text(encoding="utf-8") if (klasor / "tur.txt").exists() else "liste"
        hatalar = kalite_kontrol(post, gorsel, tur)
    else:
        klasor, post, gorsel, hatalar = hazirla(tur)
```

(`calis` gövdesinin geri kalanı aynen kalır.)

```python
def hazirla(tur: str = "liste"):
    """Üretir ve denetler; kalırsa bir kez baştan üretir. (klasor, post, gorsel, hatalar) döner."""
    for deneme in range(2):
        klasor, _, post, _, gorsel = uret(tur)
        hatalar = kalite_kontrol(post, gorsel, tur)
        if not hatalar:
            return klasor, post, gorsel, []
        log(f"Kalite kontrolü geçmedi ({deneme + 1}/2): " + "; ".join(hatalar))
    return klasor, post, gorsel, hatalar


def uret(tur: str = "liste"):
    """tur 'liste': haftanın AI gelişmeleri; 'tek': haftanın tek önemli AI gelişmesi (Çarşamba)."""
    tek = tur == "tek"
    klasor = config.CIKTI / datetime.now().strftime("%Y-%m-%d_%H%M")

    log("Haftanın AI haberleri aranıyor")
    haberler = haberleri_bul()
    kaydet(klasor, "haberler.txt", haberler)

    log("Post yazılıyor" + (" (tek haber)" if tek else ""))
    post = sohbet(config.MODEL_YAZAR, config.prompt(
        "tek_haber" if tek else "post_yazari", TARIH=date.today().isoformat(), HABERLER=haberler,
        ONCEKI=onceki_postlar()))
    post = sinira_indir(post, haberler, TEK_SINIR if tek else SINIR)

    log("Görsel talimatı yazılıyor")
    gorsel_prompt = sohbet(config.MODEL_KUCUK, config.prompt("tek_haber_gorsel", POST=post) if tek else
                           config.prompt("gorsel_prompt", POST=post, MADDE=str(madde_sayisi(post))))

    log("Görsel çiziliyor")
    gorsel = gorsel_ciz(gorsel_prompt)
    kaydet(klasor, "tur.txt", tur)
    kaydet(klasor, "post.txt", post)
    kaydet(klasor, "gorsel_prompt.txt", gorsel_prompt)
    kaydet(klasor, "gorsel.png", gorsel)
    return klasor, haberler, post, gorsel_prompt, gorsel


if __name__ == "__main__":
    calis(deneme="--deneme" in sys.argv, son="--son" in sys.argv, tur="tek" if "--tek" in sys.argv else "liste")
```

Modül başındaki kullanım notuna satır ekle: `  python main.py --deneme --tek   Çarşamba biçiminde tek haber postu üretir, paylaşmaz`

- [ ] **Step 4: Prompt dosyaları**

`prompts/1_arastirma.md` "What counts" listesinin son maddesinden sonra ekle:

```
- New AI tools and apps that professionals can try right now, launched or opened to the public in this window (with an official announcement or launch page).
```

"What never counts" listesinin son maddesinden sonra ekle:

```
- Business process automation content: workflow automation platforms (Zapier, n8n, Make and similar), automation agencies, "how to automate your business" guides.
```

`Return 8 to 10 items` satırını şununla değiştir:

```
- Return 8 to 10 items, all inside the date window, most important first, so the writer can choose 5. Include at least 2 new AI tools when such launches exist.
```

`prompts/2b_tek_haber.md` oluştur:

```
Sen Türkiye'deki profesyonellere AI gelişmelerini anlatan bir LinkedIn içerik yazarısın. Okurun teknik değil; konuyu ilk kez duyan biri de anlamalı.

Görev: Aşağıdaki haber özetinden bu haftanın en önemli TEK AI gelişmesini seç ve onu derinlemesine anlatan bir post yaz.

Seçim:
- Okurun işini ya da gündelik hayatını en çok etkileyecek gelişmeyi seç: yeni bir model, herkesin deneyebileceği yeni bir AI aracı ya da önemli bir kural kararı. Borsa ve şirket geliri haberi seçme.
- Son paylaşılan postlarda (aşağıda) geçen bir olayı ya da duyuruyu seçme.

Kurallar (hepsi zorunlu):
- Toplam uzunluk en çok 850 karakter (boşluklar, emojiler ve hashtag'ler dahil). Bu sınır kesindir.
- Yapı: haberi tek satırda söyleyen giriş, boş satır, "Ne oldu?" ve altında 2-3 kısa cümle, boş satır, "Neden önemli?" ve altında Türkiye'de çalışan biri için ne anlama geldiğini anlatan 2-3 kısa cümle, boş satır, okurun deneyebileceği ya da dikkat etmesi gereken tek şey (1 cümle), boş satır, okura soru soran 1 kapanış cümlesi, en sonda en çok 3 hashtag.
- Numaralı madde ve 1️⃣ gibi emoji rakam kullanma.
- Özette olmayan bilgi, rakam, tarih ya da şirket ekleme.
- "YZ" yazma, her zaman "AI" yaz. Uzun tire (—) kullanma.
- Orta düzey, günlük Türkçe kullan. Jargonu ya hiç kullanma ya da yarım cümleyle aç. "Heyecan verici", "devrim niteliğinde", "oyunun kurallarını değiştiriyor" gibi kalıpları kullanma.
- Çıktı yalnız paylaşılacak post metnidir. Başlık, açıklama, tırnak, karakter sayısı yazma.

Bugünün tarihi: {{TARIH}}

<haber_ozeti>
{{HABERLER}}
</haber_ozeti>

<son_paylasilan_postlar>
{{ONCEKI}}
</son_paylasilan_postlar>
```

`prompts/3b_tek_haber_gorsel.md` oluştur:

```
Sen gpt-image-2 için görsel talimatı yazan bir art direktörsün.

Görev: Aşağıdaki LinkedIn postuna (haftanın tek bir AI gelişmesini anlatıyor) eşlik edecek tek bir kare görselin talimatını yaz.

Görselin şartları:
- Kare (1:1), minimalist, düz ve modern editoryal tasarım. Tek bir yazı tipi ailesi (temiz, kalın sans-serif).
- Renkler yalnız bunlar, talimatta hex kodlarıyla yaz: düz arka plan sıcak kırık beyaz #FAF7F2; yazılar grafit #1A1A1A; ikonlar, üst etiketin altındaki ince ayırıcı çizgi ve kutuların sol kenarındaki ince vurgu çizgisi turuncu #FF6A00; kutu çerçeveleri açık grafit #3A3A3A. Gradyan, gölge ve başka renk olmasın.
- Düzen, üstten alta: küçük üst etiket "Haftanın Öne Çıkan AI Gelişmesi"; altında ince turuncu ayırıcı çizgi; altında büyük, en çok iki satırlık başlık (haberin kendisi, en çok 7 kelime, postta geçen şirket ya da ürün adıyla); altında alt alta 3 ince çerçeveli yatay kutu, her birinde solda sade, çizgi tarzı turuncu bir ikon ve en çok 4 kelimelik kısa bir nokta.
- 3 nokta postun anlattığı haberden somut şeyler olsun (ne çıktı, kimin işine yarar, neye dikkat). "Yeni Gelişme", "Önemli Adım" gibi genel ifadeler olmasın.
- Görselde yalnız şu yazılar olsun, Türkçe ve harfi harfine: üst etiket, başlık ve 3 nokta. Başka yazı, numara, paragraf ya da hashtag olmasın.
- İçerik başlıktan alttaki düz şeride kadar alanı dengeli doldursun; kutular soldan sağa tüm genişliği (kenar boşlukları hariç) kaplasın.
- Görselin en alttaki yüzde 15'lik şeridi yalnız düz arka plan rengi olsun: orada çizgi, çerçeve, kesikli kutu, yer tutucu ya da başka hiçbir şey olmasın. Talimatta logodan, boş alandan ya da yer tutucudan söz etme; yalnız "bottom 15% is plain background" de.
- Görselde hiçbir logo, amblem, marka adı ya da imza çizilmesin. Gerçek şirket logosu, gerçek insan yüzü olmasın; hiçbir ikon bir şirketin logosuna benzemesin, talimatta bunu açıkça yaz.
- Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü) doğru yazılmalı; talimatta bunu açıkça iste.

Talimatın içinde üst etiketi, başlığı ve 3 noktanın tam metnini sırayla, her birini tırnak içinde yaz; her kutunun ikonunu tek tek adlandır.

Talimatı İngilizce yaz (model İngilizce talimatı daha iyi izler), görselde çıkacak Türkçe yazıları ise tırnak içinde aynen ver. Kompozisyonu üstten alta sırayla anlat: arka plan, üst etiket, başlık, 3 kutu, renkler, alttaki düz şerit.

Çıktı yalnız talimat metnidir, en çok 170 kelime. Başka hiçbir şey yazma.

<linkedin_postu>
{{POST}}
</linkedin_postu>
```

- [ ] **Step 5: Run tests** — `.venv/Scripts/python.exe -m unittest test_sunucu test_sirket -v` → hepsi PASS.

- [ ] **Step 6: Commit**

```bash
git add main.py prompts/1_arastirma.md prompts/2b_tek_haber.md prompts/3b_tek_haber_gorsel.md test_sunucu.py
git commit -m "Kisisel hat: Carsamba tek haber postu, AI araclari aramasi"
```

---

### Task 3: Şirket içerik üreticisi (`sirket.py`) ve talimatları

**Files:**
- Create: `sirket.py`, `prompts/orkeflow_bilgi.md`, `prompts/7_sirket_post.md`, `prompts/8_sirket_gorsel.md`, `prompts/sirket_konular.json`
- Test: `test_sirket.py`

**Interfaces:**
- Consumes: `main.sohbet`, `main.sinira_indir(post, haberler, sinir, ek)`, `main.gorsel_ciz`, `main.kaydet`, `main.log`, `main.gorsel_hatasi`, `main.GECMIS`, `config.prompt`.
- Produces: `sirket.TURLER: dict[int, str]` = `{0: "otomasyon", 2: "siparis_asistani", 4: "ipucu"}`; `sirket.LINK = "https://orkeflow.com"`; `sirket.SINIR = 900`; `sirket.GECMIS: Path`; `sirket.gecmis_oku() -> list[dict]`; `sirket.gecmise_ekle(post: str, konu: str) -> None`; `sirket.konu_sec(tur: str) -> dict` (`{"id","baslik","aci"}`); `sirket.kalite_kontrol(post: str, gorsel: bytes) -> list[str]`; `sirket.uret(tur) -> (Path, dict, str, bytes)`; `sirket.hazirla(tur) -> (Path, dict, str, bytes, list[str])`.

- [ ] **Step 1: Write the failing tests** — `test_sirket.py` içine `import linkedin` satırının altına `import sirket` ekle ve şu sınıfları ekle:

```python
POST = ("Bayileriniz siparişi WhatsApp'tan mı yazıyor?\n\n\"5 koli spagetti, 2 çuval şeker.\"\n\n"
        "Bu mesajı birinin okuyup sisteme girmesi gerekiyor. Müşterileriniz beklemesin.\n\n"
        "✔ Ürünleri listenizle eşleştirir.\n✔ Bayi onaylayınca sipariş kaydolur.\n\n"
        "Konuşalım: https://orkeflow.com\n\n#WhatsApp #Otomasyon")


class SirketTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for p in (patch.object(sirket, "GECMIS", self.root / "sirket.json"),
                  patch.object(sirket.main, "GECMIS", self.root / "kisisel.json")):
            p.start()
            self.addCleanup(p.stop)

    def hatalar(self, post=POST, gorsel=None):
        return sirket.kalite_kontrol(post, gorsel or png())

    def test_temiz_post_gecer(self):
        self.assertEqual(self.hatalar(), [])

    def test_yanlis_alarm_yok(self):
        # Bayi alıntısındaki rakam ve "müşterileriniz" serbest.
        self.assertEqual(self.hatalar(POST.replace("5 koli", "50 koli")), [])

    def test_her_kural_ayri_yakalanir(self):
        kotuler = ["", POST + "x" * 900, POST.replace("https://orkeflow.com", "orkeflow"),
                   POST.replace("Konuşalım:", "Konuşalım https://orkeflow.com"),
                   POST.replace("Konuşalım", "Kurulum 9.900 TL, konuşalım"),
                   POST.replace("Konuşalım", "Fiyat için konuşalım"),
                   POST.replace("Konuşalım", "%40 tasarruf, konuşalım"),
                   POST.replace("Konuşalım", "Müşterilerimiz memnun, konuşalım"),
                   POST.replace("eşleştirir", "API ile eşleştirir"),
                   POST.replace("eşleştirir", "OpenAI ile eşleştirir"),
                   POST.replace("eşleştirir", "veritabanına yazar"),
                   POST.replace("Bu mesajı", "YZ bu mesajı"),
                   POST.replace("Bu mesajı", "Bu mesajı — hep"),
                   POST + " #a #b"]
        for kotu in kotuler:
            with self.subTest(kotu=kotu[-60:]):
                self.assertTrue(self.hatalar(kotu))
        self.assertTrue(self.hatalar(gorsel=png((512, 512))))
        self.assertTrue(self.hatalar(gorsel=b"bozuk"))

    def test_tekrar_iki_hesapta_da_yakalanir(self):
        sirket.main.gecmise_ekle(POST)
        self.assertTrue(self.hatalar())
        sirket.main.GECMIS.unlink()
        sirket.gecmise_ekle(POST, "k1")
        self.assertTrue(self.hatalar())

    def test_konu_secimi_en_eskiyi_secer(self):
        konular = {"ipucu": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}
        def gecmis(*kayit):
            sirket.GECMIS.write_text(json.dumps([{"tarih": t, "konu": k, "post": k} for k, t in kayit]),
                                     encoding="utf-8")
        with patch.object(sirket, "konulari_oku", return_value=konular):
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "a")
            gecmis(("a", "2026-11-06T12:00:00"))
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "b")
            gecmis(("a", "2026-11-06T12:00:00"), ("b", "2026-11-13T12:00:00"), ("c", "2026-11-20T12:00:00"))
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "a")

    def test_konu_bankasi_yeterli(self):
        konular = sirket.konulari_oku()
        self.assertEqual(sorted(konular), ["ipucu", "otomasyon", "siparis_asistani"])
        for tur, liste in konular.items():
            self.assertGreaterEqual(len(liste), 10, tur)
            self.assertTrue(all(k["id"] and k["baslik"] and k["aci"] for k in liste))
        idler = [k["id"] for liste in konular.values() for k in liste]
        self.assertEqual(len(idler), len(set(idler)))

    def test_turler(self):
        self.assertEqual(sirket.TURLER, {0: "otomasyon", 2: "siparis_asistani", 4: "ipucu"})

    def test_uret_dogru_talimatlari_kullanir(self):
        istekler = []

        def sahte(model, metin):
            istekler.append(metin)
            return POST if len(istekler) == 1 else "talimat"
        with patch.object(sirket.config, "CIKTI", self.root), \
                patch.object(sirket.main, "sohbet", side_effect=sahte), \
                patch.object(sirket.main, "gorsel_ciz", return_value=png()), \
                patch.object(sirket.main, "log"):
            klasor, konu, post, gorsel = sirket.uret("siparis_asistani")
        self.assertEqual(post, POST)
        self.assertIn("Bugünün post türü: siparis_asistani", istekler[0])
        self.assertIn(konu["baslik"], istekler[0])
        self.assertIn("WhatsApp Sipariş Asistanı", istekler[0])  # bilgi notu
        self.assertIn("3 adımlık", istekler[1])
        self.assertTrue((klasor / "gorsel.png").exists() and (klasor / "konu.txt").exists())

    def test_hazirla_kalirsa_bir_kez_yeniden_uretir(self):
        with patch.object(sirket, "uret", return_value=(self.root, {"id": "k"}, "", png())) as uret, \
                patch.object(sirket.main, "log"):
            *_, hatalar = sirket.hazirla("ipucu")
        self.assertEqual(uret.call_count, 2)
        self.assertEqual(hatalar, ["Post boş."])
```

- [ ] **Step 2: Run to verify fail** — `.venv/Scripts/python.exe -m unittest test_sirket -v` → `ModuleNotFoundError: No module named 'sirket'`.

- [ ] **Step 3: Implement `sirket.py`**

```python
"""Orkeflow şirket sayfası postu: konu > post > görsel > kalite kontrolü. Paylaşımı sunucu.py yapar.

Kullanım:
  python sirket.py --deneme [--tur otomasyon|siparis_asistani|ipucu]
      üretir, cikti/sirket/ altına kaydeder; Telegram ve LinkedIn'e dokunmaz
"""
import json
import re
import sys
from datetime import date, datetime, timedelta

import config
import main

TURLER = {0: "otomasyon", 2: "siparis_asistani", 4: "ipucu"}  # Pazartesi, Çarşamba, Cuma
SINIR = 900
LINK = "https://orkeflow.com"
GECMIS = config.CIKTI / "sirket_paylasilanlar.json"

YASAKLAR = (
    (re.compile(r"\d[\d.,]*\s*(TL\b|₺|lira)|₺|\b(fiyat|ücret|indirim)", re.I), "fiyat"),
    (re.compile(r"%\s*\d|\d\s*%"), "yüzde"),
    (re.compile(r"müşteri(ler)?imiz", re.I), "uydurma müşteri"),
    (re.compile(r"\b(API|webhook|entegrasyon|veritaban|sunucu|OpenAI|ChatGPT|GPT|Claude|Gemini|Kapso|"
                r"Railway|n8n|Zapier|Python|LLM|algoritma)", re.I), "teknik terim"),
)


def konulari_oku() -> dict:
    return json.loads((config.PROJE / "prompts" / "sirket_konular.json").read_text(encoding="utf-8"))


def gecmis_oku() -> list:
    try:
        return json.loads(GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []


def gecmise_ekle(post: str, konu: str) -> None:
    kayitlar = gecmis_oku() + [{"tarih": datetime.now().isoformat(timespec="seconds"), "konu": konu, "post": post}]
    GECMIS.parent.mkdir(parents=True, exist_ok=True)
    GECMIS.write_text(json.dumps(kayitlar[-100:], ensure_ascii=False, indent=1), encoding="utf-8")


def konu_sec(tur: str) -> dict:
    """Hiç kullanılmamış konuyu, yoksa en uzun süredir kullanılmayanı seçer."""
    son = {}
    for k in gecmis_oku():
        son[k.get("konu")] = max(son.get(k.get("konu"), ""), k["tarih"])
    return min(konulari_oku()[tur], key=lambda k: son.get(k["id"], ""))


def onceki_postlar(adet: int = 4) -> str:
    return "\n\n---\n\n".join(f"[{k['tarih'][:10]}]\n{k['post']}" for k in gecmis_oku()[-adet:]) or "(yok)"


def kalite_kontrol(post: str, gorsel: bytes) -> list[str]:
    """Şirket postunun biçim ve içerik yasakları denetimi. Boş liste: paylaşılabilir."""
    if not post.strip():
        return ["Post boş."]
    hatalar = []
    if len(post) > SINIR:
        hatalar.append(f"Post {len(post)} karakter, sınır {SINIR}.")
    if post.count(LINK) != 1:
        hatalar.append(f"{LINK} linki tam bir kez geçmeli.")
    for kural, ad in YASAKLAR:
        if m := kural.search(post):
            hatalar.append(f"Postta {ad} var: '{m.group(0)}'.")
    if re.search(r"\bYZ\b", post):
        hatalar.append("Postta 'YZ' geçiyor.")
    if "—" in post:
        hatalar.append("Postta uzun tire var.")
    if len(re.findall(r"#\w+", post)) > 3:
        hatalar.append("3'ten fazla hashtag var.")
    if hata := main.gorsel_hatasi(gorsel):
        hatalar.append(hata)
    try:
        kisisel = json.loads(main.GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        kisisel = []
    sinir = (datetime.now() - timedelta(days=60)).isoformat()
    if any(k["tarih"] >= sinir and k["post"].strip() == post.strip() for k in gecmis_oku() + kisisel):
        hatalar.append("Aynı post son 60 günde paylaşılmış.")
    return hatalar


def uret(tur: str):
    klasor = config.CIKTI / "sirket" / datetime.now().strftime("%Y-%m-%d_%H%M")
    konu = konu_sec(tur)
    bilgi = config.prompt("orkeflow_bilgi")
    main.log(f"Orkeflow postu yazılıyor ({tur}): {konu['baslik']}")
    post = main.sohbet(config.MODEL_YAZAR, config.prompt(
        "sirket_post", TUR=tur, KONU=f"{konu['baslik']}: {konu['aci']}", BILGI=bilgi,
        ONCEKI=onceki_postlar(), LINK=LINK))
    post = main.sinira_indir(post, bilgi, SINIR, f" Sondaki {LINK} linkini aynen koru.")
    main.log("Orkeflow görsel talimatı yazılıyor")
    gorsel_prompt = main.sohbet(config.MODEL_KUCUK, config.prompt("sirket_gorsel", POST=post))
    main.log("Orkeflow görseli çiziliyor")
    gorsel = main.gorsel_ciz(gorsel_prompt)
    for ad, icerik in (("konu.txt", json.dumps(konu, ensure_ascii=False)), ("post.txt", post),
                       ("gorsel_prompt.txt", gorsel_prompt), ("gorsel.png", gorsel)):
        main.kaydet(klasor, ad, icerik)
    return klasor, konu, post, gorsel


def hazirla(tur: str):
    """Üretir ve denetler; kalırsa bir kez baştan üretir. (klasor, konu, post, gorsel, hatalar) döner."""
    for deneme in range(2):
        klasor, konu, post, gorsel = uret(tur)
        hatalar = kalite_kontrol(post, gorsel)
        if not hatalar:
            return klasor, konu, post, gorsel, []
        main.log(f"Orkeflow postu kalite kontrolünden geçmedi ({deneme + 1}/2): " + "; ".join(hatalar))
    return klasor, konu, post, gorsel, hatalar


if __name__ == "__main__":
    if "--deneme" not in sys.argv:
        raise SystemExit("Yalnız deneme üretimi yapılır: python sirket.py --deneme [--tur ...]. Paylaşımı sunucu yapar.")
    if not config.OPENAI_API_KEY.startswith("sk-"):
        raise SystemExit("OpenAI anahtarı yok ya da yer tutucu duruyor: .env içine OPENAI_API_KEY yazılmalı.")
    tur = sys.argv[sys.argv.index("--tur") + 1] if "--tur" in sys.argv else TURLER.get(date.today().weekday(), "otomasyon")
    klasor, konu, post, _, hatalar = hazirla(tur)
    main.log(f"Orkeflow denemesi bitti, çıktı: {klasor}")
    print(f"\nKonu: {konu['baslik']}\n\n{post}\n\n({len(post)} karakter)")
    print("Kalite kontrolü: " + ("geçti" if not hatalar else "; ".join(hatalar)))
```

- [ ] **Step 4: Talimat ve veri dosyaları**

`prompts/orkeflow_bilgi.md`:

```
# Orkeflow hakkında doğru bilgiler (postlar yalnız bunlara dayanır)

Orkeflow:
- İşletmelerin her gün elle tekrar ettiği işleri yapay zeka destekli otomasyonla kendiliğinden yürür hale getiren bir ekip.
- Her işletmeye kendi işine göre kurulur; herkese aynı hazır paketi satmaz.
- Önemli adımlarda son karar insanda kalır; sistem kendi başına riskli bir şey yapmaz.
- Web sitesi: https://orkeflow.com

WhatsApp Sipariş Asistanı (toptancılar ve dağıtıcılar için):
- Bayiler siparişi WhatsApp'tan her zamanki gibi serbest yazar ("5 koli spagetti, 2 çuval şeker"). Yeni bir uygulama öğrenmeleri gerekmez.
- Asistan yazılan ürünleri toptancının ürün listesiyle eşleştirir. Emin olamadığı ürünü seçenekli olarak bayiye sorar, tahmin yürütmez.
- Stok ve iskontoyu toptancının listesinden hesaplar, bayiye sipariş özeti gönderir. Bayi "Onayla" düğmesine basınca sipariş numaralı olarak kaydolur.
- "Geçen seferki yağdan 10 koli" gibi mesajlarda bayinin önceki siparişlerine bakar.
- Bayi alışılmışın çok üstünde bir miktar yazarsa önce bayiye teyit sorar. Personel siparişi kontrol edip düzeltebilir ya da reddedebilir. Son kontrol insanda.
- Aynı siparişin iki kez kaydedilmesini engeller.
- Her onaylanan sipariş toptancıya anında bildirilir, gün sonunda o günün özeti hazırlanır.
- Toptancı siparişleri, ürünleri ve bayileri tek sayfalık panelden görür ve yönetir.
- Asistan fiyat ya da teslim sözü uydurmaz; fiyatı ve stoğu toptancının listesinden alır.

Asla yazılmayacaklar:
- Fiyat, ücret, indirim, kampanya.
- Müşteri adı, müşteri sayısı, "müşterimiz", yorum, referans, vaka hikayesi.
- Yüzde, "X saat kazandırır", "X kat hızlı" gibi sonuç rakamları.
- Teknik terim ve araç adı: API, webhook, entegrasyon, veritabanı, sunucu, kod, yapay zeka model adları, OpenAI, Kapso, Railway, n8n, Zapier.
- Bu notta yazmayan bir özellik.
```

`prompts/7_sirket_post.md`:

```
Sen Orkeflow'un LinkedIn şirket sayfası için yazan bir içerik yazarısın. Okur Türkiye'deki küçük ve orta ölçekli işletme sahibi ya da yöneticisi. Teknik değil, meşgul; satış dili görünce kaydırıp geçer.

Bugünün post türü: {{TUR}}

Türler:
- otomasyon: Bir işletmenin her gün elle yaptığı tekrar eden bir işi anlat (aşağıdaki konu). Önce o işin bugün nasıl yapıldığını ve neyi aksattığını göster, sonra otomatiğe bağlanınca işletme sahibinin gününde ne değiştiğini anlat. Nasıl çalıştığını ya da hangi aracın kullanıldığını anlatma; yalnız sonucu anlat.
- siparis_asistani: WhatsApp Sipariş Asistanı'nı toptancının gözünden anlat (aşağıdaki konu). Toptancının yaşadığı derdi tanıdık bir sahneyle göster, asistanın bu derdi nasıl bitirdiğini sade dille anlat. Teknik detay verme.
- ipucu: İşletmelere kendi müşterilerini kazanmak ya da elde tutmak için pratik, hemen uygulanabilir bir ipucu ver (aşağıdaki konu). Postun büyük kısmı ipucunun kendisi olsun. Orkeflow'u yalnız davet cümlesinde, bu işi kendiliğinden yürütmek isteyenlere seslenerek an.

Konu:
{{KONU}}

Kurallar (hepsi zorunlu):
- Toplam en çok 850 karakter (boşluk, emoji ve hashtag dahil). Bu sınır kesindir.
- Yapı: okurun kendini tanıyacağı tek satırlık açılış (soru ya da tanıdık bir sahne), boş satır, 2-3 kısa paragraf ya da en çok 3 madde (maddeler ✔ ile başlar), boş satır, tek cümlelik davet ve aynı satırın sonunda {{LINK}}, boş satır, en sonda en çok 3 hashtag.
- {{LINK}} postta tam bir kez geçer, başka link olmaz.
- Yalnız aşağıdaki bilgi notundaki gerçeklere dayan. Notta olmayan özellik, rakam, müşteri ya da sonuç yazma.
- Fiyat, ücret, indirim yazma. Yüzde ya da "X saat kazandırır" gibi rakam yazma. "Müşterimiz" deme, müşteri hikayesi uydurma.
- Teknik terim ve araç adı kullanma (API, entegrasyon, veritabanı, sunucu, yapay zeka model adları ve benzerleri).
- "YZ" yazma; gerekirse "yapay zeka" yaz. Uzun tire (—) kullanma.
- İnsan gibi yaz: kısa cümle, günlük Türkçe, okura "siz" diye hitap et. "Devrim", "oyunun kurallarını değiştiriyor", "heyecan verici" gibi kalıplar kullanma.
- Son Orkeflow postlarındaki açılış cümlesini, sahneyi ya da örneği tekrar etme.
- Çıktı yalnız paylaşılacak post metnidir. Başlık, açıklama, tırnak, karakter sayısı yazma.

<bilgi_notu>
{{BILGI}}
</bilgi_notu>

<son_orkeflow_postlari>
{{ONCEKI}}
</son_orkeflow_postlari>
```

`prompts/8_sirket_gorsel.md`:

```
Sen gpt-image-2 için görsel talimatı yazan bir art direktörsün.

Görev: Aşağıdaki Orkeflow LinkedIn şirket sayfası postuna eşlik edecek tek bir kare görselin talimatını yaz.

Görselin şartları:
- Kare (1:1), minimalist, düz ve modern editoryal tasarım. Tek bir yazı tipi ailesi (temiz, kalın sans-serif).
- Renkler yalnız bunlar, talimatta hex kodlarıyla yaz: düz arka plan sıcak kırık beyaz #FAF7F2; yazılar grafit #1A1A1A; ikonlar, oklar ve vurgu çizgileri turuncu #FF6A00; kutu çerçeveleri açık grafit #3A3A3A. Gradyan, gölge ve başka renk olmasın.
- Düzen: üst kısımda büyük, en çok iki satırlık bir başlık (postun ana fikri, en çok 6 kelime). Altında 3 adımlık bir akış: yukarıdan aşağı dizilmiş 3 ince çerçeveli geniş kutu, aralarında aşağı bakan turuncu oklar. Her kutuda solda sade, çizgi tarzı turuncu bir ikon, yanında en çok 4 kelimelik etiket.
- 3 adım postun anlattığı derdi ve çözümü sırayla özetlesin (örnek: "WhatsApp'tan sipariş" > "Özet ve onay" > "Toptancıya bildirim"). Etiketler postta geçen somut şeyleri adlandırsın; "Verimlilik", "Çözüm" gibi genel kelimeler olmasın.
- Görselde yalnız şu yazılar olsun, Türkçe ve harfi harfine: başlık ve 3 etiket. Başka yazı, numara, paragraf, link ya da hashtag olmasın.
- İçerik başlıktan alttaki düz şeride kadar alanı dengeli doldursun; kutular büyük ve okunaklı olsun, soldan sağa tüm genişliği (kenar boşlukları hariç) kaplasın.
- Görselin en alttaki yüzde 15'lik şeridi yalnız düz arka plan rengi olsun: orada çizgi, çerçeve, kesikli kutu, yer tutucu ya da başka hiçbir şey olmasın. Talimatta logodan, boş alandan ya da yer tutucudan söz etme; yalnız "bottom 15% is plain background" de.
- Görselde hiçbir logo, amblem, marka adı, imza, gerçek şirket logosu, gerçek insan yüzü ya da okunabilir telefon ekranı olmasın.
- Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü) doğru yazılmalı; talimatta bunu açıkça iste.

Talimatın içinde başlığı ve 3 etiketin tam metnini sırayla, her birini tırnak içinde yaz. Her kutunun ikonunu tek tek adlandır (mesaj balonu, onay işareti, zil, takvim, grafik gibi genel bir simge); hiçbir ikon bir şirket logosuna benzemesin, bunu açıkça yaz.

Talimatı İngilizce yaz (model İngilizce talimatı daha iyi izler), görselde çıkacak Türkçe yazıları ise tırnak içinde aynen ver. Kompozisyonu üstten alta sırayla anlat: arka plan, başlık, 3 adımlık akış, renkler, alttaki düz şerit.

Çıktı yalnız talimat metnidir, en çok 170 kelime. Başka hiçbir şey yazma.

<linkedin_postu>
{{POST}}
</linkedin_postu>
```

`prompts/sirket_konular.json`:

```json
{
 "otomasyon": [
  {"id": "teklif-ayni-gun", "baslik": "Teklif isteklerine aynı gün dönüş", "aci": "Formdan ya da e-postadan gelen teklif istekleri yoğun günde bekliyor, bazıları unutuluyor. Otomasyonla her istek geldiği anda kayda girer, ilgili kişiye düşer ve müşteriye aynı gün dönülür."},
  {"id": "randevu-hatirlatma", "baslik": "Randevu hatırlatma", "aci": "Müşteriler randevuyu unutuyor, boş kalan saatler kayıp. Randevudan önce kendiliğinden hatırlatma gider, müşteri tek dokunuşla onaylar ya da erteler."},
  {"id": "odeme-takibi", "baslik": "Ödeme ve fatura takibi", "aci": "Vadesi gelen ödemeleri takip etmek birinin her hafta listeyi elden geçirmesini gerektiriyor. Vade yaklaşınca nazik bir hatırlatma kendiliğinden gider, ödeme gelince takip kapanır."},
  {"id": "eposta-ayirma", "baslik": "Gelen e-postaları ayırma", "aci": "Genel adrese gelen sipariş, şikayet, iş başvurusu ve teklif aynı kutuda karışıyor. Her e-posta konusuna göre ayrılır ve doğru kişiye gider."},
  {"id": "stok-uyari", "baslik": "Stok azalınca haber", "aci": "Biten ürün ancak müşteri sorunca fark ediliyor. Stok belirlenen seviyenin altına inince ilgili kişiye haber gider."},
  {"id": "haftalik-rapor", "baslik": "Haftalık rapor", "aci": "Pazartesi sabahları birinin farklı yerlerden bilgi toplayıp rapor hazırlaması gerekiyor. Rapor her hafta kendiliğinden hazırlanıp yöneticinin önüne gelir."},
  {"id": "karsilama-mesaji", "baslik": "Yeni müşteriyi karşılama", "aci": "Yeni müşteriye hoş geldin mesajı, ilk bilgiler ve sonraki adım bazen gidiyor bazen unutuluyor. Her yeni müşteriye aynı özenle karşılama kendiliğinden gider."},
  {"id": "basvuru-dagitma", "baslik": "Başvuruları ekibe dağıtma", "aci": "Siteden gelen başvurular tek bir kişinin kutusunda birikiyor, kimin ilgileneceği belirsiz. Başvuru konusuna göre doğru kişiye düşer ve takipte kalır."},
  {"id": "sik-sorular", "baslik": "Sık sorulan sorulara anında cevap", "aci": "Çalışma saati, kargo durumu, adres gibi aynı sorular günde defalarca soruluyor. Bu sorulara anında cevap gider, ekip yalnız gerçekten ilgilenmesi gereken konuşmalara bakar."},
  {"id": "tekrar-siparis", "baslik": "Tekrar sipariş hatırlatma", "aci": "Düzenli alan müşteri bazen sipariş vermeyi unutuyor, satış kaçıyor. Alışık olduğu zaman geldiğinde müşteriye kısa bir hatırlatma gider."},
  {"id": "eksik-evrak", "baslik": "Eksik evrak takibi", "aci": "Müşteriden belge beklerken kimin neyi göndermediği takip edilemiyor. Eksik belge için hatırlatma kendiliğinden gider, tamamlanınca ekibe haber düşer."},
  {"id": "mesai-disi-talep", "baslik": "Mesai dışında gelen talepler", "aci": "Akşam ve hafta sonu gelen talepler pazartesiye kadar cevapsız kalıyor. Talep alınır, müşteriye ne zaman dönüleceği söylenir, sabah ilk iş ekibin önüne gelir."}
 ],
 "siparis_asistani": [
  {"id": "daginik-siparisler", "baslik": "Dağınık WhatsApp siparişleri", "aci": "Siparişler gün boyu farklı bayilerden WhatsApp'a dağınık geliyor, biri hepsini okuyup tek tek sisteme giriyor. Asistan her mesajı sipariş özetine çevirir, bayi onaylayınca kayda girer."},
  {"id": "yanlis-urun", "baslik": "Yanlış ürün, eksik kalem", "aci": "Yoğun saatte benzer isimli ürünler karışıyor ya da bir kalem atlanıyor. Asistan ürünleri listeyle eşleştirir, emin olmadığını bayiye sorar, tahmin yürütmez."},
  {"id": "yogun-sabah", "baslik": "Sabahın yoğun saati", "aci": "Sabah herkes aynı anda sipariş yazıyor, cevaplar gecikiyor, bayi bekliyor. Asistan her bayiye aynı anda cevap verir, özet ve onay hemen gider."},
  {"id": "gecen-seferki", "baslik": "\"Geçen seferki\" siparişi", "aci": "Bayi 'geçen seferki yağdan 10 koli' yazıyor, personel geçmiş siparişleri aramak zorunda kalıyor. Asistan bayinin önceki siparişlerine bakıp doğru ürünü bulur."},
  {"id": "olagan-disi-miktar", "baslik": "Yanlış yazılan miktar", "aci": "Bayi 50 yerine 500 yazıyor, fark edilmezse yanlış sevkiyat çıkıyor. Asistan alışılmışın çok üstündeki miktarı önce bayiye sorar, son kararı personel verir."},
  {"id": "gun-sonu-ozeti", "baslik": "Gün sonu özeti", "aci": "Akşam o gün ne sipariş geldiğini, neyin hazırlanacağını çıkarmak vakit alıyor. Her onaylanan sipariş anında bildirilir, gün sonunda özet hazır gelir."},
  {"id": "stok-iskonto", "baslik": "Stok ve iskonto sorusu", "aci": "Bayi 'var mı, kaça veriyorsun' diye sorup cevap bekliyor. Asistan stok ve iskontoyu toptancının listesinden hesaplayıp özetle birlikte gönderir."},
  {"id": "elle-giris", "baslik": "Personelin elle girişten kurtulması", "aci": "Personelin günü WhatsApp'tan okuyup sisteme yazmakla geçiyor. Sipariş onaylanınca kendiliğinden kayda girer, personel kontrol ve sevkiyata odaklanır."},
  {"id": "mesai-disi-siparis", "baslik": "Mesai dışı sipariş", "aci": "Akşam yazılan sipariş sabaha kadar bekliyor, sabah yığılıyor. Bayi istediği saatte yazar, özetini alır, onaylar; sabah liste hazırdır."},
  {"id": "mukerrer-siparis", "baslik": "Aynı siparişin iki kez girilmesi", "aci": "Bayi mesajı iki kez gönderiyor ya da iki kez onaylıyor, aynı sipariş iki kez hazırlanıyor. Asistan aynı siparişin ikinci kez kaydedilmesini engeller."},
  {"id": "tek-panel", "baslik": "Her şey tek sayfada", "aci": "Siparişler WhatsApp'ta, ürünler bir tabloda, bayi listesi başka yerde. Toptancı siparişleri, ürünleri ve bayileri tek sayfadan görür ve yönetir."},
  {"id": "aliskanlik-degismeden", "baslik": "Bayinin alışkanlığı değişmeden", "aci": "Yeni bir uygulamaya bayileri alıştırmak zor. Bayi WhatsApp'tan her zamanki gibi yazmaya devam eder, değişen yalnız toptancının tarafındaki düzendir."}
 ],
 "ipucu": [
  {"id": "ilk-donus", "baslik": "Talebe hızlı ilk dönüş", "aci": "Bir talep geldiğinde ilk dönen işletme çoğu zaman işi alır. Gelen talebe hızlı ve kısa bir ilk cevap vermenin pratik yolları."},
  {"id": "teklif-takibi", "baslik": "Teklif sonrası takip", "aci": "Teklif gönderip beklemek birçok işi kaçırır. Teklifin ardından ne zaman ve nasıl kibarca takip edileceği."},
  {"id": "yorum-isteme", "baslik": "Memnun müşteriden yorum isteme", "aci": "Memnun müşteri kendiliğinden yorum yazmaz. Doğru anda, kolay bir yolla yorum istemenin yolu."},
  {"id": "eski-musteri", "baslik": "Eski müşteriyi geri çağırma", "aci": "Bir süredir alışveriş yapmayan müşteri unutulmuş değildir, hatırlatılmayı bekler. Kısa ve kişisel bir mesajla geri dönmek."},
  {"id": "hazir-cevap", "baslik": "Sık sorulana hazır cevap", "aci": "Aynı sorulara her seferinde sıfırdan cevap yazmak zaman yiyor ve cevaplar tutarsız oluyor. En sık sorulan sorulara hazır, net cevaplar hazırlamak."},
  {"id": "google-profil", "baslik": "Google işletme profili", "aci": "Müşteri sizi önce haritada arar. İşletme profilinde çalışma saati, fotoğraf ve güncel bilgilerin eksiksiz olması."},
  {"id": "whatsapp-duzen", "baslik": "WhatsApp'ta düzenli cevap", "aci": "WhatsApp'tan gelen mesajlar arada kaybolabiliyor. Hızlı cevaplar, etiketler ve karşılama mesajıyla düzen kurmak."},
  {"id": "referans-isteme", "baslik": "Tavsiye isteme", "aci": "Memnun müşterinin tavsiyesiyle gelen yeni müşteri en kolay kazanılan müşteridir. Tavsiyeyi ne zaman ve nasıl isteyeceğiniz."},
  {"id": "duyuru-zamani", "baslik": "Duyuruyu doğru zamanda yapma", "aci": "Kampanya ya da yenilik duyurusu yanlış saatte görülmüyor. Müşterinin mesajı gerçekten okuyacağı zamanı bulmak."},
  {"id": "musteri-listesi", "baslik": "Müşteri listesini düzenli tutma", "aci": "Müşteri bilgileri telefonda, defterde, e-postada dağınık. Tek bir düzenli liste tutmanın satışa etkisi."},
  {"id": "sikayet-firsat", "baslik": "Şikayeti fırsata çevirmek", "aci": "Şikayete hızlı ve sahiplenen bir cevap müşteriyi kaybetmek yerine bağlayabilir. Şikayete cevap verirken dikkat edilecekler."},
  {"id": "tesekkur-mesaji", "baslik": "Alışverişten sonra teşekkür", "aci": "Satıştan sonra gelen kısa bir teşekkür mesajı müşterinin aklında kalır. Ne zaman ve nasıl gönderileceği."}
 ]
}
```

- [ ] **Step 5: Run tests** — `.venv/Scripts/python.exe -m unittest test_sunucu test_sirket -v` → hepsi PASS.

- [ ] **Step 6: Commit**

```bash
git add sirket.py prompts/orkeflow_bilgi.md prompts/7_sirket_post.md prompts/8_sirket_gorsel.md prompts/sirket_konular.json test_sirket.py
git commit -m "Orkeflow sirket postu ureticisi: konu bankasi, bilgi notu, kalite kontrolu"
```

---

### Task 4: Telegram "Paylaşma" düğmesi

**Files:**
- Modify: `telegram_onay.py` (tamamı)
- Test: `test_sirket.py`

**Interfaces:**
- Produces: `tg.onizleme(metin: str, gorsel: bytes, baslik: str, dugme: tuple[str, str] | None = None) -> None`; `tg.guncellemeler(offset: int) -> list[dict]`; `tg.dugme_cevapla(kimlik: str, metin: str) -> None` (hata fırlatmaz).

- [ ] **Step 1: Write the failing test** — `test_sirket.py` başına `import telegram_onay` ekle, sınıf ekle:

```python
class TelegramTest(unittest.TestCase):
    def test_dugmeli_onizleme(self):
        with patch.object(telegram_onay, "_cagir") as cagir:
            telegram_onay.onizleme("metin", b"g", "baslik", dugme=("Paylaşma", "iptal:x"))
        self.assertEqual(json.loads(cagir.call_args.kwargs["data"]["reply_markup"]),
                         {"inline_keyboard": [[{"text": "Paylaşma", "callback_data": "iptal:x"}]]})

    def test_dugmesiz_onizleme_eskisi_gibi(self):
        with patch.object(telegram_onay, "_cagir") as cagir:
            telegram_onay.onizleme("metin", b"g", "baslik")
        self.assertNotIn("reply_markup", cagir.call_args.kwargs["data"])

    def test_guncellemeler_yalniz_dugme_ister(self):
        with patch.object(telegram_onay, "_cagir", return_value=[]) as cagir:
            self.assertEqual(telegram_onay.guncellemeler(5), [])
        self.assertEqual(cagir.call_args.args[0], "getUpdates")
        self.assertEqual(cagir.call_args.kwargs["data"]["offset"], 5)
        self.assertEqual(json.loads(cagir.call_args.kwargs["data"]["allowed_updates"]), ["callback_query"])

    def test_eski_dugme_cevabi_hata_firlatmaz(self):
        with patch.object(telegram_onay, "_cagir", side_effect=RuntimeError):
            telegram_onay.dugme_cevapla("q", "x")
```

- [ ] **Step 2: Run to verify fail** — `.venv/Scripts/python.exe -m unittest test_sirket.TelegramTest -v` → FAIL/ERROR.

- [ ] **Step 3: Implement** — `telegram_onay.py`:

```python
"""Telegram bilgi verir. Yalnız Orkeflow önizlemesinde 'Paylaşma' düğmesi vardır."""
import json

import requests

import config

API = "https://api.telegram.org/bot{}/{}"


def _cagir(metot: str, **kw):
    r = requests.post(API.format(config.TG_TOKEN, metot), timeout=kw.pop("timeout", 60), **kw)
    veri = r.json()
    if not veri.get("ok"):
        raise RuntimeError(f"Telegram {metot} hatası: {veri.get('description')}")
    return veri["result"]


def onizleme(metin: str, gorsel: bytes, baslik: str, dugme: tuple[str, str] | None = None) -> None:
    """Görseli ve post metnini tek mesajda yollar (açıklama sınırı 1024 karakter). dugme: (yazı, veri)."""
    veri = {"chat_id": config.TG_CHAT_ID, "caption": f"{baslik}\n\n{metin}"[:1024]}
    if dugme:
        veri["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": dugme[0], "callback_data": dugme[1]}]]})
    _cagir("sendPhoto", data=veri, files={"photo": ("gorsel.png", gorsel, "image/png")}, timeout=120)


def bilgi(metin: str) -> None:
    _cagir("sendMessage", data={"chat_id": config.TG_CHAT_ID, "text": metin})


def guncellemeler(offset: int) -> list:
    return _cagir("getUpdates", data={"offset": offset, "timeout": 0,
                                      "allowed_updates": json.dumps(["callback_query"])})


def dugme_cevapla(kimlik: str, metin: str) -> None:
    try:
        _cagir("answerCallbackQuery", data={"callback_query_id": kimlik, "text": metin})
    except Exception:
        pass  # süresi geçmiş düğmeye cevap verilemez; iş akışını etkilemez
```

- [ ] **Step 4: Run tests** — `.venv/Scripts/python.exe -m unittest test_sunucu test_sirket -v` → hepsi PASS.

- [ ] **Step 5: Commit**

```bash
git add telegram_onay.py test_sirket.py
git commit -m "Telegram: Orkeflow onizlemesinde Paylasma dugmesi"
```

---

### Task 5: Sunucu iki hat yürütür

**Files:**
- Modify: `sunucu.py` (tamamı)
- Modify: `test_sunucu.py` (`SunucuTest.setUp` ortak tabana taşınır, yeni sınıf)

**Interfaces:**
- Consumes: `main.hazirla(tur)`, `sirket.hazirla(tur)`, `sirket.TURLER`, `sirket.gecmis_oku`, `sirket.gecmise_ekle(post, konu)`, `linkedin.paylas(metin, gorsel, yazar=, anahtar=)`, `tg.onizleme(..., dugme=)`, `tg.guncellemeler`, `tg.dugme_cevapla`, `config.SIRKET_MOD`, `config.SIRKET_PAYLASIM_SAATI`, `config.LI_ORG_TOKEN`, `config.LI_ORG_URN`.
- Produces: `sunucu.KISISEL`, `sunucu.SIRKET` (hat nesneleri); `yaz(s, yol=None)`, `oku(yol=None)`, `baslat(s, simdi, hat=KISISEL)`, `bitir(s, mesaj, hat=KISISEL)`, `adim(s, hat=KISISEL)`, `gecis(s, hat=KISISEL)`, `dugmeleri_oku(s)`, `ilerlet(hat, s) -> dict`, `tur(hatlar, durumlar, bildirildi, bekle)`, `hatlari_kur() -> list`, `SIRKET_DURUM: Path`.

- [ ] **Step 1: Test tabanını ortaklaştır** — `test_sunucu.py` içinde `class SunucuTest(unittest.TestCase):` satırını ve `setUp`, `saat`, `durum` metotlarını `class Temel(unittest.TestCase):` altına taşı; `class SunucuTest(Temel):` yalnız testleri tutsun. `Temel.setUp` içindeki `self.patches` listesine ekle:

```python
                        patch.object(w, "SIRKET_DURUM", self.root / "sirket_state.json"),
                        patch.object(w.sirket, "GECMIS", self.root / "sirket_gecmis.json"),
                        patch.object(w.tg, "guncellemeler", return_value=[]),
                        patch.object(w.tg, "dugme_cevapla"),
                        patch.object(w.config, "TG_CHAT_ID", "111"),
                        patch.object(w.config, "SIRKET_MOD", "acik"),
```

- [ ] **Step 2: Write the failing tests** — `SunucuTest` içine:

```python
    def test_kisisel_carsamba_tek_haber(self):
        self.saat(an(18, 5, 1))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [])) as hazirla:
            w.adim(self.durum("uretim", "2026-11-18T08:30:00+03:00"))
            hazirla.assert_called_with("tek")
            w.adim(self.durum("uretim", "2026-11-20T08:30:00+03:00"))
            hazirla.assert_called_with("liste")
```

Yeni sınıf:

```python
SIRKET_SAATI = "2026-11-13T12:00:00+03:00"


class SirketHattiTest(Temel):
    def uretim(self):
        return patch.object(w.sirket, "hazirla", return_value=(self.root, {"id": "k1"}, POST, png(), []))

    def dugme(self, data, sohbet="111", kimlik="q1", no=7):
        return {"update_id": no, "callback_query": {"id": kimlik, "data": data,
                                                    "message": {"chat": {"id": int(sohbet)}}}}

    def test_sirket_takvimi(self):
        s = w.baslat({"asama": "bitti", "sonraki": "2026-11-13T05:00:00+03:00"}, an(13, 5), w.SIRKET)
        self.assertEqual(s["paylasim"], SIRKET_SAATI)
        self.assertEqual(s["sonraki"], "2026-11-16T05:00:00+03:00")

    def test_sirket_ilk_acilis(self):
        self.saat(an(13, 6))
        s = w.gecis({}, w.SIRKET)
        self.assertEqual(s, {"asama": "bitti", "sonraki": "2026-11-16T05:00:00+03:00"})
        self.assertEqual(w.oku(w.SIRKET_DURUM), s)
        self.assertFalse(w.DURUM.exists())

    def test_uretim_planlar_ve_dugme_koyar(self):
        self.saat(an(13, 5, 5))
        with self.uretim() as hazirla, patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
            paylas.assert_not_called()
        hazirla.assert_called_once_with("ipucu")
        s = w.oku(w.SIRKET_DURUM)
        self.assertEqual((s["asama"], s["konu"]), ("planli", "k1"))
        self.assertEqual(w.tg.onizleme.call_args.kwargs["dugme"], ("Paylaşma", f"iptal:{SIRKET_SAATI}"))
        self.assertIn("12:00", w.tg.onizleme.call_args.args[2])
        self.assertFalse(w.DURUM.exists())

    def test_onizleme_modu_asla_paylasmaz(self):
        self.saat(an(13, 5, 5))
        with patch.object(w.config, "SIRKET_MOD", "onizleme"), self.uretim(), \
                patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
            self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")
            self.assertIn("Deneme modu", w.tg.onizleme.call_args.args[2])
            self.assertNotIn("dugme", w.tg.onizleme.call_args.kwargs)
            w.adim(self.durum("planli", "2026-11-13T05:00:00+03:00"), w.SIRKET)
            paylas.assert_not_called()
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")

    def test_bilinmeyen_mod_paylasmaz(self):
        self.saat(an(13, 12))
        for mod in ("ACIK", "açık", ""):
            with self.subTest(mod=mod), patch.object(w.config, "SIRKET_MOD", mod), \
                    patch.object(w.main.linkedin, "paylas") as paylas:
                self.assertFalse(w.SIRKET.izinli())
                w.adim(self.durum("planli", SIRKET_SAATI), w.SIRKET)
                paylas.assert_not_called()

    def test_saati_gelince_sirket_adina_paylasir(self):
        self.saat(an(13, 12))
        with patch.object(w.config, "LI_ORG_URN", "urn:li:organization:9"), \
                patch.object(w.config, "LI_ORG_TOKEN", "org-t"), \
                patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:2") as paylas:
            s = self.durum("planli", SIRKET_SAATI)
            s["konu"] = "k1"
            w.adim(s, w.SIRKET)
            w.adim(s, w.SIRKET)
        self.assertEqual(paylas.call_args.kwargs, {"yazar": "urn:li:organization:9", "anahtar": "org-t"})
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")
        self.assertEqual(w.sirket.gecmis_oku()[0]["konu"], "k1")
        self.assertIn("Orkeflow sayfasında paylaşıldı", w.tg.bilgi.call_args.args[0])
        self.assertFalse(w.main.GECMIS.exists())

    def test_paylasma_dugmesi_iptal_eder(self):
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}")]
        w.dugmeleri_oku(self.durum("planli", SIRKET_SAATI))
        d = w.oku(w.SIRKET_DURUM)
        self.assertEqual((d["asama"], d["offset"]), ("bitti", 8))
        w.tg.dugme_cevapla.assert_called_once_with("q1", "İptal edildi.")
        self.saat(an(13, 12))
        with patch.object(w.main.linkedin, "paylas") as paylas:
            w.tur([w.SIRKET], {w.SIRKET: d}, set(), {})
            paylas.assert_not_called()

    def test_yanlis_sohbet_ve_eski_dugme_yok_sayilir(self):
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}", sohbet="999", no=1),
                                           self.dugme("iptal:2026-11-11T12:00:00+03:00", kimlik="q2", no=2)]
        w.dugmeleri_oku(self.durum("planli", SIRKET_SAATI))
        d = w.oku(w.SIRKET_DURUM)
        self.assertEqual((d["asama"], d["offset"]), ("planli", 3))
        w.tg.dugme_cevapla.assert_called_once_with("q2", "Bu önizleme artık geçerli değil.")

    def test_paylasimdan_sonra_dugme(self):
        s = self.durum("bitti", SIRKET_SAATI)
        s["post_id"] = "urn:li:share:2"
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}")]
        w.dugmeleri_oku(s)
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")
        w.tg.dugme_cevapla.assert_called_once_with("q1", "Zaten paylaşıldı.")

    def test_dugme_okuma_hatasi_paylasimi_engellemez(self):
        self.saat(an(13, 12))
        w.tg.guncellemeler.side_effect = RuntimeError("409")
        durumlar = {w.SIRKET: self.durum("planli", SIRKET_SAATI)}
        with patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:2") as paylas:
            w.tur([w.SIRKET], durumlar, set(), {})
        paylas.assert_called_once()
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "yayinlandi")

    def test_sirket_hatasi_kisisel_hatti_durdurmaz(self):
        self.saat(an(13, 8, 30))
        durumlar = {w.SIRKET: self.durum("uretim", SIRKET_SAATI), w.KISISEL: self.durum("planli")}
        bekle = {}
        with patch.object(w.sirket, "hazirla", side_effect=RuntimeError), \
                patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:1"):
            w.tur([w.SIRKET, w.KISISEL], durumlar, set(), bekle)
        self.assertEqual(w.oku()["asama"], "yayinlandi")
        self.assertIn(w.SIRKET, bekle)
        self.assertTrue(w.tg.bilgi.call_args.args[0].startswith("Orkeflow sayfası: "))

    def test_hatlar_moda_gore_kurulur(self):
        with patch.object(w.config, "SIRKET_MOD", "kapali"):
            self.assertEqual(w.hatlari_kur(), [w.KISISEL])
        with patch.object(w.config, "SIRKET_MOD", "onizleme"):
            self.assertEqual(w.hatlari_kur(), [w.KISISEL, w.SIRKET])
        with patch.object(w.config, "LI_ORG_TOKEN", ""):
            self.assertEqual(w.hatlari_kur(), [w.KISISEL])
        self.assertIn("sayfa yetkisi yok", w.tg.bilgi.call_args.args[0])
        with patch.object(w.config, "LI_ORG_TOKEN", "t"), \
                patch.object(w.config, "LI_ORG_URN", "urn:li:organization:9"):
            self.assertEqual(w.hatlari_kur(), [w.KISISEL, w.SIRKET])
```

- [ ] **Step 3: Run to verify fail** — `.venv/Scripts/python.exe -m unittest test_sunucu -v` → yeni testler ERROR (`module 'sunucu' has no attribute 'SIRKET_DURUM'` vb.); eski testler de setUp'taki yeni patch'ler yüzünden ERROR verebilir, beklenen durum.

- [ ] **Step 4: Implement `sunucu.py`** (tamamı):

```python
"""Tek kopyalı, kalıcı durumlu Railway çalışanı. İki hat, onay yok.

Kişisel profil: 05:00 üretir, 08:30'da paylaşır.
Orkeflow sayfası: kişiselden sonra üretir, 12:00'de paylaşır; Telegram'daki 'Paylaşma' düğmesi iptal eder.
SIRKET_MOD tam olarak 'acik' değilse Orkeflow sayfasında hiçbir koşulda paylaşım yapılmaz.
"""
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import config
import main
import sirket
import telegram_onay as tg

SAAT = ZoneInfo("Europe/Istanbul")
DURUM = config.CIKTI / "sunucu.json"
SIRKET_DURUM = config.CIKTI / "sirket.json"
GUNLER = (0, 2, 4)  # Pazartesi, Çarşamba, Cuma
ESKI_ONAY_ASAMALARI = ("hazir", "bekliyor", "karar", "revize")
MAX_URETIM_DENEME = 3
UYARILAN = set()


class Kisisel:
    """Kişisel profil: Çarşamba tek AI haberi, diğer günler haftanın AI gelişmeleri listesi."""
    etiket = ""

    def durum(self):
        return DURUM

    def saat(self):
        return config.PAYLASIM_SAATI

    def uret(self, s):
        tur = "tek" if datetime.fromisoformat(s["paylasim"]).weekday() == 2 else "liste"
        k, post, gorsel, hatalar = main.hazirla(tur)
        return k, post, gorsel, hatalar, {}

    def onizle(self, s, gorsel):
        """Önizlemeyi yollar. False dönerse post paylaşılmaz."""
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        tg.onizleme(s["post"], gorsel, f"Bugünün postu hazır, {saat}'da kendiliğinden paylaşılacak.")
        return True

    def izinli(self):
        return True

    def paylas(self, s):
        return main.linkedin.paylas(s["post"], Path(s["gorsel"]).read_bytes())

    def gecmise_ekle(self, s):
        try:
            gecmis = json.loads(main.GECMIS.read_text(encoding="utf-8"))
        except FileNotFoundError:
            gecmis = []
        if not any(x["post"] == s["post"] for x in gecmis):
            main.gecmise_ekle(s["post"])

    def paylasildi(self):
        return "LinkedIn'de paylaşıldı ✅"


class Sirket(Kisisel):
    etiket = "Orkeflow sayfası: "

    def durum(self):
        return SIRKET_DURUM

    def saat(self):
        return config.SIRKET_PAYLASIM_SAATI

    def uret(self, s):
        tur = sirket.TURLER[datetime.fromisoformat(s["paylasim"]).weekday()]
        k, konu, post, gorsel, hatalar = sirket.hazirla(tur)
        return k, post, gorsel, hatalar, {"konu": konu["id"]}

    def onizle(self, s, gorsel):
        if not self.izinli():
            tg.onizleme(s["post"], gorsel, "Orkeflow sayfası örneği. Deneme modu, paylaşılmayacak.")
            return False
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        tg.onizleme(s["post"], gorsel, f"Orkeflow sayfasının postu hazır, {saat}'da kendiliğinden paylaşılacak. "
                    "İstemiyorsan 'Paylaşma'ya bas.", dugme=("Paylaşma", f"iptal:{s['paylasim']}"))
        return True

    def izinli(self):
        return config.SIRKET_MOD == "acik"

    def paylas(self, s):
        return main.linkedin.paylas(s["post"], Path(s["gorsel"]).read_bytes(),
                                    yazar=config.LI_ORG_URN, anahtar=config.LI_ORG_TOKEN)

    def gecmise_ekle(self, s):
        if not any(x["post"] == s["post"] for x in sirket.gecmis_oku()):
            sirket.gecmise_ekle(s["post"], s.get("konu", ""))

    def paylasildi(self):
        return "Orkeflow sayfasında paylaşıldı ✅"


KISISEL, SIRKET = Kisisel(), Sirket()


def yaz(s, yol=None):
    yol = yol or DURUM
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    with gecici.open("w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    gecici.replace(yol)


def oku(yol=None):
    yol = yol or DURUM
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}


def _saate(gun, metin):
    s, d = map(int, metin.split(":"))
    return gun.replace(hour=s, minute=d, second=0, microsecond=0)


def sonraki(simdi):
    for i in range(8):
        aday = _saate(simdi + timedelta(days=i), config.URETIM_SAATI)
        if aday.weekday() in GUNLER and aday > simdi:
            return aday


def gec_kaldi(s, simdi):
    return simdi > datetime.fromisoformat(s["paylasim"]) + timedelta(hours=config.GEC_KALMA_SAAT)


def bitir(s, mesaj, hat=KISISEL):
    s["asama"] = "bitti"
    yaz(s, hat.durum())
    main.log(hat.etiket + mesaj)
    tg.bilgi(hat.etiket + mesaj)


def baslat(s, simdi, hat=KISISEL):
    """Zamanı gelen üretimi kurar; paylaşım saati planlanan günün saatidir, şimdinin değil."""
    gun = datetime.fromisoformat(s["sonraki"])
    return {"asama": "uretim", "sonraki": sonraki(simdi).isoformat(),
            "paylasim": _saate(gun, hat.saat()).isoformat(), "deneme": 0}


def adim(s, hat=KISISEL):
    asama = s["asama"]
    simdi = datetime.now(SAAT)
    if asama == "uretim":
        if gec_kaldi(s, simdi):
            bitir(s, "Paylaşım saati kaçırıldı, bu post atlandı.", hat)
            return
        if s["deneme"] >= MAX_URETIM_DENEME:
            bitir(s, f"Post {MAX_URETIM_DENEME} denemede üretilemedi, bu post atlandı.", hat)
            return
        s["deneme"] += 1
        yaz(s, hat.durum())  # Hata olursa deneme sayısı korunur; üretim sonsuza dek tekrarlanmaz.
        k, post, gorsel, hatalar, ek = hat.uret(s)
        if hatalar:
            bitir(s, "Post kalite kontrolünden geçmedi, paylaşılmadı:\n- " + "\n- ".join(hatalar), hat)
            return
        s.update(asama="planli", klasor=str(k), post=post, gorsel=str(k / "gorsel.png"), **ek)
        yaz(s, hat.durum())
        if not hat.onizle(s, gorsel):
            s["asama"] = "bitti"
            yaz(s, hat.durum())
    elif asama == "planli":
        if simdi < datetime.fromisoformat(s["paylasim"]):
            return
        if gec_kaldi(s, simdi):
            bitir(s, "Paylaşım saati kaçırıldı, bu post atlandı.", hat)
            return
        if not hat.izinli():
            bitir(s, "Deneme modu açık, post paylaşılmadı.", hat)
            return
        s["asama"] = "yayinlaniyor"
        yaz(s, hat.durum())  # Belirsiz gönderimler otomatik tekrarlanmaz.
        post_id = hat.paylas(s)
        s.update(asama="yayinlandi", post_id=post_id)
        yaz(s, hat.durum())
    elif asama == "yayinlandi":
        hat.gecmise_ekle(s)  # Geçmişte yinelenen kayıt da engellenir.
        link = f"\nhttps://www.linkedin.com/feed/update/{s['post_id']}/" if s.get("post_id") else ""
        bitir(s, hat.paylasildi() + link, hat)
    elif asama == "yayinlaniyor":
        bitir(s, "LinkedIn gönderiminin sonucu belirsiz. Çift paylaşımı önlemek için durduruldu. "
                 "LinkedIn'den kontrol edin.", hat)


def dugmeleri_oku(s):
    """Orkeflow önizlemesindeki 'Paylaşma' düğmesi. Planlı post bekliyorsa iptal eder."""
    hedef, iptal = f"iptal:{s.get('paylasim')}", False
    guncel = tg.guncellemeler(s.get("offset", 0))
    for g in guncel:
        s["offset"] = g["update_id"] + 1
        q = g.get("callback_query") or {}
        if str(q.get("message", {}).get("chat", {}).get("id")) != str(config.TG_CHAT_ID):
            continue
        if q.get("data") == hedef and s["asama"] == "planli":
            iptal, cevap = True, "İptal edildi."
        elif q.get("data") == hedef and s.get("post_id"):
            cevap = "Zaten paylaşıldı."
        else:
            cevap = "Bu önizleme artık geçerli değil."
        tg.dugme_cevapla(q["id"], cevap)
    if iptal:
        bitir(s, "İptal edildi, bugün paylaşım yok.", SIRKET)
    elif guncel:
        yaz(s, SIRKET_DURUM)


def ilerlet(hat, s):
    """Hattı bir adım ilerletir, güncel durumu döner."""
    if hat is SIRKET and SIRKET.izinli():
        try:
            dugmeleri_oku(s)
        except Exception as exc:
            if "dugme" not in UYARILAN:
                main.log(f"Telegram düğmeleri okunamadı: {type(exc).__name__}")
                UYARILAN.add("dugme")
    simdi = datetime.now(SAAT)
    if s["asama"] == "bitti":
        if simdi < datetime.fromisoformat(s["sonraki"]):
            return s
        s = baslat(s, simdi, hat)
        yaz(s, hat.durum())
    elif s["asama"] == "planli" and simdi < datetime.fromisoformat(s["paylasim"]):
        return s
    adim(s, hat)
    return s


def tur(hatlar, durumlar, bildirildi, bekle):
    """Her hattı sırayla ilerletir; bir hattın hatası ötekini durdurmaz."""
    for hat in hatlar:
        if time.monotonic() < bekle.get(hat, 0):
            continue
        try:
            durumlar[hat] = ilerlet(hat, durumlar[hat])
            bildirildi.discard(hat)
        except Exception as exc:
            # requests hataları anahtar içeren URL taşıyabilir. Değeri yazma.
            main.log(f"{hat.etiket}İş hatası: {type(exc).__name__}")
            durumlar[hat] = oku(hat.durum())  # diske en son yazılmış güvenli aşama
            bekle[hat] = time.monotonic() + 60
            if hat not in bildirildi:
                try:
                    tg.bilgi(hat.etiket + "LinkedIn otomasyonunda hata oluştu. Bağlantı ve hesap yetkileri kontrol edilmeli.")
                except Exception:
                    pass
                bildirildi.add(hat)


def hatlari_kur():
    if config.SIRKET_MOD == "kapali":
        return [KISISEL]
    if config.SIRKET_MOD == "acik" and not (config.LI_ORG_TOKEN and config.LI_ORG_URN):
        mesaj = "Orkeflow sayfası açık ama sayfa yetkisi yok, şirket hattı kapalı kaldı."
        main.log(mesaj)
        tg.bilgi(mesaj)
        return [KISISEL]
    return [KISISEL, SIRKET]


def calis():
    config.CIKTI.mkdir(parents=True, exist_ok=True)
    # Railway tek kopya ayarına ek olarak aynı diskte ikinci süreç engellenir.
    import fcntl
    with (config.CIKTI / "sunucu.lock").open("w") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for ad in ("OPENAI_API_KEY", "TG_TOKEN", "TG_CHAT_ID", "LI_TOKEN", "LI_PERSON_URN"):
            if not getattr(config, ad):
                raise RuntimeError(f"Eksik ayar: {ad}")
        hatlar = hatlari_kur()
        durumlar = {hat: gecis(oku(hat.durum()), hat) for hat in hatlar}
        for hat in hatlar:
            main.log(f"{hat.etiket}Sunucu hazır. Sonraki çalışma: {durumlar[hat]['sonraki']}")
        bildirildi, bekle = set(), {}
        while True:
            tur(hatlar, durumlar, bildirildi, bekle)
            time.sleep(15)


def gecis(s, hat=KISISEL):
    """İlk açılış ve onaylı eski sürümden kalan durum için güvenli başlangıç."""
    simdi = datetime.now(SAAT)
    if not s:
        s = {"asama": "bitti", "sonraki": sonraki(simdi).isoformat()}
        yaz(s, hat.durum())
    elif s["asama"] in ESKI_ONAY_ASAMALARI or (s["asama"] == "uretim" and "paylasim" not in s):
        s = {"asama": "bitti", "sonraki": s.get("sonraki") or sonraki(simdi).isoformat()}
        yaz(s, hat.durum())
        main.log("Onay bekleyen eski post kapatıldı")
        tg.bilgi("Onay bekleyen eski post kapatıldı. Bundan sonra paylaşım onaysız ve otomatik.")
    return s


if __name__ == "__main__":
    calis()
```

- [ ] **Step 5: Run tests** — `.venv/Scripts/python.exe -m unittest test_sunucu test_sirket -v` → hepsi PASS (eski 15 dahil).

- [ ] **Step 6: Commit**

```bash
git add sunucu.py test_sunucu.py
git commit -m "Sunucu iki hat yurutur: kisisel 08:30, Orkeflow sayfasi 12:00, Paylasma dugmesi, SIRKET_MOD kapisi"
```

---

### Task 6: Şirket girişi, ayar şablonu, belgeler

**Files:**
- Modify: `linkedin_yetki.py` (tamamı)
- Modify: `.env.example`, `README.md`

**Interfaces:**
- Consumes: `config.LI_ORG_CLIENT_ID/SECRET/SCOPE`, `linkedin._basliklar(anahtar)`, `config.env_yaz`.
- Produces: `python linkedin_yetki.py --sirket` → `.env` içine `LINKEDIN_ORG_ACCESS_TOKEN`, (bulunursa) `LINKEDIN_ORG_URN`.

- [ ] **Step 1: `linkedin_yetki.py`** (tamamı):

```python
"""Tek seferlik LinkedIn girişi. Tarayıcı açılır, onay verilir, anahtar .env'e yazılır.

  python linkedin_yetki.py            kişisel profil (LINKEDIN_CLIENT_ID/SECRET)
  python linkedin_yetki.py --sirket   Orkeflow sayfası (LINKEDIN_ORG_CLIENT_ID/SECRET, ayrı uygulama)

LinkedIn uygulamasının Auth sekmesine yönlendirme adresi olarak şunu ekle:
  http://localhost:8765/callback
Anahtar 60 gün geçerlidir; bitince bu dosyayı yeniden çalıştır.
"""
import secrets
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

import config
import linkedin

YONLENDIRME = "http://localhost:8765/callback"
SIRKET = "--sirket" in sys.argv
durum = secrets.token_urlsafe(16)
gelen = {}


class Karsilayici(BaseHTTPRequestHandler):
    def do_GET(self):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        if q.get("state") == durum:
            gelen.update(q)
            mesaj = "Tamam, bu pencereyi kapatabilirsin."
        else:
            # Eski bir giriş sekmesinden gelen dönüş; yok say, doğru sekmeyi beklemeye devam et.
            mesaj = "Bu eski bir giriş sayfası. Lütfen en son açılan LinkedIn sekmesini kullan."
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(mesaj.encode())

    def log_message(self, *a):
        pass


if SIRKET:
    kimlik, sir, kapsam = config.LI_ORG_CLIENT_ID, config.LI_ORG_CLIENT_SECRET, config.LI_ORG_SCOPE
    eksik = "LINKEDIN_ORG_CLIENT_ID ve LINKEDIN_ORG_CLIENT_SECRET"
else:
    kimlik, sir, kapsam = config.LI_CLIENT_ID, config.LI_CLIENT_SECRET, "openid profile w_member_social"
    eksik = "LINKEDIN_CLIENT_ID ve LINKEDIN_CLIENT_SECRET"
if not (kimlik and sir):
    raise SystemExit(f"Önce {eksik} .env dosyasına yazılmalı.")

adres = "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode({
    "response_type": "code", "client_id": kimlik, "redirect_uri": YONLENDIRME,
    "state": durum, "scope": kapsam})
print("Tarayıcıda LinkedIn girişi açılıyor...")
webbrowser.open(adres)
sunucu = HTTPServer(("localhost", 8765), Karsilayici)
while "code" not in gelen and "error" not in gelen:
    sunucu.handle_request()

if gelen.get("state") != durum or "code" not in gelen:
    raise SystemExit(f"Giriş başarısız: {gelen.get('error_description') or gelen.get('error')}")

r = requests.post("https://www.linkedin.com/oauth/v2/accessToken", timeout=30, data={
    "grant_type": "authorization_code", "code": gelen["code"], "redirect_uri": YONLENDIRME,
    "client_id": kimlik, "client_secret": sir})
r.raise_for_status()
token = r.json()["access_token"]

if SIRKET:
    config.env_yaz("LINKEDIN_ORG_ACCESS_TOKEN", token)
    r = requests.get("https://api.linkedin.com/rest/organizationAcls?q=roleAssignee&state=APPROVED",
                     headers=linkedin._basliklar(token), timeout=30)
    sayfalar = [e.get("organization") or e.get("organizationalTarget") for e in r.json().get("elements", [])
                if e.get("role") in ("ADMINISTRATOR", "CONTENT_ADMINISTRATOR")] if r.ok else []
    if len(sayfalar) == 1:
        config.env_yaz("LINKEDIN_ORG_URN", sayfalar[0])
        print(f"Orkeflow sayfası bağlandı: {sayfalar[0]}")
    else:
        print(f"Sayfa kendiliğinden seçilemedi (durum {r.status_code}, sayfalar {sayfalar}). "
              "LINKEDIN_ORG_URN elle yazılmalı: urn:li:organization:<sayfa numarası>.")
else:
    kim = requests.get("https://api.linkedin.com/v2/userinfo", timeout=30,
                       headers={"Authorization": f"Bearer {token}"}).json()
    config.env_yaz("LINKEDIN_ACCESS_TOKEN", token)
    config.env_yaz("LINKEDIN_PERSON_URN", f"urn:li:person:{kim['sub']}")
    print(f"LinkedIn bağlandı: {kim.get('name', '')}")
```

- [ ] **Step 2: Sözdizimi denetimi** — `.venv/Scripts/python.exe -m py_compile linkedin_yetki.py` → çıktı yok (başarılı). Betik tarayıcı açtığı için çalıştırılmaz.

- [ ] **Step 3: `.env.example`** — `LINKEDIN_PERSON_URN=` satırından sonra ekle:

```
# Orkeflow şirket sayfası: ayrı LinkedIn uygulaması (yalnız Community Management API ürünü)
LINKEDIN_ORG_CLIENT_ID=
LINKEDIN_ORG_CLIENT_SECRET=
# linkedin_yetki.py --sirket doldurur; 60 gün geçerli
LINKEDIN_ORG_ACCESS_TOKEN=
LINKEDIN_ORG_URN=
# Uygulamanın Auth sekmesinde görünen kapsamlar
LINKEDIN_ORG_SCOPE=w_organization_social rw_organization_admin
# kapali: şirket hattı çalışmaz; onizleme: üretir, Telegram'a gösterir, paylaşmaz; acik: paylaşır
SIRKET_MOD=kapali
```

ve `PAYLASIM_SAATI=08:30` satırından sonra: `SIRKET_PAYLASIM_SAATI=12:00`

- [ ] **Step 4: `README.md`** — "Railway çalışanı" bölümünün ikinci paragrafının başına şu paragrafı ekle ve "Kontrol:" satırını güncelle:

```
İki hat çalışır. **Kişisel profil**: Pazartesi ve Cuma "Haftanın AI gelişmeleri" listesi, Çarşamba
haftanın tek önemli AI haberi (`prompts/2b_tek_haber.md`, `prompts/3b_tek_haber_gorsel.md`); 08:30.
**Orkeflow sayfası** (`sirket.py`): Pazartesi otomasyon, Çarşamba WhatsApp Sipariş Asistanı,
Cuma müşteri kazanma ipucu; 12:00 (`SIRKET_PAYLASIM_SAATI`). Konular `prompts/sirket_konular.json`
içinden en uzun süredir kullanılmayan seçilir; tek bilgi kaynağı `prompts/orkeflow_bilgi.md`.
Fiyat, yüzde, uydurma müşteri, teknik terim kalite kontrolünde yakalanır. Önizleme Telegram'a
"Paylaşma" düğmesiyle gelir. `SIRKET_MOD`: `kapali` (varsayılan), `onizleme` (üretir, paylaşmaz),
`acik` (paylaşır). Şirket sayfası ayrı bir LinkedIn uygulaması (yalnız Community Management API)
ve `python linkedin_yetki.py --sirket` girişi ister. Durum `/data/sirket.json`, geçmiş
`/data/sirket_paylasilanlar.json`. Bir hattın hatası ötekini durdurmaz.
Deneme: `python main.py --deneme [--tek]`, `python sirket.py --deneme --tur otomasyon|siparis_asistani|ipucu`.
```

`Kontrol: \`python -m unittest test_sunucu -v\`` → `Kontrol: \`python -m unittest test_sunucu test_sirket -v\``

- [ ] **Step 5: Tüm testler** — `.venv/Scripts/python.exe -m unittest test_sunucu test_sirket -v` → hepsi PASS.

- [ ] **Step 6: Commit**

```bash
git add linkedin_yetki.py .env.example README.md
git commit -m "Orkeflow sayfasi girisi (--sirket), ayar sablonu ve belgeler"
```

---

### Task 7: Örnek üretimi ve kullanıcı onayı (KAPI)

Gerçek OpenAI/Perplexity çağrısı yapar, hiçbir şey paylaşmaz, Telegram'a dokunmaz.

- [ ] **Step 1:** `.venv/Scripts/python.exe main.py --deneme` (liste) ve `.venv/Scripts/python.exe main.py --deneme --tek` (Çarşamba). Her biri ~3-5 dk. Kalite kontrolü "geçti" olmalı.
- [ ] **Step 2:** `.venv/Scripts/python.exe sirket.py --deneme --tur otomasyon`, `--tur siparis_asistani`, `--tur ipucu`. Her biri "geçti" olmalı.
- [ ] **Step 3:** Beş görseli Read ile aç ve denetle: Orkeflow renkleri, amblem sağ altta yazıya binmiyor, Türkçe karakterler doğru, logo/telefon ekranı yok, tek haber ve şirket düzenleri listeden farklı. Bozuk görsel varsa ilgili talimatı düzelt, yeniden üret (aynı tür iki kez üst üste kalırsa DUR, kullanıcıya sor).
- [ ] **Step 4:** Kullanıcıya 2 kişisel + 3 şirket örneğini (metin + görsel) göster. **DUR. Onay ya da düzeltme bekle.** Düzeltme gelirse talimatı değiştir, testleri koş, yeniden üret, yeniden göster.
- [ ] **Step 5:** Talimat değiştiyse commit: `git commit -am "Talimat duzeltmeleri: kullanici geri bildirimi"`.

### Task 8: LinkedIn şirket sayfası başvurusu (kullanıcı yapar)

- [ ] **Step 1:** Kullanıcıya sade, numaralı adımlar ver: (1) developer.linkedin.com'da yeni uygulama aç, adı "Orkeflow Sayfa Paylaşım", LinkedIn sayfası Orkeflow, logo yükle; (2) Settings sekmesinde "Verify" ile sayfa doğrulama linkini al, Orkeflow sayfa yöneticisi olarak onayla; (3) Products sekmesinde yalnız "Community Management API" iste, formu iş e-postası ve orkeflow.com ile doldur; (4) Auth sekmesine `http://localhost:8765/callback` ekle; (5) onay gelince haber ver. `_knowledge/servis_linkleri.json` içinde LinkedIn kaydı varsa onun linkini ver, yoksa alan adını söyle.
- [ ] **Step 2:** Onay gelince Client ID/Secret'ı kullanıcıdan iste, `config.env_yaz` ile `.env`'e yaz (değerleri ekrana basma). Auth sekmesindeki kapsamları sor; varsayılandan farklıysa `.env`'e `LINKEDIN_ORG_SCOPE` yaz.

### Task 9: Canlıya alma, şirket hattı kapalı (KAPI)

- [ ] **Step 1:** Kullanıcıdan canlıya alma onayı iste. **DUR.**
- [ ] **Step 2:** Pzt/Çar/Cum 05:00-08:35 (Europe/Istanbul) içinde değilse gönder. Proje klasöründen, Railway anahtar değişkenleri çıkarılmış ortamla: `env -u RAILWAY_TOKEN -u RAILWAY_API_TOKEN -u RAILWAY_PROJECT_TOKEN railway up --service linkedin-worker --detach`. `SIRKET_MOD` değişkeni yok, varsayılan `kapali`.
- [ ] **Step 3:** Railway loglarında "Sunucu hazır. Sonraki çalışma: ..." satırını, tek dağıtımın SUCCESS olduğunu ve şirket hattı satırı olmadığını doğrula.

### Task 10: Şirket bağlantısı, önizleme, açılış (KAPI)

- [ ] **Step 1:** Kullanıcıyla `.venv/Scripts/python.exe linkedin_yetki.py --sirket` (tarayıcıda Orkeflow sayfa yöneticisi hesabıyla onay). `.env`'de `LINKEDIN_ORG_URN` yoksa kullanıcıdan sayfa yönetim linkindeki numarayı al ve yaz.
- [ ] **Step 2:** Salt okuma testi: `organizationAcls` 200 ve Orkeflow URN'si listede. Erişim anahtarı içgözlem kapsamında `w_organization_social` var.
- [ ] **Step 3:** Railway değişkenleri: `LINKEDIN_ORG_ACCESS_TOKEN`, `LINKEDIN_ORG_URN`, `SIRKET_MOD=onizleme` (değerleri ekrana basmadan, `.env`'den okuyup set-variables). Bir sonraki üretim gününde önizlemenin Telegram'a "Deneme modu" ile geldiğini doğrula.
- [ ] **Step 4:** Kullanıcıdan ilk gerçek Orkeflow paylaşımı için onay iste. **DUR.** Onayla `SIRKET_MOD=acik`; loglarda "Orkeflow sayfası: Sunucu hazır" ve ilk paylaşımda "Orkeflow sayfasında paylaşıldı ✅" + link doğrula.

### Task 11: Kapanış

- [ ] **Step 1:** Hafıza notu `linkedin-otomasyon-canli.md` güncelle (iki hat, saatler, SIRKET_MOD, Community Management uygulaması, 12 ay development tier, org anahtarı 60 gün) ve MEMORY.md satırını güncelle.
- [ ] **Step 2:** Kullanıcıya sade dille değişiklik raporu: ne değişti, test sonuçları, örneklerin yeri, açık kalan adımlar.
