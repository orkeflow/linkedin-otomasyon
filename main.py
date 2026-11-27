"""LinkedIn Otomasyonu: haftanın işletmeleri ilgilendiren AI haberleri > post > Orkeflow görseli > kalite kontrolü > LinkedIn.

Kullanım:
  python main.py            tam akış, onaysız paylaşır
  python main.py --deneme   üretir ve cikti/ klasörüne kaydeder; Telegram ve LinkedIn'e dokunmaz
  python main.py --son      yeniden üretmeden en son postu kontrol edip paylaşır
  python main.py --deneme --tek   tek haber postu üretir, paylaşmaz (takvimde yok)
"""
import base64
import io
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import requests
from openai import OpenAI
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field

import config
import linkedin
import telegram_onay

ai = OpenAI(api_key=config.OPENAI_API_KEY)
# Okurun postta kaldığı süre de dağıtım sinyali; çok kısa post "devamını gör"e tıklatmaz.
SINIR = 1300
TEK_SINIR = 1300
# Pazartesi haftanın listesi, Perşembe tek haberin derin anlatımı: her post aynı kalıpta olmasın.
GUN_TURU = {0: "liste", 3: "tek"}


def gune_gore_tur(gun: date) -> str:
    return GUN_TURU.get(gun.weekday(), "liste")


def ilk_satir(post: str) -> str:
    return next((s.strip() for s in post.strip().splitlines() if s.strip()), "")


def log(mesaj: str) -> None:
    satir = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {mesaj}"
    print(satir, flush=True)
    # Zamanlanmış koşularda ekran yok; iz kayıt dosyasında kalsın.
    config.CIKTI.mkdir(exist_ok=True)
    with open(config.CIKTI / "kayit.log", "a", encoding="utf-8") as f:
        f.write(satir + "\n")


def sohbet(model: str, kullanici: str) -> str:
    cevap = ai.chat.completions.create(model=model, messages=[{"role": "user", "content": kullanici}])
    return cevap.choices[0].message.content.strip()


HEDEF_HABER = 6  # yazar bunların arasından 5'ini seçer


def perplexity_ara(istek: str, yakinlik: str = "week") -> str:
    r = requests.post("https://api.perplexity.ai/v1/responses", timeout=300,
                      headers={"Authorization": f"Bearer {config.PERPLEXITY_API_KEY}"},
                      json={"effort": config.PERPLEXITY_EFFORT, "input": istek,
                            "tools": [{"type": "web_search", "filters": {"search_recency_filter": yakinlik}}]})
    r.raise_for_status()
    return "\n".join(c["text"] for o in r.json()["output"] if o["type"] == "message"
                     for c in o["content"] if c.get("type") == "output_text")


GUN_ADLARI = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def en_iyi_saat(gun: date) -> tuple[str, str] | None:
    """Paylaşım saatini adaylar arasından güncel araştırmayla seçer. None: yedek saat kullanılır."""
    if not config.PERPLEXITY_API_KEY:
        return None
    try:
        cevap = perplexity_ara(config.prompt("saat_sec", GUN=GUN_ADLARI[gun.weekday()],
                                             ADAYLAR=", ".join(config.ADAY_SAATLER)), "year")
    except Exception as exc:
        # Hata adresi anahtar taşıyabilir; yalnız türü yazılır.
        log(f"Saat kararı yapılamadı ({type(exc).__name__}), yedek saat kullanılıyor")
        return None
    saat = re.search(r"SAAT:\s*(\d{1,2}:\d{2})", cevap)
    saat = saat.group(1).zfill(5) if saat else None
    if saat not in config.ADAY_SAATLER:
        log("Saat kararı yapılamadı, yedek saat kullanılıyor")
        return None
    gerekce = re.search(r"GEREKCE:\s*(.+)", cevap)
    gerekce = re.sub(r"\[[\w:]*\d+\]", "", gerekce.group(1)).strip() if gerekce else ""  # [1], [web:2]
    if len(gerekce) > 160:
        gerekce = gerekce[:160].rsplit(" ", 1)[0] + "..."
    log(f"Saat kararı: {GUN_ADLARI[gun.weekday()]} {saat} ({gerekce})")
    return saat, gerekce


class Skor(BaseModel):
    skor: int = Field(ge=1, le=10)
    gerekce: str


def kalite_skoru(post: str, haberler: str) -> tuple[int, str]:
    """10 üzerinden kalite skoru. Okunamayan cevap hata verir; skorsuz post paylaşılmaz."""
    cevap = ai.beta.chat.completions.parse(
        model=config.MODEL_YAZAR, response_format=Skor,
        messages=[{"role": "user", "content": config.prompt("kalite_skoru", POST=post, HABERLER=haberler)}])
    sonuc = cevap.choices[0].message.parsed
    if sonuc is None:
        raise ValueError("Kalite skoru okunamadı")
    log(f"Kalite skoru: {sonuc.skor}/10 ({sonuc.gerekce})")
    return sonuc.skor, sonuc.gerekce.strip()


def skor_hatasi(skor: int, gerekce: str) -> str | None:
    return f"Kalite skoru {skor}/10: {gerekce}" if skor < config.KALITE_ESIGI else None


def openai_ara(istek: str) -> str:
    return ai.responses.create(model=config.MODEL_ARASTIRMA, input=istek,
                               tools=[{"type": "web_search_preview"}]).output_text


def haberleri_bul() -> str:
    """Perplexity ile arar, eksik kalırsa OpenAI ile tamamlar. Eleme sonrası kalanı sayar."""
    bugun = date.today()
    istek = config.prompt("arastirma", TARIH=bugun.isoformat(),
                          BASLANGIC=(bugun - timedelta(days=7)).isoformat())
    aramalar = ([("Perplexity", perplexity_ara)] if config.PERPLEXITY_API_KEY else []) + [("OpenAI", openai_ara)] * 2
    bulunan, gorulen = [], []
    for deneme, (ad, ara) in enumerate(aramalar, 1):
        ek = ("\n\nAlready found, do not repeat these events; find different ones:\n"
              + "\n".join(gorulen)) if gorulen else ""
        try:
            metin = ara(istek + ek)
        except Exception as exc:
            # Hata adresi anahtar taşıyabilir; yalnız türü yazılır.
            log(f"{ad} araması hata verdi: {type(exc).__name__}")
            continue
        yeni = maddelere_bol(son_haftaya_suz(metin, bugun - timedelta(days=7)))
        gorulen += [m.splitlines()[0] for m in yeni]
        bulunan += maddelere_bol(tekrarlari_ayikla("\n\n".join(yeni))) if yeni else []
        log(f"{ad}: {len(yeni)} güncel haber, elemeden sonra toplam {len(bulunan)}")
        if len(bulunan) >= HEDEF_HABER:
            break
        if not yeni:
            kaydet(config.CIKTI, f"bos_arastirma_{deneme}.txt", metin)
    if not bulunan:
        raise RuntimeError("Son 7 güne ait yeni haber bulunamadı.")
    # Ayrı aramalardan gelen maddeler sırayla yeniden numaralanır.
    return "\n\n".join(re.sub(r"^\s*\**\d+\.", f"{i}.", m, count=1) for i, m in enumerate(bulunan, 1))


def _tarih(m: str) -> date | None:
    t = re.search(r"Date\W*\s*(\d{4}-\d{2}-\d{2})", m)
    if t:
        return date.fromisoformat(t.group(1))
    t = re.search(r"Date\W*\s*([A-Z][a-z]+ \d{1,2},? \d{4})", m)
    if t:
        for bicim in ("%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y"):
            try:
                return datetime.strptime(t.group(1), bicim).date()
            except ValueError:
                pass
    return None


SAYFA_YOLU = re.compile(r"/(authors?|tags?|topics?|category|section|lists?|directory|wiki)(/|$)", re.I)


def kaynak_haber_mi(m: str) -> bool:
    """Kaynak linki yoksa ya da yazar/etiket/ana sayfaya gidiyorsa madde haber sayılmaz."""
    url = re.search(r"https?://[^\s)\]]+", m.split("Source", 1)[-1])
    if not url:
        return False
    yol = urlsplit(url.group(0)).path
    son = yol.strip("/").split("/")[-1]
    # Haber linkinin son parçası ya başlık (kelime-kelime-kelime) ya da numaralı kimliktir.
    return (son.count("-") >= 2 or len(re.findall(r"\d", son)) >= 4) and not SAYFA_YOLU.search(yol)


def maddelere_bol(metin: str) -> list[str]:
    return [m.strip() for m in re.split(r"\n(?=\s*\**\d+\.\s)", "\n" + metin.strip()) if m.strip()]


def son_haftaya_suz(metin: str, baslangic: date) -> str:
    """Model eski haber de döndürebiliyor; tarihi pencere dışında kalan maddeleri atar."""
    kalan = [m for m in maddelere_bol(metin) if (t := _tarih(m)) and t >= baslangic and kaynak_haber_mi(m)]
    return "\n\n".join(kalan)


def insanlastir(post: str, sinir: int = SINIR) -> str:
    """Humanizer kurallarıyla (prompts/insan_kurallari.md) yapay zeka kalıplarını ayıklar, söyleneni
    değiştirmez. Olmazsa post aynen kalır; paylaşım bu adım yüzünden durmaz."""
    try:
        cevap = sohbet(config.MODEL_YAZAR, config.prompt(
            "insanlastir", KURALLAR=config.prompt("insan_kurallari"), POST=post, SINIR=str(sinir)))
    except Exception as exc:
        log(f"Post elden geçirilemedi: {type(exc).__name__}")
        return post
    kaliplar = re.search(r"<kaliplar>(.*?)</kaliplar>", cevap, re.S)
    son = re.search(r"<son_post>(.*?)</son_post>", cevap, re.S)
    if not (son and son.group(1).strip()):
        log("Post elden geçirilemedi: cevap biçimi bozuk")
        return post
    satirlar = [s.strip() for s in (kaliplar.group(1) if kaliplar else "?").splitlines() if s.strip()]
    log("Elden geçirildi; bulunan kalıplar: " + " | ".join(satirlar))
    return son.group(1).strip()


# Model ara sıra "ğ"yi düz "g" yazıyor (olacagını, hazırladıgı). Yalnız küçük harfli kelimelerde,
# ğ'nin zorunlu olduğu ekler ve sık kökler düzeltilir; büyük harfli marka adlarına dokunulmaz.
GSIZ_EK = re.compile(r"(?<=\w{2})(aca|ece|[dt][ıiuü])g(?=[aeıioöuü])")
GSIZ_KOK = {"degil": "değil", "dogru": "doğru", "sagl": "sağl", "bagl": "bağl", "yogun": "yoğun", "egitim": "eğitim"}


def turkce_duzelt(metin: str) -> str:
    def kelime(m):
        k = m.group(0)
        if k != k.lower():
            return k
        for eski, yeni in GSIZ_KOK.items():
            if k.startswith(eski):
                k = yeni + k[len(eski):]
                break
        return GSIZ_EK.sub(r"\1ğ", k)
    return re.sub(r"\w+", kelime, metin)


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


LOGO = config.PROJE / "marka" / "orkeflow-logo-yatay.png"
BOYUT = (1536, 1024)


# Görsel modeli içinde logo olan boş bir tuvalden başlar; düzeni logonun çevresine kurar.
TUVAL_EKI = ("\n\nThe input image is the blank canvas: it already contains the brand logo in the top-left corner. "
             "Keep that logo exactly as it is and design the whole layout around it; nothing may touch or overlap "
             "the logo, and the header block must start below the logo.")


def tuval() -> bytes:
    zemin = Image.new("RGBA", BOYUT, ZEMIN + (255,))
    zemin.alpha_composite(_logo(), (LOGO_BOSLUK, LOGO_BOSLUK))
    cikti = io.BytesIO()
    zemin.convert("RGB").save(cikti, "PNG")
    return cikti.getvalue()


def gorsel_ciz(talimat: str) -> bytes:
    sonuc = ai.images.edit(model=config.MODEL_GORSEL, image=("tuval.png", tuval(), "image/png"),
                           prompt=talimat + TUVAL_EKI, size=f"{BOYUT[0]}x{BOYUT[1]}", quality="high")
    return logo_bas(base64.b64decode(sonuc.data[0].b64_json))


ZEMIN = (250, 247, 242)  # #FAF7F2
LOGO_GENISLIK, LOGO_BOSLUK = 320, 36


def _logo() -> Image.Image:
    logo = Image.open(LOGO).convert("RGBA")
    return logo.resize((LOGO_GENISLIK, round(logo.height * LOGO_GENISLIK / logo.width)), Image.LANCZOS)


def logo_bas(png: bytes, temizle: int = 8) -> bytes:
    """Modelin yeniden çizdiği logoyu zemin rengiyle örter, gerçek Orkeflow logosunu
    (amblem + orkeflow.com) sol üst köşeye basar."""
    zemin = Image.open(io.BytesIO(png)).convert("RGBA")
    logo = _logo()
    kutu = (LOGO_BOSLUK - temizle, LOGO_BOSLUK - temizle,
            LOGO_BOSLUK + logo.width + temizle, LOGO_BOSLUK + logo.height + temizle)
    # Örtü rengi kutunun hemen çevresindeki zeminden alınır; sabit renk açık bir leke bırakır.
    cevre = [zemin.getpixel((x, y))[:3] for x in range(kutu[0] - 6, kutu[2] + 6, 3)
             for y in range(kutu[1] - 6, kutu[3] + 6, 3)
             if not (kutu[0] <= x <= kutu[2] and kutu[1] <= y <= kutu[3])]
    renk = tuple(sorted(p[i] for p in cevre)[len(cevre) // 2] for i in range(3))
    ImageDraw.Draw(zemin).rectangle(kutu, fill=renk + (255,))
    zemin.alpha_composite(logo, (LOGO_BOSLUK, LOGO_BOSLUK))
    cikti = io.BytesIO()
    zemin.convert("RGB").save(cikti, "PNG")
    return cikti.getvalue()


def logo_cakisiyor(resim: Image.Image, pay: int = 20, sag: int = 48, oran: float = 0.03) -> bool:
    """Logonun çevresinde (logo pikselleri hariç) zemin renginden belirgin ayrılan piksel çoksa,
    görsel modeli o köşeye bir şey çizmiş demektir."""
    logo = _logo()
    alan = resim.convert("RGB").crop((LOGO_BOSLUK - pay, LOGO_BOSLUK - pay,
                                      LOGO_BOSLUK + logo.width + sag, LOGO_BOSLUK + logo.height + pay))
    maske = Image.new("L", alan.size, 0)
    maske.paste(logo.getchannel("A"), (pay, pay))
    pikseller = [p for p, m in zip(alan.getdata(), maske.getdata()) if m < 10]
    farkli = sum(1 for p in pikseller if sum(abs(a - b) for a, b in zip(p, ZEMIN)) > 60)
    return farkli > len(pikseller) * oran


def madde_sayisi(post: str) -> int:
    return len(re.findall(r"\d️?⃣", post))


def gorsel_hatasi(gorsel: bytes) -> str | None:
    try:
        resim = Image.open(io.BytesIO(gorsel))
        if resim.format != "PNG" or resim.size != BOYUT:
            return f"Görsel {resim.format} {resim.size}, {BOYUT[0]}x{BOYUT[1]} PNG olmalı."
        if logo_cakisiyor(resim):
            return "Görselde logonun yanına yazı ya da şekil binmiş."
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
        if not 2 <= madde <= 3:
            hatalar.append(f"Numaralı madde sayısı {madde}, 2 ile 3 arası olmalı.")
        # Giriş artık serbest; yalnız "N gelişme" diyorsa sayı madde sayısıyla tutmalı.
        giris = re.search(r"(?<![\w-])(\d{1,2})(?![\w-])[^\n]*gelişme", ilk_satir(post))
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
        son = [k for k in json.loads(GECMIS.read_text(encoding="utf-8")) if k["tarih"] >= sinir_tarih]
        if any(k["post"].strip() == post.strip() for k in son):
            hatalar.append("Aynı post son 14 günde paylaşılmış.")
        elif any(ilk_satir(k["post"]).lower() == ilk_satir(post).lower() for k in son):
            hatalar.append("Giriş satırı son 14 gündeki bir postla aynı; her post farklı başlamalı.")
    except (FileNotFoundError, ValueError):
        pass
    return hatalar


GECMIS = config.CIKTI / "paylasilanlar.json"


def onceki_postlar(gun: int = 14, adet: int = 4) -> str:
    """Tekrar seçilmesin diye son paylaşılan postları yazara verilecek metne çevirir."""
    tohum = config.PROJE / "tohum_paylasilanlar.json"
    if not GECMIS.exists() and tohum.exists():
        # Sunucunun ilk koşusu: bilgisayarda paylaşılmış postların kaydını devral.
        GECMIS.parent.mkdir(parents=True, exist_ok=True)
        GECMIS.write_text(tohum.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        kayitlar = json.loads(GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return "(yok)"
    sinir = (datetime.now() - timedelta(days=gun)).isoformat()
    son = [k for k in kayitlar if k["tarih"] >= sinir][-adet:]
    return "\n\n---\n\n".join(f"[{k['tarih'][:10]}]\n{k['post']}" for k in son) or "(yok)"


TEKRAR_SEMASI = {
    "type": "json_schema",
    "json_schema": {"name": "tekrarlar", "strict": True, "schema": {
        "type": "object", "additionalProperties": False, "required": ["tekrar_numaralari"],
        "properties": {"tekrar_numaralari": {"type": "array", "items": {"type": "integer"}}}}},
}


def tekrarlari_ayikla(haberler: str) -> str:
    """Son paylaşılan postlarda zaten anlatılmış haberleri listeden çıkarır."""
    onceki = onceki_postlar()
    if onceki == "(yok)":
        return haberler
    maddeler = maddelere_bol(haberler)
    numarali = "\n\n".join(f"[{i}] {m}" for i, m in enumerate(maddeler, 1))
    sonuc = ai.chat.completions.create(model=config.MODEL_KUCUK, response_format=TEKRAR_SEMASI, messages=[
        {"role": "system", "content": "Haber listesindeki hangi maddelerin, daha önce paylaşılan postlarda "
         "anlatılan olayla aynı olayı anlattığını bul. Aynı şirketin farklı bir haberi tekrar sayılmaz. "
         "Yalnız tekrar olan maddelerin köşeli parantezdeki numaralarını döndür."},
        {"role": "user", "content": f"<onceki_postlar>\n{onceki}\n</onceki_postlar>\n\n"
                                    f"<haber_listesi>\n{numarali}\n</haber_listesi>"}])
    tekrar = set(json.loads(sonuc.choices[0].message.content)["tekrar_numaralari"])
    kalan = [m for i, m in enumerate(maddeler, 1) if i not in tekrar]
    log(f"{len(maddeler) - len(kalan)} haber daha önce paylaşıldığı için çıkarıldı")
    return "\n\n".join(kalan)


def gecmise_ekle(post: str) -> None:
    try:
        kayitlar = json.loads(GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        kayitlar = []
    kayitlar.append({"tarih": datetime.now().isoformat(timespec="seconds"), "post": post})
    GECMIS.parent.mkdir(exist_ok=True)
    GECMIS.write_text(json.dumps(kayitlar[-50:], ensure_ascii=False, indent=1), encoding="utf-8")


def json_yaz(yol, veri) -> None:
    """Yarım yazılmış dosya kalmasın diye önce geçici dosyaya yazar, sonra yerine koyar."""
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    with gecici.open("w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    gecici.replace(yol)


def json_oku(yol) -> dict:
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}


SAKLAMA_GUN = 30  # üretim klasörleri (görsel, metin) bu kadar gün saklanır
KAYIT_SATIR = 3000  # kayit.log en çok bu kadar satır tutar


def eskileri_sil(bugun: date | None = None) -> int:
    """Sunucu diski dolmasın: SAKLAMA_GUN'den eski üretim klasörlerini siler, kayıt dosyasını kısaltır.
    Paylaşım geçmişleri (paylasilanlar.json) ve durum dosyaları korunur. Silinen klasör sayısını döner."""
    import shutil
    sinir = ((bugun or date.today()) - timedelta(days=SAKLAMA_GUN)).isoformat()
    silinen = 0
    for kok in (config.CIKTI, config.CIKTI / "sirket"):
        for k in kok.glob("20??-??-??_*"):
            if k.is_dir() and k.name[:10] < sinir:
                shutil.rmtree(k, ignore_errors=True)
                silinen += 1
    kayit = config.CIKTI / "kayit.log"
    if kayit.exists():
        satirlar = kayit.read_text(encoding="utf-8").splitlines(keepends=True)
        if len(satirlar) > KAYIT_SATIR:
            kayit.write_text("".join(satirlar[-KAYIT_SATIR:]), encoding="utf-8")
    return silinen


def kaydet(klasor, ad: str, icerik) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / ad
    if isinstance(icerik, bytes):
        yol.write_bytes(icerik)
    else:
        yol.write_text(icerik, encoding="utf-8")


def son_uretimi_yukle():
    """En son üretilen postu yeniden üretmeden paylaşmak için diskten okur."""
    klasorler = sorted(k for k in config.CIKTI.glob("20*") if (k / "gorsel.png").exists())
    if not klasorler:
        raise SystemExit("Daha önce üretilmiş bir post yok.")
    k = klasorler[-1]
    oku = lambda ad: (k / ad).read_text(encoding="utf-8")
    log(f"Son üretim yüklendi: {k.name}")
    return k, oku("haberler.txt"), oku("post.txt"), oku("gorsel_prompt.txt"), (k / "gorsel.png").read_bytes()


def calis(deneme: bool, son: bool = False, tur: str = "liste") -> None:
    if not config.OPENAI_API_KEY.startswith("sk-"):
        raise SystemExit("OpenAI anahtarı yok ya da yer tutucu duruyor: .env içine OPENAI_API_KEY yazılmalı.")
    if son:
        klasor, haberler, post, _, gorsel = son_uretimi_yukle()
        tur = (klasor / "tur.txt").read_text(encoding="utf-8") if (klasor / "tur.txt").exists() else "liste"
        hatalar, skor = kalite_kontrol(post, gorsel, tur), None
        if not hatalar:
            skor = kalite_skoru(post, haberler)
            hatalar = [h for h in [skor_hatasi(*skor)] if h]
    else:
        klasor, post, gorsel, hatalar, skor = hazirla(tur)

    if deneme:
        log(f"Deneme bitti, çıktı: {klasor}")
        print("\n" + post + f"\n\n({len(post)} karakter)")
        print("Kalite kontrolü: " + ("geçti" if not hatalar else "; ".join(hatalar)))
        print(f"Kalite skoru: {skor[0]}/10 ({skor[1]})" if skor else "Kalite skoru: yok")
        return
    if hatalar:
        telegram_onay.bilgi("Post kalite kontrolünden geçmedi, paylaşılmadı:\n- " + "\n- ".join(hatalar))
        return
    post_id = linkedin.paylas(post, gorsel)
    gecmise_ekle(post)
    telegram_onay.onizleme(post, gorsel, "LinkedIn'de paylaşıldı ✅")
    log(f"Paylaşıldı: {post_id}")


def hazirla(tur: str = "liste"):
    """Üretir, biçimi denetler, 10 üzerinden puanlar; kalırsa bir kez baştan üretir.
    (klasor, post, gorsel, hatalar, skor) döner; skor (puan, gerekçe), biçim kaldıysa None."""
    for deneme in range(2):
        klasor, haberler, post, _, gorsel = uret(tur)
        hatalar, skor = kalite_kontrol(post, gorsel, tur), None
        if not hatalar:
            skor = kalite_skoru(post, haberler)
            hatalar = [h for h in [skor_hatasi(*skor)] if h]
        if not hatalar:
            return klasor, post, gorsel, [], skor
        log(f"Kalite kontrolü geçmedi ({deneme + 1}/2): " + "; ".join(hatalar))
    return klasor, post, gorsel, hatalar, skor


def uret(tur: str = "liste"):
    """tur 'liste': haftanın AI gelişmeleri; 'tek': haftanın tek önemli AI gelişmesi (takvimde yok)."""
    tek = tur == "tek"
    klasor = config.CIKTI / datetime.now().strftime("%Y-%m-%d_%H%M")

    log("Haftanın AI haberleri aranıyor")
    haberler = haberleri_bul()
    kaydet(klasor, "haberler.txt", haberler)

    log("Post yazılıyor" + (" (tek haber)" if tek else ""))
    post = sohbet(config.MODEL_YAZAR, config.prompt(
        "tek_haber" if tek else "post_yazari", TARIH=date.today().isoformat(), HABERLER=haberler,
        ONCEKI=onceki_postlar()))
    sinir = TEK_SINIR if tek else SINIR
    post = sinira_indir(insanlastir(post, sinir), haberler, sinir)
    if (duzgun := turkce_duzelt(post)) != post:
        log("Düşen ğ harfleri düzeltildi")
        post = duzgun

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
