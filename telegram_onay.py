import json
import time

import requests

import config

API = "https://api.telegram.org/bot{}/{}"
GUNCELLEME_TURLERI = json.dumps(["message", "callback_query"])

BUTONLAR = {"inline_keyboard": [
    [{"text": "✅ Paylaş", "callback_data": "onay"},
     {"text": "❌ Paylaşma", "callback_data": "iptal"}],
    [{"text": "✏️ Metni değiştir", "callback_data": "metin"},
     {"text": "🎨 Görseli değiştir", "callback_data": "gorsel"}],
    [{"text": "🔄 İkisini de değiştir", "callback_data": "ikisi"}],
]}
DEGISIKLIK_SORUSU = {
    "metin": "Metinde ne değişsin? Kısaca yaz.",
    "gorsel": "Görselde ne değişsin? Kısaca yaz.",
    "ikisi": "Metinde ve görselde ne değişsin? Kısaca yaz.",
}


def _cagir(metot: str, **kw):
    r = requests.post(API.format(config.TG_TOKEN, metot), timeout=kw.pop("timeout", 60), **kw)
    veri = r.json()
    if not veri.get("ok"):
        raise RuntimeError(f"Telegram {metot} hatası: {veri.get('description')}")
    return veri["result"]


def _son_offset() -> int:
    """Gönderimden önceki eski mesajları atlamak için sıradaki offset."""
    guncel = _cagir("getUpdates", data={"timeout": 0, "allowed_updates": GUNCELLEME_TURLERI})
    return guncel[-1]["update_id"] + 1 if guncel else 0


def onaya_gonder(metin: str, gorsel: bytes, tur: int) -> tuple[int, int]:
    """Görseli ve butonlu onay mesajını yollar; (offset, mesaj_id) döner."""
    offset = _son_offset()
    _cagir("sendPhoto", data={"chat_id": config.TG_CHAT_ID},
           files={"photo": ("gorsel.png", gorsel, "image/png")}, timeout=120)
    baslik = "İşte bugünkü LinkedIn postunuz" + (f" (revize {tur})" if tur else "")
    mesaj = _cagir("sendMessage", data={
        "chat_id": config.TG_CHAT_ID,
        "text": f"{baslik}:\n-----------------------\n\n{metin}\n\n-----------------------\n"
                "Bir buton seç ya da ne istediğini yaz.",
        "reply_markup": json.dumps(BUTONLAR),
    })
    return offset, mesaj["message_id"]


def _butonlari_kaldir(mesaj_id: int) -> None:
    try:
        _cagir("editMessageReplyMarkup", data={"chat_id": config.TG_CHAT_ID, "message_id": mesaj_id})
    except RuntimeError:
        pass


def cevap_bekle(offset: int, mesaj_id: int) -> tuple[str | None, str | None]:
    """(buton, yazı) döner. Butonsuz yazı: (None, yazı). Süre dolarsa (None, None).

    Değişiklik butonuna basılırsa ne değişeceği sorulur ve gelen yazı birlikte döner.
    """
    bitis = time.time() + config.ONAY_BEKLEME_SAAT * 3600
    secilen = None
    while time.time() < bitis:
        try:
            guncel = _cagir("getUpdates", timeout=70, data={
                "offset": offset, "timeout": 50, "allowed_updates": GUNCELLEME_TURLERI})
        except requests.RequestException:
            time.sleep(10)
            continue
        for u in guncel:
            offset = u["update_id"] + 1
            if cb := u.get("callback_query"):
                if cb.get("message", {}).get("message_id") != mesaj_id or secilen:
                    _cagir("answerCallbackQuery", data={"callback_query_id": cb["id"],
                                                        "text": "Bu eski bir mesaj."})
                    continue
                _cagir("answerCallbackQuery", data={"callback_query_id": cb["id"]})
                _butonlari_kaldir(mesaj_id)
                secilen = cb["data"]
                if secilen in ("onay", "iptal"):
                    _cagir("getUpdates", data={"offset": offset, "timeout": 0})  # okundu say
                    return secilen, ""
                bilgi(DEGISIKLIK_SORUSU[secilen])
                continue
            m = u.get("message") or {}
            if str(m.get("chat", {}).get("id")) == str(config.TG_CHAT_ID) and m.get("text"):
                _cagir("getUpdates", data={"offset": offset, "timeout": 0})  # okundu say
                if not secilen:
                    _butonlari_kaldir(mesaj_id)
                return secilen, m["text"]
    return None, None


def bilgi(metin: str) -> None:
    _cagir("sendMessage", data={"chat_id": config.TG_CHAT_ID, "text": metin})
