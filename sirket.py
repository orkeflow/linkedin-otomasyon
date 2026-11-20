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
