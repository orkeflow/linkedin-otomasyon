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
IPTAL_PENCERESI = 30  # dakika; Orkeflow önizlemesi paylaşımdan en az bu kadar önce gider
UYARILAN = set()


class Kisisel:
    """Kişisel profil: Çarşamba tek AI haberi, diğer günler haftanın AI gelişmeleri listesi."""
    etiket = ""
    onizleme_sart = False  # önizleme gitmese de paylaşır (eski davranış)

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
    """Önizlemesi Telegram'a gitmeyen post paylaşılmaz; iptal için en az IPTAL_PENCERESI süre kalır."""
    etiket = "Orkeflow sayfası: "
    onizleme_sart = True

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
            sirket.gecmise_ekle(s["post"], s.get("konu", ""), paylasildi=False)
            return False
        en_erken = (datetime.now(SAAT) + timedelta(minutes=IPTAL_PENCERESI)).replace(second=0, microsecond=0)
        if datetime.fromisoformat(s["paylasim"]) < en_erken:
            s["paylasim"] = en_erken.isoformat()
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        baslik = f"Orkeflow sayfasının postu hazır, {saat}'da kendiliğinden paylaşılacak."
        if "dugme" in UYARILAN:
            tg.onizleme(s["post"], gorsel, baslik + " İptal düğmesi şu an çalışmıyor.")
        else:
            tg.onizleme(s["post"], gorsel, baslik + " İstemiyorsan 'Paylaşma'ya bas.",
                        dugme=("Paylaşma", f"iptal:{s['paylasim']}"))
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
        onizle_kaydet(s, hat)
    elif asama == "planli":
        if hat.onizleme_sart and not s.get("onizlendi") and not gec_kaldi(s, simdi):
            onizle_kaydet(s, hat)  # önceki deneme gitmediyse yeniden; gitmeden paylaşılmaz
            return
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


def onizle_kaydet(s, hat):
    """Önizlemeyi yollar ve sonucu yazar. Deneme modunda post burada kapanır."""
    s["onizlendi"] = hat.onizle(s, Path(s["gorsel"]).read_bytes())
    if not s["onizlendi"]:
        s["asama"] = "bitti"
    yaz(s, hat.durum())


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
        sirket.gecmise_ekle(s["post"], s.get("konu", ""), paylasildi=False)
        bitir(s, "İptal edildi, bugün paylaşım yok.", SIRKET)
    elif guncel:
        yaz(s, SIRKET_DURUM)


def ilerlet(hat, s):
    """Hattı bir adım ilerletir, güncel durumu döner."""
    if hat is SIRKET and SIRKET.izinli():
        try:
            dugmeleri_oku(s)
            UYARILAN.discard("dugme")
        except Exception as exc:
            if "dugme" not in UYARILAN:
                UYARILAN.add("dugme")
                main.log(f"Telegram düğmeleri okunamadı: {type(exc).__name__}")
                try:
                    tg.bilgi(SIRKET.etiket + "Telegram düğmeleri okunamıyor. 'Paylaşma' düğmesi düzelene kadar çalışmaz.")
                except Exception:
                    pass
    simdi = datetime.now(SAAT)
    if s["asama"] == "bitti":
        if simdi < datetime.fromisoformat(s["sonraki"]):
            return s
        s = baslat(s, simdi, hat)
        yaz(s, hat.durum())
    elif (s["asama"] == "planli" and simdi < datetime.fromisoformat(s["paylasim"])
          and (s.get("onizlendi") or not hat.onizleme_sart)):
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
        try:
            tg.bilgi(mesaj)
        except Exception:
            pass  # açılışta Telegram kesintisi kişisel hattı düşürmesin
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
