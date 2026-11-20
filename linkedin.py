import re
from datetime import date

import requests

import config


def _surum() -> str:
    # LinkedIn sürümleri ~1 yıl yaşar; iki ay öncesini kullanmak hem yayında hem güncel olur.
    y, a = date.today().year, date.today().month - 2
    if a < 1:
        y, a = y - 1, a + 12
    return f"{y}{a:02d}"


def _basliklar(anahtar: str | None = None) -> dict:
    return {
        "Authorization": f"Bearer {anahtar or config.LI_TOKEN}",
        "LinkedIn-Version": _surum(),
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }


def _kacis(metin: str) -> str:
    # LinkedIn'in metin biçimi bu karakterleri özel sayar; kaçmazsa post kesilir.
    # '#' kaçırılmaz ki hashtag'ler tıklanabilir kalsın.
    return re.sub(r"([\\|{}@\[\]()<>*_~])", lambda m: "\\" + m.group(1), metin)


def paylas(metin: str, gorsel: bytes, yazar: str | None = None, anahtar: str | None = None) -> str:
    """Varsayılan kişisel profil; şirket sayfası için yazar=org URN, anahtar=org erişim anahtarı."""
    yazar, anahtar = yazar or config.LI_PERSON_URN, anahtar or config.LI_TOKEN
    if not (yazar and anahtar):
        raise RuntimeError("LinkedIn yetkisi yok: önce linkedin_yetki.py çalıştırılmalı.")
    r = requests.post("https://api.linkedin.com/rest/images?action=initializeUpload",
                      headers=_basliklar(anahtar), timeout=30,
                      json={"initializeUploadRequest": {"owner": yazar}})
    r.raise_for_status()
    yukleme = r.json()["value"]
    requests.put(yukleme["uploadUrl"], data=gorsel, timeout=120,
                 headers={"Authorization": f"Bearer {anahtar}"}).raise_for_status()

    r = requests.post("https://api.linkedin.com/rest/posts", headers=_basliklar(anahtar), timeout=30, json={
        "author": yazar,
        "commentary": _kacis(metin),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                         "thirdPartyDistributionChannels": []},
        "content": {"media": {"id": yukleme["image"]}},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    })
    if r.status_code >= 300:
        raise RuntimeError(f"LinkedIn post hatası {r.status_code}: {r.text[:300]}")
    return r.headers.get("x-restli-id", "")
