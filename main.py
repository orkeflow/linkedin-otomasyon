"""LinkedIn Otomasyonu: son AI haberleri (Pazar: yeni blog yazısı) > post > görsel > Telegram onayı > LinkedIn.

Kullanım:
  python main.py            tam akış
  python main.py --deneme   üretir ve cikti/ klasörüne kaydeder; Telegram ve LinkedIn'e dokunmaz
  python main.py --son      yeniden üretmeden en son postu tekrar onaya gönderir
"""
import base64
import json
import re
import sys
from datetime import date, datetime, timedelta

from openai import OpenAI

import config
import linkedin
import telegram_onay

ai = OpenAI(api_key=config.OPENAI_API_KEY)
SINIR = 700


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


HABER_GUNLERI = (0, 2, 4)  # Pazartesi, Çarşamba, Cuma (Pazar blog yoksa haber çıkar)


def pencere_baslangici(bugun: date) -> date:
    """Haberler bir önceki haber gününden bu yana aranır; sabit 7 gün değil.

    Pazartesi > Cuma, Çarşamba > Pazartesi, Cuma > Çarşamba, Pazar > Cuma.
    O gün de dahildir; 05:00'ten sonra çıkan haber kaçmasın. Aynı haber iki kez
    gelirse tekrarlari_ayikla eler.
    """
    for i in range(1, 8):
        gun = bugun - timedelta(days=i)
        if gun.weekday() in HABER_GUNLERI:
            return gun
    return bugun - timedelta(days=7)


def haberleri_bul() -> str:
    bugun = date.today()
    baslangic = pencere_baslangici(bugun)
    istek = config.prompt("arastirma", TARIH=bugun.isoformat(), BASLANGIC=baslangic.isoformat())
    for deneme in range(3):
        cevap = ai.responses.create(model=config.MODEL_ARASTIRMA, input=istek,
                                    tools=[{"type": "web_search_preview"}])
        haberler = son_haftaya_suz(cevap.output_text, baslangic)
        if haberler:
            return haberler
        log(f"Güncel haber çıkmadı, yeniden aranıyor ({deneme + 1}/3)")
        kaydet(config.CIKTI, f"bos_arastirma_{deneme + 1}.txt", cevap.output_text)
    raise RuntimeError(f"Üç denemede de {baslangic} sonrasına ait haber bulunamadı.")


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


def son_haftaya_suz(metin: str, baslangic: date) -> str:
    """Model eski haber de döndürebiliyor; tarihi pencere dışında kalan maddeleri atar."""
    maddeler = re.split(r"\n(?=\s*\**\d+\.\s)", "\n" + metin.strip())
    kalan = [m.strip() for m in maddeler if (t := _tarih(m)) and t >= baslangic]
    log(f"{len(kalan)} güncel haber kaldı")
    return "\n\n".join(kalan)


def sinira_indir(post: str, haberler: str) -> str:
    """Post 700 karakteri aşarsa en çok iki kez kısalttırır."""
    for _ in range(2):
        if len(post) <= SINIR:
            break
        log(f"Post {len(post)} karakter, kısaltılıyor")
        post = sohbet(config.MODEL_YAZAR, config.prompt(
            "metin_revize", HABERLER=haberler, POST=post,
            ISTEK=f"Postu {SINIR} karakterin altına indir. Yapıyı, maddeleri ve sondaki hashtag'leri koru, yalnız cümleleri kısalt."))
    return post


def gorsel_ciz(talimat: str) -> bytes:
    sonuc = ai.images.generate(model=config.MODEL_GORSEL, prompt=talimat,
                               size="1024x1024", quality="high")
    return base64.b64decode(sonuc.data[0].b64_json)


SINIF_SEMASI = {
    "type": "json_schema",
    "json_schema": {"name": "onay_cevabi", "strict": True, "schema": {
        "type": "object", "additionalProperties": False,
        "required": ["etiket", "metin_istegi", "gorsel_istegi"],
        "properties": {
            "etiket": {"type": "string", "enum": ["onay", "metin", "gorsel", "ikisi", "iptal"]},
            "metin_istegi": {"type": "string"},
            "gorsel_istegi": {"type": "string"},
        }}},
}


def cevabi_sinifla(cevap: str) -> dict:
    sonuc = ai.chat.completions.create(
        model=config.MODEL_KUCUK, response_format=SINIF_SEMASI,
        messages=[{"role": "system", "content": config.prompt("siniflandirici")},
                  {"role": "user", "content": cevap}])
    return json.loads(sonuc.choices[0].message.content)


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
    maddeler = [m.strip() for m in re.split(r"\n(?=\s*\**\d+\.\s)", "\n" + haberler.strip()) if m.strip()]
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
    if not kalan:
        raise RuntimeError("Bütün haberler daha önce paylaşılmış; yeni post yok.")
    return "\n\n".join(kalan)


def gecmise_ekle(post: str) -> None:
    try:
        kayitlar = json.loads(GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        kayitlar = []
    kayitlar.append({"tarih": datetime.now().isoformat(timespec="seconds"), "post": post})
    GECMIS.parent.mkdir(exist_ok=True)
    GECMIS.write_text(json.dumps(kayitlar[-50:], ensure_ascii=False, indent=1), encoding="utf-8")


def kaydet(klasor, ad: str, icerik) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / ad
    if isinstance(icerik, bytes):
        yol.write_bytes(icerik)
    else:
        yol.write_text(icerik, encoding="utf-8")


def son_uretimi_yukle():
    """En son üretilen postu yeniden onaya göndermek için diskten okur."""
    klasorler = sorted(k for k in config.CIKTI.glob("20*") if (k / "gorsel.png").exists())
    if not klasorler:
        raise SystemExit("Daha önce üretilmiş bir post yok.")
    k = klasorler[-1]
    oku = lambda ad: (k / ad).read_text(encoding="utf-8")
    log(f"Son üretim yüklendi: {k.name}")
    return k, oku("haberler.txt"), oku("post.txt"), oku("gorsel_prompt.txt"), (k / "gorsel.png").read_bytes()


def calis(deneme: bool, son: bool = False) -> None:
    if not config.OPENAI_API_KEY.startswith("sk-"):
        raise SystemExit("OpenAI anahtarı yok ya da yer tutucu duruyor: .env içine OPENAI_API_KEY yazılmalı.")
    if son:
        klasor, haberler, post, gorsel_prompt, gorsel = son_uretimi_yukle()
    else:
        klasor, haberler, post, gorsel_prompt, gorsel = uret()

    if deneme:
        log(f"Deneme bitti, çıktı: {klasor}")
        print("\n" + post + f"\n\n({len(post)} karakter)")
        return
    onay_dongusu(klasor, haberler, post, gorsel_prompt, gorsel)


def uret():
    klasor = config.CIKTI / datetime.now().strftime("%Y-%m-%d_%H%M")

    log("Son AI haberleri aranıyor")
    haberler = tekrarlari_ayikla(haberleri_bul())
    kaydet(klasor, "haberler.txt", haberler)

    log("Post yazılıyor")
    post = sohbet(config.MODEL_YAZAR, config.prompt(
        "post_yazari", TARIH=date.today().isoformat(), HABERLER=haberler,
        ONCEKI=onceki_postlar()))
    post = sinira_indir(post, haberler)

    log("Görsel talimatı yazılıyor")
    gorsel_prompt = sohbet(config.MODEL_KUCUK, config.prompt("gorsel_prompt", POST=post))

    log("Görsel çiziliyor")
    gorsel = gorsel_ciz(gorsel_prompt)
    kaydet(klasor, "post.txt", post)
    kaydet(klasor, "gorsel_prompt.txt", gorsel_prompt)
    kaydet(klasor, "gorsel.png", gorsel)
    return klasor, haberler, post, gorsel_prompt, gorsel


def blog_uret(yazi: dict):
    """Blog yazısını tanıtan postu hazırlar. uret() ile aynı biçimde döner.

    Haber özeti yerine yazının başlığı, özeti ve linki tutulur; revizede bu kullanılır.
    """
    import blog
    klasor = config.CIKTI / (datetime.now().strftime("%Y-%m-%d_%H%M") + "_blog")
    ozet = f"Blog yazısı: {yazi['baslik']}\nÖzet: {yazi['ozet']}\nLink: {yazi['link']}"
    kaydet(klasor, "haberler.txt", ozet)

    log(f"Blog tanıtımı yazılıyor: {yazi['link']}")
    post = sohbet(config.MODEL_YAZAR, config.prompt(
        "blog_tanitim", BASLIK=yazi["baslik"], OZET=yazi["ozet"], LINK=yazi["link"]))
    if yazi["link"] not in post:
        post = f"{post.rstrip()}\n\nYazının tamamı: {yazi['link']}"

    gorsel_prompt = ""
    gorsel = blog.paylasim_gorseli(yazi["link"])
    if gorsel is None:
        log("Sitenin paylaşım görseli alınamadı, görsel çiziliyor")
        gorsel_prompt = sohbet(config.MODEL_KUCUK, config.prompt("gorsel_prompt", POST=post))
        gorsel = gorsel_ciz(gorsel_prompt)
    kaydet(klasor, "post.txt", post)
    kaydet(klasor, "gorsel_prompt.txt", gorsel_prompt)
    kaydet(klasor, "gorsel.png", gorsel)
    return klasor, ozet, post, gorsel_prompt, gorsel


def onay_dongusu(klasor, haberler: str, post: str, gorsel_prompt: str, gorsel: bytes) -> None:
    for tur in range(config.MAX_REVIZE + 1):
        offset, mesaj_id = telegram_onay.onaya_gonder(post, gorsel, tur)
        log("Telegram'dan cevap bekleniyor")
        buton, cevap = telegram_onay.cevap_bekle(offset, mesaj_id)
        if cevap is None:
            telegram_onay.bilgi("Cevap gelmedi, bu post paylaşılmadı.")
            log("Süre doldu, paylaşılmadı")
            return

        if buton:
            karar = {"etiket": buton,
                     "metin_istegi": cevap if buton in ("metin", "ikisi") else "",
                     "gorsel_istegi": cevap if buton in ("gorsel", "ikisi") else ""}
        else:
            karar = cevabi_sinifla(cevap)
        log(f"Cevap: {karar['etiket']}")
        if karar["etiket"] == "onay":
            post_id = linkedin.paylas(post, gorsel)
            gecmise_ekle(post)
            telegram_onay.bilgi("LinkedIn'de paylaşıldı ✅")
            log(f"Paylaşıldı: {post_id}")
            return
        if karar["etiket"] == "iptal":
            telegram_onay.bilgi("Tamam, bu post paylaşılmadı.")
            log("Kullanıcı iptal etti")
            return
        if tur == config.MAX_REVIZE:
            break

        if karar["etiket"] in ("metin", "ikisi"):
            log("Metin revize ediliyor")
            post = sohbet(config.MODEL_YAZAR, config.prompt(
                "metin_revize", HABERLER=haberler, POST=post,
                ISTEK=karar["metin_istegi"] or cevap))
        if karar["etiket"] in ("gorsel", "ikisi"):
            log("Görsel revize ediliyor")
            gorsel_prompt = sohbet(config.MODEL_YAZAR, config.prompt(
                "gorsel_revize", POST=post, GORSEL_PROMPT=gorsel_prompt,
                ISTEK=karar["gorsel_istegi"] or cevap))
            gorsel = gorsel_ciz(gorsel_prompt)
        kaydet(klasor, f"post_revize{tur + 1}.txt", post)
        kaydet(klasor, f"gorsel_revize{tur + 1}.png", gorsel)

    telegram_onay.bilgi(f"{config.MAX_REVIZE} revize hakkı doldu, post paylaşılmadı.")
    log("Revize hakkı doldu")


if __name__ == "__main__":
    calis(deneme="--deneme" in sys.argv, son="--son" in sys.argv)
