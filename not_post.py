"""Kişisel not hattı: kullanıcı Telegram'a not atar (yazı, sesli mesaj ya da açıklamalı fotoğraf), bot
onun ağzından LinkedIn postu taslağı hazırlar. Taslak beklerken gelen her mesaj düzeltme sayılır.
Onaylanan post sıradaki Pazartesi 08:30'da, o haftanın AI haber listesinin yerine paylaşılır
(Pazartesi 05:00 üretimi başlamışsa bir sonraki Pazartesiye kalır). Pazar 20:00'de o hafta not
gelmediyse soru bankasından tek bir soru sorulur; cevabı not sayılır.

Güncellemeleri sunucu.py okur ve buraya dağıtır (botun tek okuyucusu odur).

Kullanım:
  python not_post.py --deneme "not metni"   taslak üretir; Telegram ve LinkedIn'e dokunmaz
"""
import json
import re
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import config
import linkedin
import main
import telegram_onay as tg

SAAT = ZoneInfo("Europe/Istanbul")
DURUM = config.CIKTI / "not.json"
GECMIS = config.CIKTI / "not_paylasilanlar.json"
KLASOR = config.CIKTI / "not"  # notla gelen fotoğraflar
SORULAR = config.PROJE / "prompts" / "not_sorulari.json"
SINIR = 1000
PAYLASIM_GUNU = 0  # Pazartesi: AI haber listesinin yerine
SORU_GUNU, SORU_SAATI = 6, "20:00"  # Pazar akşamı
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
         "Kasım", "Aralık")
YENIDEN = "Aynı notu farklı bir açılış ve kurguyla yeniden yaz."
YARDIM = ("Bana bu hafta işinde olan bir şeyi yaz ya da sesli anlat. İstersen fotoğraf da at. "
          "Senin ağzından bir LinkedIn postu hazırlayıp sana göstereceğim. Onaylarsan Pazartesi sabahı paylaşılır.")


def _simdi() -> datetime:
    return datetime.now(SAAT)


def _saate(gun: datetime, metin: str) -> datetime:
    s, d = map(int, metin.split(":"))
    return gun.replace(hour=s, minute=d, second=0, microsecond=0)


def _gun_adi(iso: str) -> str:
    gun = datetime.fromisoformat(iso)
    return f"{gun.day} {AYLAR[gun.month - 1]} Pazartesi {gun:%H:%M}"


def oku() -> dict:
    s = main.json_oku(DURUM)
    s.setdefault("taslak", None)
    s.setdefault("sira", [])
    s.setdefault("sorulan", {})
    return s


def yaz(s: dict) -> None:
    main.json_yaz(DURUM, s)


def gecmis_oku() -> list:
    try:
        return json.loads(GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []


def gecmise_ekle(post: str) -> None:
    kayitlar = gecmis_oku() + [{"tarih": _simdi().isoformat(timespec="seconds"), "post": post}]
    GECMIS.parent.mkdir(parents=True, exist_ok=True)
    GECMIS.write_text(json.dumps(kayitlar[-50:], ensure_ascii=False, indent=1), encoding="utf-8")


def onceki_postlar(adet: int = 3) -> str:
    return "\n\n---\n\n".join(k["post"] for k in gecmis_oku()[-adet:]) or "(yok)"


def kalite_kontrol(post: str) -> list[str]:
    if not post.strip():
        return ["Post boş."]
    hatalar = []
    if len(post) > SINIR:
        hatalar.append(f"Post {len(post)} karakter, sınır {SINIR}.")
    if re.search(r"https?://|www\.|\.com\b", post, re.I):
        hatalar.append("Postta link var.")
    if re.search(r"\bYZ\b", post):
        hatalar.append("Postta 'YZ' geçiyor.")
    if "—" in post:
        hatalar.append("Postta uzun tire var.")
    if len(re.findall(r"#\w+", post)) > 3:
        hatalar.append("3'ten fazla hashtag var.")
    return hatalar


def post_yaz(notlar: list[str], mevcut: str | None = None, istekler: list[str] = ()) -> tuple[str, list[str]]:
    """Nottan post yazar; mevcut taslak ve istekler varsa ona göre yeniden yazar. Kalırsa bir kez daha dener."""
    not_metni = "\n\n".join(notlar)
    duzeltme = ""
    if mevcut and istekler:
        duzeltme = (f"\n<mevcut_taslak>\n{mevcut}\n</mevcut_taslak>\n\n<kurucunun_istekleri>\n"
                    + "\n".join(istekler) + "\n</kurucunun_istekleri>\n\n"
                    "Mevcut taslağı bu isteklere göre yeniden yaz, istenmeyen yerleri koru. "
                    "İstekler yukarıdaki kurallarla çelişirse kurallar geçerlidir.\n")
    for _ in range(2):
        post = main.sohbet(config.MODEL_YAZAR, config.prompt(
            "not_post", NOT=not_metni, DUZELTME=duzeltme, ONCEKI=onceki_postlar()))
        post = main.sinira_indir(post, not_metni, SINIR, " Notta olmayan bilgi ekleme, link koyma.")
        hatalar = kalite_kontrol(post)
        if not hatalar:
            return post, []
        main.log("Kişisel not postu kalite kontrolünden geçmedi: " + "; ".join(hatalar))
    return post, hatalar


def yaziya_cevir(ses: bytes) -> str:
    return main.ai.audio.transcriptions.create(model=config.MODEL_SES, file=("ses.ogg", ses)).text.strip()


def bos_pazartesi(s: dict, simdi: datetime) -> str:
    """Üretimi henüz başlamamış ve sırada başka post olmayan ilk Pazartesinin paylaşım saati."""
    dolu = {x["paylasim"] for x in s["sira"]}
    for i in range(400):
        gun = simdi + timedelta(days=i)
        if gun.weekday() != PAYLASIM_GUNU or simdi >= _saate(gun, config.URETIM_SAATI):
            continue
        aday = _saate(gun, config.PAYLASIM_SAATI).isoformat()
        if aday not in dolu:
            return aday
    raise RuntimeError("Boş Pazartesi bulunamadı.")


def o_gun_var(gun: date) -> bool:
    """O gün paylaşılacak kişisel post varsa sunucu o Pazartesi AI haber listesi üretmez."""
    return any(x["paylasim"][:10] == gun.isoformat() and x["asama"] == "planli" for x in oku()["sira"])


def gonder(s: dict, t: dict, post: str, hatalar: list[str]) -> None:
    """Taslağı düğmelerle yollar. Yeni kimlik eski taslağın düğmelerini geçersiz kılar."""
    if hatalar:
        yaz(s)
        tg.bilgi("Bundan düzgün bir post çıkaramadım:\n- " + "\n- ".join(hatalar)
                 + "\nBiraz daha anlatıp tekrar gönderebilirsin.")
        return
    t = dict(t, post=post, kimlik=uuid.uuid4().hex[:8])
    foto = "\n\nGönderdiğin fotoğraf postta kullanılacak." if t.get("foto") else ""
    tg.bilgi(f"Notundan hazırladığım taslak:\n\n{post}{foto}\n\nDeğiştirmek istediğin bir yer varsa yaz, düzelteyim.",
             dugmeler=[("✅ Paylaş", f"not:onay:{t['kimlik']}"), ("🔄 Yeniden yaz", f"not:yeni:{t['kimlik']}"),
                       ("🗑 Vazgeç", f"not:iptal:{t['kimlik']}")])
    s["taslak"] = t
    yaz(s)


def mesaj_isle(m: dict) -> None:
    metin = (m.get("text") or m.get("caption") or "").strip()
    if metin.startswith("/"):
        tg.bilgi(YARDIM)
        return
    s = oku()
    ses = m.get("voice") or m.get("audio")
    foto = None
    if m.get("photo"):
        foto = KLASOR / f"{uuid.uuid4().hex[:8]}.jpg"
        foto.parent.mkdir(parents=True, exist_ok=True)
        foto.write_bytes(tg.dosya_indir(m["photo"][-1]["file_id"]))
    if not metin and not ses:
        if foto and s["taslak"]:
            s["taslak"]["foto"] = str(foto)
            yaz(s)
            tg.bilgi("Fotoğrafı taslağa ekledim, postta kullanılacak.")
        else:
            tg.bilgi("Notunu yazı ya da sesli mesaj olarak at. Fotoğrafın altına açıklama da yazabilirsin.")
        return
    tg.bilgi("Aldım, taslağı hazırlıyorum.")
    if ses:
        metin = (metin + "\n" + yaziya_cevir(tg.dosya_indir(ses["file_id"]))).strip()
    s["son_not"] = _simdi().isoformat()
    t = s["taslak"]
    if t:
        t = dict(t, duzeltmeler=t.get("duzeltmeler", []) + [metin])
        post, hatalar = post_yaz(t["notlar"], t["post"], t["duzeltmeler"])
    else:
        t = {"notlar": [metin], "duzeltmeler": [], "foto": None}
        post, hatalar = post_yaz(t["notlar"])
    if foto:
        t["foto"] = str(foto)
    gonder(s, t, post, hatalar)


def dugme_isle(q: dict) -> None:
    _, islem, kimlik = (q.get("data", "").split(":") + ["", ""])[:3]
    s = oku()
    if islem == "cikar":
        kalan = [x for x in s["sira"] if not (x["kimlik"] == kimlik and x["asama"] == "planli")]
        if len(kalan) == len(s["sira"]):
            tg.dugme_cevapla(q["id"], "Bu post artık sırada değil.")
            return
        s["sira"] = kalan
        yaz(s)
        tg.dugme_cevapla(q["id"], "Sıradan çıkarıldı.")
        tg.bilgi("Post sıradan çıkarıldı, paylaşılmayacak. O Pazartesi AI haber listesi çıkar.")
        return
    t = s["taslak"]
    if not t or t.get("kimlik") != kimlik:
        tg.dugme_cevapla(q["id"], "Bu taslak artık geçerli değil.")
        return
    if islem == "onay":
        paylasim = bos_pazartesi(s, _simdi())
        s["sira"].append({"kimlik": kimlik, "post": t["post"], "foto": t.get("foto"), "paylasim": paylasim,
                          "asama": "planli"})
        s["taslak"] = None
        yaz(s)
        tg.dugme_cevapla(q["id"], "Sıraya alındı.")
        tg.bilgi(f"Tamam. {_gun_adi(paylasim)}'da, o haftanın AI haber listesinin yerine paylaşılacak.",
                 dugmeler=[("Sıradan çıkar", f"not:cikar:{kimlik}")])
    elif islem == "yeni":
        tg.dugme_cevapla(q["id"], "Yeniden yazıyorum.")
        post, hatalar = post_yaz(t["notlar"], t["post"], t.get("duzeltmeler", []) + [YENIDEN])
        gonder(s, t, post, hatalar)
    elif islem == "iptal":
        s["taslak"] = None
        yaz(s)
        tg.dugme_cevapla(q["id"], "Vazgeçildi.")
        tg.bilgi("Taslak silindi. Yeni bir not atabilirsin.")
    else:
        tg.dugme_cevapla(q["id"], "Bu düğme artık geçerli değil.")


def isle(guncellemeler: list) -> None:
    """Sunucunun okuduğu kullanıcı mesajlarını ve not düğmelerini işler. Biri bozulursa ötekiler sürer."""
    for g in guncellemeler:
        try:
            if q := g.get("callback_query"):
                dugme_isle(q)
            elif m := g.get("message"):
                mesaj_isle(m)
        except Exception as exc:
            # Telegram dosya adresi bot anahtarını taşır; yalnız hata türü yazılır.
            main.log(f"Kişisel not işlenemedi: {type(exc).__name__}")
            try:
                tg.bilgi("Bu mesajı işlerken bir sorun çıktı. Birazdan tekrar gönderir misin?")
            except Exception:
                pass


def ilerlet() -> None:
    """Saati gelen kişisel postu paylaşır, Pazar akşamı gerekirse haftanın sorusunu sorar."""
    s, simdi = oku(), _simdi()
    for x in [x for x in s["sira"] if datetime.fromisoformat(x["paylasim"]) <= simdi]:
        if x["asama"] == "yayinlaniyor":
            s["sira"].remove(x)
            yaz(s)
            tg.bilgi("Kişisel postun gönderiminin sonucu belirsiz. Çift paylaşımı önlemek için tekrar denenmedi. "
                     "LinkedIn'den kontrol et.")
            continue
        if simdi > datetime.fromisoformat(x["paylasim"]) + timedelta(hours=config.GEC_KALMA_SAAT):
            x["paylasim"] = bos_pazartesi(s, simdi)
            yaz(s)
            tg.bilgi(f"Kişisel postun saati kaçırıldı. {_gun_adi(x['paylasim'])}'a kaydırıldı.")
            continue
        x["asama"] = "yayinlaniyor"
        yaz(s)  # Belirsiz gönderim otomatik tekrarlanmaz.
        foto = Path(x["foto"]).read_bytes() if x.get("foto") and Path(x["foto"]).exists() else None
        post_id = linkedin.paylas(x["post"], foto)
        s["sira"].remove(x)
        yaz(s)
        gecmise_ekle(x["post"])
        link = f"\nhttps://www.linkedin.com/feed/update/{post_id}/" if post_id else ""
        tg.bilgi("Kişisel postun paylaşıldı ✅" + link)
    soru_sor(s, simdi)


def soru_sor(s: dict, simdi: datetime) -> None:
    """Pazar 20:00'den sonra, o hafta not gelmediyse ve sırada post yoksa tek bir soru sorar."""
    if simdi.weekday() != SORU_GUNU or simdi < _saate(simdi, SORU_SAATI):
        return
    if s.get("son_soru", "")[:10] == simdi.date().isoformat():
        return
    hafta_basi = _saate(simdi - timedelta(days=simdi.weekday()), "00:00")
    if s["taslak"] or s["sira"] or s.get("son_not", "") >= hafta_basi.isoformat():
        return
    sorular = json.loads(SORULAR.read_text(encoding="utf-8"))
    soru = min(sorular, key=lambda q: s["sorulan"].get(q["id"], ""))
    tg.bilgi(f"Bu haftanın sorusu:\n\n{soru['soru']}\n\nCevabını yaz ya da sesli anlat. "
             "Sabah 5'ten önce onaylarsan yarın 08:30'da paylaşılır.")
    s["son_soru"] = simdi.isoformat()
    s["sorulan"][soru["id"]] = simdi.isoformat()
    yaz(s)


if __name__ == "__main__":
    if "--deneme" not in sys.argv or len(sys.argv) < 3:
        raise SystemExit('Kullanım: python not_post.py --deneme "not metni"')
    not_metni = sys.argv[sys.argv.index("--deneme") + 1]
    post, hatalar = post_yaz([not_metni])
    print(f"\n{post}\n\n({len(post)} karakter)")
    print("Kalite kontrolü: " + ("geçti" if not hatalar else "; ".join(hatalar)))
