"""Tek kopyalı, kalıcı durumlu Railway çalışanı. Onay yok: 05:00 üretir, 08:30'da paylaşır."""
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import config
import main
import telegram_onay as tg

SAAT = ZoneInfo("Europe/Istanbul")
DURUM = config.CIKTI / "sunucu.json"
GUNLER = (0, 2, 4)  # Pazartesi, Çarşamba, Cuma
ESKI_ONAY_ASAMALARI = ("hazir", "bekliyor", "karar", "revize")
MAX_URETIM_DENEME = 3


def yaz(s):
    DURUM.parent.mkdir(parents=True, exist_ok=True)
    gecici = DURUM.with_suffix(".tmp")
    with gecici.open("w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    gecici.replace(DURUM)


def oku():
    return json.loads(DURUM.read_text(encoding="utf-8")) if DURUM.exists() else {}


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


def bitir(s, mesaj):
    s["asama"] = "bitti"
    yaz(s)
    main.log(mesaj)
    tg.bilgi(mesaj)


def baslat(s, simdi):
    """Zamanı gelen üretimi kurar; paylaşım saati planlanan günün saatidir, şimdinin değil."""
    gun = datetime.fromisoformat(s["sonraki"])
    return {"asama": "uretim", "sonraki": sonraki(simdi).isoformat(),
            "paylasim": _saate(gun, config.PAYLASIM_SAATI).isoformat(), "deneme": 0}


def adim(s):
    asama = s["asama"]
    simdi = datetime.now(SAAT)
    if asama == "uretim":
        if gec_kaldi(s, simdi):
            bitir(s, "Paylaşım saati kaçırıldı, bu post atlandı.")
            return
        if s["deneme"] >= MAX_URETIM_DENEME:
            bitir(s, f"Post {MAX_URETIM_DENEME} denemede üretilemedi, bu post atlandı.")
            return
        s["deneme"] += 1
        yaz(s)  # Hata olursa deneme sayısı korunur; üretim sonsuza dek tekrarlanmaz.
        k, post, gorsel, hatalar = main.hazirla()
        if hatalar:
            bitir(s, "Post kalite kontrolünden geçmedi, paylaşılmadı:\n- " + "\n- ".join(hatalar))
            return
        s.update(asama="planli", klasor=str(k), post=post, gorsel=str(k / "gorsel.png"))
        yaz(s)
        saat = datetime.fromisoformat(s["paylasim"]).strftime("%H:%M")
        tg.onizleme(post, gorsel, f"Bugünün postu hazır, {saat}'da kendiliğinden paylaşılacak.")
    elif asama == "planli":
        if simdi < datetime.fromisoformat(s["paylasim"]):
            return
        if gec_kaldi(s, simdi):
            bitir(s, "Paylaşım saati kaçırıldı, bu post atlandı.")
            return
        s["asama"] = "yayinlaniyor"
        yaz(s)  # Belirsiz gönderimler otomatik tekrarlanmaz.
        post_id = main.linkedin.paylas(s["post"], Path(s["gorsel"]).read_bytes())
        s.update(asama="yayinlandi", post_id=post_id)
        yaz(s)
    elif asama == "yayinlandi":
        # Geçmişte yinelenen kayıt da engellenir.
        try:
            gecmis = json.loads(main.GECMIS.read_text(encoding="utf-8"))
        except FileNotFoundError:
            gecmis = []
        if not any(x["post"] == s["post"] for x in gecmis):
            main.gecmise_ekle(s["post"])
        link = f"\nhttps://www.linkedin.com/feed/update/{s['post_id']}/" if s.get("post_id") else ""
        bitir(s, "LinkedIn'de paylaşıldı ✅" + link)
    elif asama == "yayinlaniyor":
        bitir(s, "LinkedIn gönderiminin sonucu belirsiz. Çift paylaşımı önlemek için durduruldu. Profilinizi kontrol edin.")


def calis():
    config.CIKTI.mkdir(parents=True, exist_ok=True)
    # Railway tek kopya ayarına ek olarak aynı diskte ikinci süreç engellenir.
    import fcntl
    with (config.CIKTI / "sunucu.lock").open("w") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for ad in ("OPENAI_API_KEY", "TG_TOKEN", "TG_CHAT_ID", "LI_TOKEN", "LI_PERSON_URN"):
            if not getattr(config, ad):
                raise RuntimeError(f"Eksik ayar: {ad}")
        s = gecis(oku())
        main.log(f"Sunucu hazır. Sonraki çalışma: {s['sonraki']}")
        hata_bildirildi = False
        while True:
            try:
                simdi = datetime.now(SAAT)
                if s["asama"] == "bitti":
                    if simdi < datetime.fromisoformat(s["sonraki"]):
                        time.sleep(15)
                        continue
                    s = baslat(s, simdi)
                    yaz(s)
                elif s["asama"] == "planli" and simdi < datetime.fromisoformat(s["paylasim"]):
                    time.sleep(15)
                    continue
                adim(s)
                hata_bildirildi = False
            except Exception as exc:
                # requests hataları anahtar içeren URL taşıyabilir. Değeri yazma.
                main.log(f"İş hatası: {type(exc).__name__}")
                s = oku()  # diske en son yazılmış güvenli aşama
                if not hata_bildirildi:
                    try:
                        tg.bilgi("LinkedIn otomasyonunda hata oluştu. Bağlantı ve hesap yetkileri kontrol edilmeli.")
                    except Exception:
                        pass
                    hata_bildirildi = True
                time.sleep(60)


def gecis(s):
    """İlk açılış ve onaylı eski sürümden kalan durum için güvenli başlangıç."""
    simdi = datetime.now(SAAT)
    if not s:
        s = {"asama": "bitti", "sonraki": sonraki(simdi).isoformat()}
        yaz(s)
    elif s["asama"] in ESKI_ONAY_ASAMALARI or (s["asama"] == "uretim" and "paylasim" not in s):
        s = {"asama": "bitti", "sonraki": s.get("sonraki") or sonraki(simdi).isoformat()}
        yaz(s)
        main.log("Onay bekleyen eski post kapatıldı")
        tg.bilgi("Onay bekleyen eski post kapatıldı. Bundan sonra paylaşım onaysız ve otomatik.")
    return s


if __name__ == "__main__":
    calis()
