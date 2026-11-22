import re
import time
from datetime import date
from urllib.parse import quote

import requests

import config


def _surum() -> str:
    # LinkedIn sürümleri ~1 yıl yaşar; iki ay öncesini kullanmak hem yayında hem güncel olur.
    y, a = date.today().year, date.today().month - 2
    if a < 1:
        y, a = y - 1, a + 12
    return f"{y}{a:02d}"


def _basliklar() -> dict:
    return {
        "Authorization": f"Bearer {config.LI_TOKEN}",
        "LinkedIn-Version": _surum(),
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }


def _kacis(metin: str) -> str:
    # LinkedIn'in metin biçimi bu karakterleri özel sayar; kaçmazsa post kesilir.
    # '#' kaçırılmaz ki hashtag'ler tıklanabilir kalsın.
    return re.sub(r"([\\|{}@\[\]()<>*_~])", lambda m: "\\" + m.group(1), metin)


def paylas(metin: str, gorsel: bytes | None) -> str:
    """Kişisel profile post paylaşır; gorsel None ise yalnız yazı."""
    yazar, anahtar = config.LI_PERSON_URN, config.LI_TOKEN
    if not (yazar and anahtar):
        raise RuntimeError("LinkedIn yetkisi yok: önce linkedin_yetki.py çalıştırılmalı.")
    govde = {
        "author": yazar,
        "commentary": _kacis(metin),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                         "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if gorsel is not None:
        r = requests.post("https://api.linkedin.com/rest/images?action=initializeUpload",
                          headers=_basliklar(), timeout=30,
                          json={"initializeUploadRequest": {"owner": yazar}})
        r.raise_for_status()
        yukleme = r.json()["value"]
        requests.put(yukleme["uploadUrl"], data=gorsel, timeout=120,
                     headers={"Authorization": f"Bearer {anahtar}"}).raise_for_status()
        govde["content"] = {"media": {"id": yukleme["image"]}}

    r = requests.post("https://api.linkedin.com/rest/posts", headers=_basliklar(), timeout=30, json=govde)
    if r.status_code >= 300:
        raise RuntimeError(f"LinkedIn post hatası {r.status_code}: {r.text[:300]}")
    return r.headers.get("x-restli-id", "")


def yorum_yaz(post_urn: str, metin: str) -> None:
    """Postun altına profil sahibi adına yorum yazar (link ilk yorumda durur).
    Post yeni çıktığı için kısa beklenir, bir kez tekrar denenir."""
    adres = f"https://api.linkedin.com/rest/socialActions/{quote(post_urn, safe='')}/comments"
    for _ in range(2):
        time.sleep(5)
        r = requests.post(adres, headers=_basliklar(), timeout=30, json={
            "actor": config.LI_PERSON_URN, "object": post_urn, "message": {"text": metin}})
        if r.status_code < 300:
            return
    raise RuntimeError(f"LinkedIn yorum hatası {r.status_code}: {r.text[:300]}")
