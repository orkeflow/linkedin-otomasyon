"""Telegram yalnız bilgi verir; paylaşım onayı yoktur."""
import requests

import config

API = "https://api.telegram.org/bot{}/{}"


def _cagir(metot: str, **kw):
    r = requests.post(API.format(config.TG_TOKEN, metot), timeout=kw.pop("timeout", 60), **kw)
    veri = r.json()
    if not veri.get("ok"):
        raise RuntimeError(f"Telegram {metot} hatası: {veri.get('description')}")
    return veri["result"]


def onizleme(metin: str, gorsel: bytes, baslik: str) -> None:
    """Görseli ve post metnini tek mesajda yollar (açıklama sınırı 1024 karakter)."""
    _cagir("sendPhoto", data={"chat_id": config.TG_CHAT_ID, "caption": f"{baslik}\n\n{metin}"[:1024]},
           files={"photo": ("gorsel.png", gorsel, "image/png")}, timeout=120)


def bilgi(metin: str) -> None:
    _cagir("sendMessage", data={"chat_id": config.TG_CHAT_ID, "text": metin})
