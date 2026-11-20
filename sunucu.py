"""Tek kopyalı, kalıcı durumlu Railway çalışanı. Yerel main.py değişmez."""
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import blog
import config
import main
import telegram_onay as tg

SAAT = ZoneInfo("Europe/Istanbul")
GUNLER = (0, 2, 4, 6)  # Pazartesi, Çarşamba, Cuma, Pazar
BLOG_GUNU = 6  # Pazar: son haftada yeni blog yazısı varsa o tanıtılır, yoksa AI haberi
DURUM = config.CIKTI / "sunucu.json"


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


def sonraki(simdi):
    for i in range(8):
        aday = (simdi + timedelta(days=i)).replace(hour=5, minute=0, second=0, microsecond=0)
        if aday.weekday() in GUNLER and aday > simdi:
            return aday


def blog_yazisi(s):
    """Pazar görevi ise ve son haftada yeni blog yazısı varsa onu döner; yoksa None (AI haberi)."""
    zaman = datetime.fromisoformat(s["zaman"]) if s.get("zaman") else datetime.now(SAAT)
    if zaman.weekday() != BLOG_GUNU:
        return None
    try:
        yazi = blog.yeni_yazi()
    except Exception as exc:
        main.log(f"Blog akışı okunamadı ({type(exc).__name__}), AI haberine geçiliyor")
        return None
    if not yazi:
        main.log("Son haftada yeni blog yazısı yok, AI haberine geçiliyor")
    return yazi


def bitir(s, mesaj):
    s["asama"] = "bitti"
    yaz(s)
    main.log(mesaj)
    tg.bilgi(mesaj)


def adim(s):
    asama = s["asama"]
    if asama == "uretim":
        yazi = blog_yazisi(s)
        if yazi:
            k, haberler, post, prompt, _ = main.blog_uret(yazi)
            s["blog_guid"] = yazi["guid"]
        else:
            k, haberler, post, prompt, _ = main.uret()
        s.update(asama="hazir", klasor=str(k), haberler=haberler, post=post,
                 prompt=prompt, gorsel=str(k / "gorsel.png"), tur=0)
        yaz(s)
    elif asama == "hazir":
        offset, mesaj = tg.onaya_gonder(s["post"], Path(s["gorsel"]).read_bytes(), s["tur"])
        s.update(asama="bekliyor", offset=offset, mesaj=mesaj, secilen=None,
                 bitis=time.time() + config.ONAY_BEKLEME_SAAT * 3600)
        yaz(s)
    elif asama == "bekliyor":
        if time.time() >= s["bitis"]:
            bitir(s, "Cevap gelmedi, bu post paylaşılmadı.")
            tg._butonlari_kaldir(s["mesaj"])
            return
        updates = tg._cagir("getUpdates", timeout=60, data={
            "offset": s["offset"], "timeout": 30, "allowed_updates": tg.GUNCELLEME_TURLERI})
        for u in updates:
            cb = u.get("callback_query")
            m = (cb or {}).get("message") or u.get("message") or {}
            uygun = str(m.get("chat", {}).get("id")) == str(config.TG_CHAT_ID)
            if cb:
                uygun = uygun and m.get("message_id") == s["mesaj"] and not s["secilen"]
                etiket = cb.get("data")
                uygun = uygun and etiket in ("onay", "iptal", "metin", "gorsel", "ikisi")
                if uygun:
                    s["secilen"] = etiket
                    if etiket in ("onay", "iptal"):
                        s.update(asama="karar", cevap="", buton=etiket)
                s["offset"] = u["update_id"] + 1
                yaz(s)  # Telegram bir sonraki offset ile okundu saymadan önce sakla.
                tg._cagir("answerCallbackQuery", data={"callback_query_id": cb["id"],
                          "text": "Tamam" if uygun else "Bu eski bir mesaj."})
                if uygun:
                    tg._butonlari_kaldir(s["mesaj"])
                    if etiket in tg.DEGISIKLIK_SORUSU:
                        tg.bilgi(tg.DEGISIKLIK_SORUSU[etiket])
            else:
                if uygun and m.get("text"):
                    s.update(asama="karar", cevap=m["text"], buton=s["secilen"])
                s["offset"] = u["update_id"] + 1
                yaz(s)
            if s["asama"] == "karar":
                break
    elif asama == "karar":
        etiket = s["buton"]
        karar = ({"etiket": etiket, "metin_istegi": s["cevap"], "gorsel_istegi": s["cevap"]}
                 if etiket else main.cevabi_sinifla(s["cevap"]))
        etiket = karar["etiket"]
        if etiket == "iptal":
            bitir(s, "Tamam, bu post paylaşılmadı.")
        elif etiket == "onay":
            s["asama"] = "yayinlaniyor"
            yaz(s)  # Belirsiz gönderimler otomatik tekrarlanmaz.
            post_id = main.linkedin.paylas(s["post"], Path(s["gorsel"]).read_bytes())
            s.update(asama="yayinlandi", post_id=post_id)
            yaz(s)
        elif s["tur"] >= config.MAX_REVIZE:
            bitir(s, "Revize hakkı doldu, post paylaşılmadı.")
        else:
            s.update(asama="revize", karar=karar)
            yaz(s)
    elif asama == "revize":
        karar = s["karar"]
        post, prompt = s["post"], s["prompt"]
        if karar["etiket"] in ("metin", "ikisi"):
            post = main.sohbet(config.MODEL_YAZAR, config.prompt("metin_revize",
                HABERLER=s["haberler"], POST=post, ISTEK=karar["metin_istegi"] or s["cevap"]))
            post = main.sinira_indir(post, s["haberler"])
        gorsel = s["gorsel"]
        if karar["etiket"] in ("gorsel", "ikisi"):
            prompt = main.sohbet(config.MODEL_YAZAR, config.prompt("gorsel_revize",
                POST=post, GORSEL_PROMPT=prompt, ISTEK=karar["gorsel_istegi"] or s["cevap"]))
            gorsel = str(Path(s["klasor"]) / f"gorsel_revize{s['tur'] + 1}.png")
            Path(gorsel).write_bytes(main.gorsel_ciz(prompt))
        s.update(asama="hazir", post=post, prompt=prompt, gorsel=gorsel, tur=s["tur"] + 1)
        yaz(s)
    elif asama == "yayinlandi":
        # Geçmişte yinelenen kayıt da engellenir.
        try:
            gecmis = json.loads(main.GECMIS.read_text(encoding="utf-8"))
        except FileNotFoundError:
            gecmis = []
        if not any(x["post"] == s["post"] for x in gecmis):
            main.gecmise_ekle(s["post"])
        if s.get("blog_guid"):
            blog.paylasildi(s["blog_guid"])
        bitir(s, "LinkedIn'de paylaşıldı ✅")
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
        s = oku()
        if not s:
            s = {"asama": "bitti", "sonraki": sonraki(datetime.now(SAAT)).isoformat()}
            yaz(s)
        main.log(f"Sunucu hazır. Sonraki çalışma: {s['sonraki']}")
        hata_bildirildi = False
        while True:
            try:
                if s["asama"] == "bitti":
                    if datetime.now(SAAT) < datetime.fromisoformat(s["sonraki"]):
                        time.sleep(15)
                        continue
                    s = {"asama": "uretim", "zaman": s["sonraki"],
                         "sonraki": sonraki(datetime.now(SAAT)).isoformat()}
                    yaz(s)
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


if __name__ == "__main__":
    calis()
