"""Telegram bilgi verir. Yalnız müşteri içeriği önizlemesinde 'Paylaşma' düğmesi vardır."""
import json

import requests

import config

API = "https://api.telegram.org/bot{}/{}"


def _cagir(metot: str, **kw):
    r = requests.post(API.format(config.TG_TOKEN, metot), timeout=kw.pop("timeout", 60), **kw)
    veri = r.json()
    if not veri.get("ok"):
        raise RuntimeError(f"Telegram {metot} hatası: {veri.get('description')}")
    return veri["result"]


def _kes(metin: str, sinir: int = 1024) -> str:
    # Telegram sınırı UTF-16 birimiyle sayar; emoji iki birim tutar.
    while len(metin.encode("utf-16-le")) // 2 > sinir:
        metin = metin[:-1]
    return metin


def onizleme(metin: str, gorsel: bytes, baslik: str, dugme: tuple[str, str] | None = None) -> None:
    """Görseli ve post metnini tek mesajda yollar (açıklama sınırı 1024). dugme: (yazı, veri)."""
    veri = {"chat_id": config.TG_CHAT_ID, "caption": _kes(f"{baslik}\n\n{metin}")}
    if dugme:
        veri["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": dugme[0], "callback_data": dugme[1]}]]})
    _cagir("sendPhoto", data=veri, files={"photo": ("gorsel.png", gorsel, "image/png")}, timeout=120)


def bilgi(metin: str) -> None:
    _cagir("sendMessage", data={"chat_id": config.TG_CHAT_ID, "text": metin})


def guncellemeler(offset: int) -> list:
    return _cagir("getUpdates", data={"offset": offset, "timeout": 0,
                                      "allowed_updates": json.dumps(["callback_query"])})


def dugme_cevapla(kimlik: str, metin: str) -> None:
    try:
        _cagir("answerCallbackQuery", data={"callback_query_id": kimlik, "text": metin})
    except Exception:
        pass  # süresi geçmiş düğmeye cevap verilemez; iş akışını etkilemez
