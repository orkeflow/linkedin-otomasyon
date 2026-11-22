"""Tek kopyalı, kalıcı durumlu Railway çalışanı. İki hat, onay yok; bir de kişisel not hattı.

Her iki hat da kişisel profile paylaşır, 05:00 üretir, 08:30'da paylaşır.
AI hattı: Pazartesi; o Pazartesi kişisel not postu sıradaysa haber listesi üretilmez.
Müşteri içeriği hattı: Çarşamba, Cuma; Telegram'daki 'Paylaşma' düğmesi iptal eder, link ilk yoruma
eklenir. SIRKET_MOD tam olarak 'acik' değilse müşteri içeriği paylaşılmaz.
Kişisel not hattı (not_post.py): kullanıcının Telegram notundan onaylı post. Botun tek okuyucusu
telegram_oku()'dur; düğmeleri ve mesajları ilgili hatta dağıtır.
"""
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import config
import main
import not_post
import sirket
import telegram_onay as tg

SAAT = ZoneInfo("Europe/Istanbul")
DURUM = config.CIKTI / "sunucu.json"
SIRKET_DURUM = config.CIKTI / "sirket.json"
TG_DURUM = config.CIKTI / "telegram.json"  # Telegram okuma noktası
GUNLER = (0,)  # AI hattı: Pazartesi
ESKI_ONAY_ASAMALARI = ("hazir", "bekliyor", "karar", "revize")
MAX_URETIM_DENEME = 3
IPTAL_PENCERESI = 30  # dakika; müşteri içeriği önizlemesi paylaşımdan en az bu kadar önce gider
UYARILAN = set()
OKUMA_ESIGI = 4  # art arda bu kadar okuma (~1 dk) kalırsa uyarılır; tek bir bağlantı kopukluğu uyarı göndermez
OKUMA_HATASI = 0


class Kisisel:
    """Kişisel profil: Pazartesi haftanın AI gelişmeleri listesi."""
    etiket = ""
    gunler = GUNLER
    onizleme_sart = False  # önizleme gitmese de paylaşır (eski davranış)

    def durum(self):
        return DURUM

    def saat(self):
        return config.PAYLASIM_SAATI

    def uret(self, s):
        k, post, gorsel, hatalar = main.hazirla("liste")
        return k, post, gorsel, hatalar, {}

    def onizle(self, s, gorsel):
        """Önizlemeyi yollar. False dönerse post paylaşılmaz."""
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        tg.onizleme(s["post"], gorsel, f"Bugünün postu hazır, {saat}'da kendiliğinden paylaşılacak.")
        return True

    def izinli(self):
        return True

    def atla(self, s):
        """Pazartesi kişisel not postu sıradaysa o hafta haber listesi üretilmez (arama ve görsel de yapılmaz)."""
        if not_post.o_gun_var(datetime.fromisoformat(s["paylasim"]).date()):
            return "Bugün senin notundan hazırlanan kişisel post çıkacak, bu hafta AI haber listesi yok."
        return None

    def yorum(self, s):
        return ""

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
    """Müşteri içeriği, kişisel profile. Önizlemesi gitmeyen post paylaşılmaz; iptal için en az
    IPTAL_PENCERESI süre kalır. (Ad ilk tasarımdaki şirket sayfasından kalma.)"""
    etiket = "Müşteri içeriği: "
    gunler = (2, 4)  # Çarşamba, Cuma
    onizleme_sart = True

    def durum(self):
        return SIRKET_DURUM

    def saat(self):
        return config.SIRKET_PAYLASIM_SAATI

    def uret(self, s):
        tur = sirket.gun_turu(datetime.fromisoformat(s["paylasim"]).date())
        k, konu, post, gorsel, hatalar = sirket.hazirla(tur)
        return k, post, gorsel, hatalar, {"konu": konu["id"], "link": konu.get("link", sirket.LINK)}

    def onizle(self, s, gorsel):
        if not self.izinli():
            tg.onizleme(s["post"], gorsel, "Müşteri içeriği örneği. Deneme modu, paylaşılmayacak.")
            sirket.gecmise_ekle(s["post"], s.get("konu", ""), paylasildi=False)
            return False
        en_erken = (datetime.now(SAAT) + timedelta(minutes=IPTAL_PENCERESI)).replace(second=0, microsecond=0)
        if datetime.fromisoformat(s["paylasim"]) < en_erken:
            s["paylasim"] = en_erken.isoformat()
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        baslik = f"Müşteri içeriği hazır, {saat}'da profilinde kendiliğinden paylaşılacak."
        if "dugme" in UYARILAN:
            tg.onizleme(s["post"], gorsel, baslik + " İptal düğmesi şu an çalışmıyor.")
        else:
            tg.onizleme(s["post"], gorsel, baslik + " İstemiyorsan 'Paylaşma'ya bas.",
                        dugme=("Paylaşma", f"iptal:{s['paylasim']}"))
        return True

    def izinli(self):
        return config.SIRKET_MOD == "acik"

    def atla(self, s):
        return None

    def yorum(self, s):
        """Link ilk yoruma. Çift yorum olmasın diye önce denendi işaretlenir; hata postu bozmaz."""
        if not (s.get("link") and s.get("post_id")) or s.get("yorum_denendi"):
            return ""
        s["yorum_denendi"] = True
        yaz(s, self.durum())
        try:
            main.linkedin.yorum_yaz(s["post_id"], sirket.yorum_metni(s["link"]))
            return "\nLink ilk yoruma eklendi."
        except Exception as exc:
            main.log(f"Link yorumu eklenemedi: {type(exc).__name__}")
            return f"\nLink yorumu eklenemedi, ilk yoruma elle ekle: {s['link']}"

    def gecmise_ekle(self, s):
        if not any(x["post"] == s["post"] for x in sirket.gecmis_oku()):
            sirket.gecmise_ekle(s["post"], s.get("konu", ""))

    def paylasildi(self):
        return "Müşteri içeriği profilinde paylaşıldı ✅"


KISISEL, SIRKET = Kisisel(), Sirket()


def yaz(s, yol=None):
    main.json_yaz(yol or DURUM, s)


def oku(yol=None):
    return main.json_oku(yol or DURUM)


def _saate(gun, metin):
    s, d = map(int, metin.split(":"))
    return gun.replace(hour=s, minute=d, second=0, microsecond=0)


def sonraki(simdi, gunler=GUNLER):
    for i in range(8):
        aday = _saate(simdi + timedelta(days=i), config.URETIM_SAATI)
        if aday.weekday() in gunler and aday > simdi:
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
    return {"asama": "uretim", "sonraki": sonraki(simdi, hat.gunler).isoformat(),
            "paylasim": _saate(gun, hat.saat()).isoformat(), "deneme": 0}


def adim(s, hat=KISISEL):
    asama = s["asama"]
    simdi = datetime.now(SAAT)
    if asama == "uretim":
        if mesaj := hat.atla(s):
            bitir(s, mesaj, hat)
            return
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
        ek = hat.yorum(s)
        link = f"\nhttps://www.linkedin.com/feed/update/{s['post_id']}/" if s.get("post_id") else ""
        bitir(s, hat.paylasildi() + link + ek, hat)
    elif asama == "yayinlaniyor":
        bitir(s, "LinkedIn gönderiminin sonucu belirsiz. Çift paylaşımı önlemek için durduruldu. "
                 "LinkedIn'den kontrol edin.", hat)


def onizle_kaydet(s, hat):
    """Önizlemeyi yollar ve sonucu yazar. Deneme modunda post burada kapanır."""
    s["onizlendi"] = hat.onizle(s, Path(s["gorsel"]).read_bytes())
    if not s["onizlendi"]:
        s["asama"] = "bitti"
    yaz(s, hat.durum())


def telegram_oku(durumlar):
    """Botun tek okuyucusu: güncellemeleri bir kez alır, yalnız sahibin sohbetini kabul eder,
    'Paylaşma' düğmelerini müşteri içeriği hattına, mesajları ve not düğmelerini not hattına verir."""
    t = oku(TG_DURUM)
    ilk = "offset" not in t
    if ilk:
        t["offset"] = oku(SIRKET_DURUM).get("offset", 0)  # eski sürümde okuma noktası buradaydı
    guncel = tg.guncellemeler(t["offset"])
    if not guncel:
        return
    t["offset"] = guncel[-1]["update_id"] + 1
    yaz(t, TG_DURUM)  # En çok bir kez işlenir; bozuk bir mesaj sonsuza dek yeniden okunmaz.
    iptaller, notlar = [], []
    for g in guncel:
        q = g.get("callback_query")
        mesaj = (q or {}).get("message") or g.get("message") or {}
        if str(mesaj.get("chat", {}).get("id")) != str(config.TG_CHAT_ID):
            continue
        if q and q.get("data", "").startswith("iptal:"):
            iptaller.append(g)
        elif q or not ilk:  # ilk okumada eski sürümün hiç okumadığı bekleyen mesajlar not sayılmaz
            notlar.append(g)
    if iptaller and SIRKET in durumlar:
        dugmeleri_oku(durumlar[SIRKET], iptaller)
    elif iptaller:
        for g in iptaller:
            tg.dugme_cevapla(g["callback_query"]["id"], "Bu önizleme artık geçerli değil.")
    if notlar:
        not_post.isle(notlar)


def dugmeleri_oku(s, guncel):
    """Müşteri içeriği önizlemesindeki 'Paylaşma' düğmesi. Planlı post bekliyorsa iptal eder."""
    hedef, iptal = f"iptal:{s.get('paylasim')}", False
    for g in guncel:
        q = g["callback_query"]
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


def ilerlet(hat, s):
    """Hattı bir adım ilerletir, güncel durumu döner."""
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
    """Önce Telegram'ı okur, sonra not hattını ve her hattı sırayla ilerletir; bir hattın hatası ötekini durdurmaz."""
    global OKUMA_HATASI
    try:
        telegram_oku(durumlar)
        OKUMA_HATASI = 0
        if "dugme" in UYARILAN:
            UYARILAN.discard("dugme")
            main.log("Telegram okuması düzeldi")
            try:
                tg.bilgi("Telegram okuması düzeldi. 'Paylaşma' düğmesi ve not taslakları yine çalışıyor.")
            except Exception:
                pass
    except Exception as exc:
        OKUMA_HATASI += 1
        if OKUMA_HATASI == 1:
            main.log(f"Telegram okunamadı: {type(exc).__name__}")
        if OKUMA_HATASI >= OKUMA_ESIGI and "dugme" not in UYARILAN:
            UYARILAN.add("dugme")
            main.log(f"Telegram {OKUMA_HATASI} kez üst üste okunamadı, uyarıldı")
            try:
                tg.bilgi("Telegram mesajları bir dakikadır okunamıyor. 'Paylaşma' düğmesi ve not taslakları "
                         "düzelene kadar çalışmaz. Düzelince haber vereceğim.")
            except Exception:
                pass
    if time.monotonic() >= bekle.get("not", 0):
        try:
            not_post.ilerlet()
            bildirildi.discard("not")
        except Exception as exc:
            main.log(f"Kişisel not: İş hatası: {type(exc).__name__}")
            bekle["not"] = time.monotonic() + 60
            if "not" not in bildirildi:
                try:
                    tg.bilgi("Kişisel not postunda hata oluştu. Bağlantı ve hesap yetkileri kontrol edilmeli.")
                except Exception:
                    pass
                bildirildi.add("not")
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
    return [KISISEL] if config.SIRKET_MOD == "kapali" else [KISISEL, SIRKET]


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
        s = {"asama": "bitti", "sonraki": sonraki(simdi, hat.gunler).isoformat()}
        yaz(s, hat.durum())
    elif s["asama"] in ESKI_ONAY_ASAMALARI or (s["asama"] == "uretim" and "paylasim" not in s):
        s = {"asama": "bitti", "sonraki": s.get("sonraki") or sonraki(simdi, hat.gunler).isoformat()}
        yaz(s, hat.durum())
        main.log("Onay bekleyen eski post kapatıldı")
        tg.bilgi("Onay bekleyen eski post kapatıldı. Bundan sonra paylaşım onaysız ve otomatik.")
    elif s["asama"] == "bitti" and datetime.fromisoformat(s["sonraki"]).weekday() not in hat.gunler:
        s = {**s, "sonraki": sonraki(simdi, hat.gunler).isoformat()}  # paylaşım günleri değişti
        yaz(s, hat.durum())
    return s


if __name__ == "__main__":
    calis()
