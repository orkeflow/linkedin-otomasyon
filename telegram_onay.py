"""Telegram bilgi verir. Müşteri içeriği önizlemesinde 'Paylaşma' düğmesi, kişisel not taslağında
Paylaş/Yeniden yaz/Vazgeç düğmeleri vardır. Kullanıcının notları (yazı, ses, fotoğraf) buradan okunur."""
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


def bilgi(metin: str, dugmeler: list[tuple[str, str]] | None = None) -> int:
    """Mesaj yollar, mesaj numarasını döner. dugmeler: [(yazı, veri), ...] tek sırada."""
    veri = {"chat_id": config.TG_CHAT_ID, "text": _kes(metin, 4096)}
    if dugmeler:
        veri["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": y, "callback_data": d} for y, d in dugmeler]]})
    return _cagir("sendMessage", data=veri)["message_id"]


def guncellemeler(offset: int) -> list:
    return _cagir("getUpdates", data={"offset": offset, "timeout": 0,
                                      "allowed_updates": json.dumps(["message", "callback_query"])})


def dosya_indir(file_id: str) -> bytes:
    """Telegram'daki ses ya da fotoğrafı indirir. Adres bot anahtarını içerir; kayda yazılmaz."""
    yol = _cagir("getFile", data={"file_id": file_id})["file_path"]
    r = requests.get(f"https://api.telegram.org/file/bot{config.TG_TOKEN}/{yol}", timeout=120)
    if not r.ok:
        raise RuntimeError(f"Telegram dosyası indirilemedi: {r.status_code}")
    return r.content


def dugme_cevapla(kimlik: str, metin: str) -> None:
    try:
        _cagir("answerCallbackQuery", data={"callback_query_id": kimlik, "text": metin})
    except Exception:
        pass  # süresi geçmiş düğmeye cevap verilemez; iş akışını etkilemez
