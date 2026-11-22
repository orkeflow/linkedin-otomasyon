"""Kişisel profilde müşteri içeriği: konu > post > görsel > kalite kontrolü. Paylaşımı sunucu.py yapar.

Çarşamba yeni blog yazısının tanıtımı, yoksa sırayla otomasyon ya da ipucu; Cuma iki haftada bir WhatsApp
Sipariş Asistanı, arada otomasyon ya da ipucu. Link postta değil, paylaşımdan sonra ilk yorumda.
(Dosya adı ilk tasarımdaki şirket sayfasından kalma; paylaşım kişisel profile yapılır.)

Kullanım:
  python sirket.py --deneme [--tur otomasyon|siparis_asistani|ipucu|blog]
      üretir, cikti/sirket/ altına kaydeder; Telegram ve LinkedIn'e dokunmaz
"""
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests
from PIL import Image

import config
import main

DONUSUMLU = ("otomasyon", "ipucu")  # Çarşamba yeni blog yoksa ve Sipariş Asistanı olmayan Cumalar, sırayla
SIPARIS_CUMASI = date(2026, 11, 27)  # bundan itibaren iki haftada bir Cuma
BLOG_GUN = 14  # bundan eski blog yazısı tanıtılmaz
SINIR = 900
LINK = "https://orkeflow.com"
GECMIS = config.CIKTI / "sirket_paylasilanlar.json"

YASAKLAR = (
    (re.compile(r"\d[\d.,]*\s*(TL\b|₺|lira)|₺|\b(fiyat|ücret(?!siz)|indirim)", re.I), "fiyat"),
    (re.compile(r"%\s*\d|\d\s*%|\byüzde", re.I), "yüzde"),
    (re.compile(r"müşteri(lerimiz|miz)", re.I), "uydurma müşteri"),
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


def gecmise_ekle(post: str, konu: str, paylasildi: bool = True) -> None:
    """Paylaşılmayan (iptal, deneme modu) post da yazılır ki konusu bir sonraki hafta yine seçilmesin."""
    kayitlar = gecmis_oku() + [{"tarih": datetime.now().isoformat(timespec="seconds"), "konu": konu, "post": post,
                                "paylasildi": paylasildi}]
    GECMIS.parent.mkdir(parents=True, exist_ok=True)
    GECMIS.write_text(json.dumps(kayitlar[-100:], ensure_ascii=False, indent=1), encoding="utf-8")


def konu_sec(tur: str) -> dict:
    """Hiç kullanılmamış konuyu, yoksa en uzun süredir kullanılmayanı seçer."""
    son = son_kullanim()
    return min(konulari_oku()[tur], key=lambda k: son.get(k["id"], ""))


def son_kullanim() -> dict:
    son = {}
    for k in gecmis_oku():
        son[k.get("konu")] = max(son.get(k.get("konu"), ""), k["tarih"])
    return son


def yeni_blog(simdi: datetime | None = None) -> dict | None:
    """Blog akışından son BLOG_GUN içinde yayınlanmış, daha önce tanıtılmamış en yeni yazı."""
    simdi = simdi or datetime.now(timezone.utc)
    try:
        r = requests.get(config.BLOG_RSS, timeout=30)
        if not r.ok:
            main.log(f"Blog akışı okunamadı: {r.status_code}")
            return None
        kullanilan = son_kullanim()
        for item in ET.fromstring(r.text).iter("item"):
            link = (item.findtext("link") or "").strip()
            kimlik = "blog:" + ((item.findtext("guid") or "").strip() or link)
            if kimlik in kullanilan or not link.startswith("https://"):
                continue
            if simdi - parsedate_to_datetime(item.findtext("pubDate")) > timedelta(days=BLOG_GUN):
                continue
            return {"id": kimlik, "baslik": (item.findtext("title") or "").strip(),
                    "aci": (item.findtext("description") or "").strip(), "link": link}
    except Exception as exc:
        main.log(f"Blog akışı okunamadı: {type(exc).__name__}")
    return None


def blog_kapagi(link: str) -> bytes | None:
    """Blog yazarı her yazıya aynı tasarımda kapak koyar (/media/blog/<slug>.jpg). Varsa onu PNG olarak
    döner; yeni görsel çizilmez, OpenAI maliyeti düşer. Yoksa ya da uygun değilse None."""
    slug = link.rstrip("/").rsplit("/", 1)[-1]
    try:
        r = requests.get(f"https://orkeflow.com/media/blog/{slug}.jpg", timeout=30)
        if not r.ok:
            return None
        cikti = io.BytesIO()
        Image.open(io.BytesIO(r.content)).convert("RGB").save(cikti, "PNG")
        return cikti.getvalue() if not main.gorsel_hatasi(cikti.getvalue()) else None
    except Exception as exc:
        main.log(f"Blog kapağı alınamadı: {type(exc).__name__}")
        return None


def gun_turu(gun: date) -> str:
    """Cuma iki haftada bir Sipariş Asistanı (27 Kasım 2026'dan başlayarak), arada otomasyon/ipucu;
    Çarşamba yeni blog varsa blog, yoksa otomasyon/ipucu sırayla."""
    if gun.weekday() == 4 and (gun - SIPARIS_CUMASI).days // 7 % 2 == 0:
        return "siparis_asistani"
    if gun.weekday() != 4 and yeni_blog():
        return "blog"
    son, konular = son_kullanim(), konulari_oku()
    return min(DONUSUMLU, key=lambda tur: max((son.get(k["id"], "") for k in konular[tur]), default=""))


def onceki_postlar(adet: int = 4) -> str:
    return "\n\n---\n\n".join(f"[{k['tarih'][:10]}]\n{k['post']}" for k in gecmis_oku()[-adet:]) or "(yok)"


def yorum_metni(link: str) -> str:
    """Link postta değil ilk yorumda durur; LinkedIn linkli postu daha az kişiye gösteriyor."""
    return f"Yazının tamamı: {link}" if "/blog/" in link else f"Ayrıntılar: {link}"


def kalite_kontrol(post: str, gorsel: bytes) -> list[str]:
    """Müşteri içeriğinin biçim ve içerik yasakları denetimi. Boş liste: paylaşılabilir."""
    if not post.strip():
        return ["Post boş."]
    hatalar = []
    if len(post) > SINIR:
        hatalar.append(f"Post {len(post)} karakter, sınır {SINIR}.")
    if re.search(r"https?://|www\.|orkeflow\.com", post, re.I):
        hatalar.append("Postta link var; link ilk yoruma gider.")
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
    bilgi = config.prompt("orkeflow_bilgi")
    konu = yeni_blog() if tur == "blog" else None
    if tur == "blog" and not konu:
        tur = "ipucu"  # akış bu arada boşaldıysa müşteri içeriğine düş
    if konu:
        main.log(f"Blog tanıtımı yazılıyor: {konu['baslik']}")
        istek = config.prompt("blog_tanitim", BASLIK=konu["baslik"], OZET=konu["aci"],
                              BILGI=bilgi, ONCEKI=onceki_postlar())
    else:
        konu = konu_sec(tur)
        main.log(f"Müşteri içeriği yazılıyor ({tur}): {konu['baslik']}")
        istek = config.prompt("sirket_post", TUR=tur, KONU=f"{konu['baslik']}: {konu['aci']}", BILGI=bilgi,
                              ONCEKI=onceki_postlar())
    link = konu.get("link", LINK)
    post = main.sohbet(config.MODEL_YAZAR, istek)
    post = main.sinira_indir(post, bilgi, SINIR, " Postta link olmasın.")
    gorsel = blog_kapagi(link) if konu["id"].startswith("blog:") else None
    if gorsel:
        main.log("Blog yazısının kapağı kullanılıyor")
        gorsel_prompt = f"(blog kapağı: {link})"
    else:
        main.log("Müşteri içeriği görsel talimatı yazılıyor")
        gorsel_istek = (config.prompt("blog_gorsel", BASLIK=konu["baslik"], OZET=konu["aci"], POST=post)
                        if konu["id"].startswith("blog:") else config.prompt("sirket_gorsel", POST=post))
        gorsel_prompt = main.sohbet(config.MODEL_KUCUK, gorsel_istek)
        main.log("Müşteri içeriği görseli çiziliyor")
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
        main.log(f"Müşteri içeriği kalite kontrolünden geçmedi ({deneme + 1}/2): " + "; ".join(hatalar))
    return klasor, konu, post, gorsel, hatalar


if __name__ == "__main__":
    if "--deneme" not in sys.argv:
        raise SystemExit("Yalnız deneme üretimi yapılır: python sirket.py --deneme [--tur ...]. Paylaşımı sunucu yapar.")
    if not config.OPENAI_API_KEY.startswith("sk-"):
        raise SystemExit("OpenAI anahtarı yok ya da yer tutucu duruyor: .env içine OPENAI_API_KEY yazılmalı.")
    tur = sys.argv[sys.argv.index("--tur") + 1] if "--tur" in sys.argv else gun_turu(date.today())
    klasor, konu, post, _, hatalar = hazirla(tur)
    main.log(f"Müşteri içeriği denemesi bitti, çıktı: {klasor}")
    print(f"\nKonu: {konu['baslik']}\n\n{post}\n\n({len(post)} karakter)")
    print("Kalite kontrolü: " + ("geçti" if not hatalar else "; ".join(hatalar)))
