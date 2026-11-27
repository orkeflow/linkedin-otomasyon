"""Tek kopyalı, kalıcı durumlu Railway çalışanı. Onay yok. Haftada iki post.

AI hattı: Pazartesi (haftanın listesi) ve Perşembe (tek haber) 08:00'de üretir; 10 üzerinden kalite skoru KALITE_ESIGI altındaysa
paylaşmaz; saati ADAY_SAATLER arasından araştırarak seçer, olmazsa PAYLASIM_SAATI.
Müşteri içeriği hattı (Çarşamba, Cuma) 2026-11-25'ten beri SIRKET_MOD=kapali ile durur; kod duruyor.
Açıkken Telegram'daki 'Paylaşma' düğmesi iptal eder, link ilk yoruma eklenir.
"""
import json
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
TG_DURUM = config.CIKTI / "telegram.json"  # Telegram okuma noktası
GUNLER = (0, 3)  # AI hattı: Pazartesi, Perşembe
ESKI_ONAY_ASAMALARI = ("hazir", "bekliyor", "karar", "revize")
MAX_URETIM_DENEME = 3
IPTAL_PENCERESI = 30  # dakika; müşteri içeriği önizlemesi paylaşımdan en az bu kadar önce gider
UYARILAN = set()
OKUMA_ESIGI = 4  # art arda bu kadar okuma (~1 dk) kalırsa uyarılır; tek bir bağlantı kopukluğu uyarı göndermez
OKUMA_HATASI = 0


class Kisisel:
    """Kişisel profil: Pazartesi haftanın AI gelişmeleri listesi, Perşembe tek haberin derin anlatımı."""
    etiket = ""
    gunler = GUNLER
    onizleme_sart = False  # önizleme gitmese de paylaşır (eski davranış)

    def durum(self):
        return DURUM

    def saat(self):
        return config.PAYLASIM_SAATI

    def saat_sec(self, gun):
        return main.en_iyi_saat(gun)

    def uret(self, s):
        k, post, gorsel, hatalar, skor = main.hazirla(main.gune_gore_tur(datetime.fromisoformat(s["paylasim"]).date()))
        return k, post, gorsel, hatalar, {"skor": list(skor)} if skor else {}

    def onizle(self, s, gorsel):
        """Önizlemeyi yollar. False dönerse post paylaşılmaz."""
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        baslik = (f"Bugünün postu hazır, {saat}'da kendiliğinden paylaşılacak. "
                  f"O saatten sonraki ilk saati post başında geçirebilirsen erişim artar.")
        if s.get("skor"):
            baslik += f"\nKalite skoru: {s['skor'][0]}/10"
        if s.get("saat_gerekce"):
            baslik += f"\nSaat seçimi: {s['saat_gerekce']}"
        tg.onizleme(s["post"], gorsel, baslik)
        return True

    def izinli(self):
        return True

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

    def hatirlatma(self):
        # LinkedIn postu önce küçük bir gruba gösterir; ilk saatte etkileşim yoksa dağıtımı keser.
        # Bu adım otomatikleştirilmez: otomatik yorum ve beğeni LinkedIn kurallarına aykırı.
        return ("\n\nŞimdi ilk 60 dakika önemli:\n"
                "- Gelen her yoruma birkaç cümleyle cevap ver.\n"
                "- Postun altına kendin bir ek bilgi ya da soru yaz.\n"
                "- Konuyla ilgilenecek 2-3 kişiye postu doğrudan gönder.")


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

    def saat_sec(self, gun):
        return None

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
    try:
        main.eskileri_sil()  # her post sonrası; disk dolmasın
    except Exception as exc:
        main.log(f"Eski çıktılar silinemedi: {type(exc).__name__}")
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
        if secim := hat.saat_sec(datetime.fromisoformat(s["paylasim"]).date()):
            s["paylasim"] = _saate(datetime.fromisoformat(s["paylasim"]), secim[0]).isoformat()
            s["saat_gerekce"] = secim[1]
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
        bitir(s, hat.paylasildi() + link + ek + hat.hatirlatma(), hat)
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
    """Botun tek okuyucusu: düğme basışlarını bir kez alır, yalnız sahibin sohbetini kabul eder,
    'Paylaşma' düğmelerini müşteri içeriği hattına verir."""
    t = oku(TG_DURUM)
    if "offset" not in t:
        t["offset"] = oku(SIRKET_DURUM).get("offset", 0)  # eski sürümde okuma noktası buradaydı
    guncel = tg.guncellemeler(t["offset"])
    if not guncel:
        return
    t["offset"] = guncel[-1]["update_id"] + 1
    yaz(t, TG_DURUM)  # En çok bir kez işlenir.
    iptaller = [g for g in guncel if (q := g.get("callback_query"))
                and str(q.get("message", {}).get("chat", {}).get("id")) == str(config.TG_CHAT_ID)]
    if iptaller and SIRKET in durumlar:
        dugmeleri_oku(durumlar[SIRKET], iptaller)
    else:
        for g in iptaller:
            tg.dugme_cevapla(g["callback_query"]["id"], "Bu önizleme artık geçerli değil.")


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
    """Önce Telegram düğmelerini okur, sonra her hattı sırayla ilerletir; bir hattın hatası ötekini durdurmaz."""
    global OKUMA_HATASI
    try:
        telegram_oku(durumlar)
        OKUMA_HATASI = 0
        if "dugme" in UYARILAN:
            UYARILAN.discard("dugme")
            main.log("Telegram okuması düzeldi")
            try:
                tg.bilgi("Telegram okuması düzeldi. 'Paylaşma' düğmesi yine çalışıyor.")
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
                tg.bilgi("Telegram bir dakikadır okunamıyor. 'Paylaşma' düğmesi düzelene kadar çalışmaz. "
                         "Düzelince haber vereceğim.")
            except Exception:
                pass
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
    elif (s["asama"] == "bitti" and datetime.fromisoformat(s["sonraki"]) > simdi
          and s["sonraki"] != (yeni := sonraki(simdi, hat.gunler).isoformat())):
        # Bekleyen iş yok; gün ya da üretim saati değiştiyse takvim yeniden kurulur.
        # Geçmiş tarih kaçırılmış çalışmadır, ertelenmez; ilerlet onu hemen başlatır.
        s = {**s, "sonraki": yeni}
        yaz(s, hat.durum())
        main.log(f"{hat.etiket}Takvim güncellendi: {yeni}")
    return s


if __name__ == "__main__":
    calis()
