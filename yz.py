"""Yapay zeka: sahibin ChatGPT uyeligi (Codex), Proje Panosu'ndaki gecit uzerinden.

Kullanici karari (2026-12-09): API kullanilmaz. Yaziyi Codex yazar; Codex olmazsa gecit Claude Code'a
(uyelik) gecer. Gorseli yalniz Codex cizer ve gorsele yalniz Codex bakar; olmazsa YzHatasi (o gun post yok).
Gecit ayni Railway projesinde, ic agda: YZ_GECIT_ADRESI (ornek http://pano.railway.internal:8080).
"""
import base64

import requests
from pydantic import BaseModel

import config


class YzHatasi(RuntimeError):
    """Metin anahtar icermez."""


def _iste(yol: str, govde: dict, zaman: int) -> dict:
    if not config.YZ_GECIT_ADRESI or not config.YZ_GECIT_ANAHTARI:
        raise YzHatasi("Yapay zeka geçidi tanımlı değil")
    try:
        r = requests.post(config.YZ_GECIT_ADRESI.rstrip("/") + yol, json=govde, timeout=zaman,
                          headers={"x-gecit-anahtari": config.YZ_GECIT_ANAHTARI})
    except requests.RequestException as exc:
        raise YzHatasi(f"Yapay zeka geçidine ulaşılamadı ({type(exc).__name__})") from None
    if r.status_code != 200:
        try:
            neden = r.json().get("hata", "")
        except ValueError:
            neden = ""
        raise YzHatasi(f"Yapay zeka geçidi {r.status_code} döndü {neden[:160]}".strip())
    return r.json()


def metin(girdi: str, *, sistem: str = "", arama: bool = False) -> str:
    """Serbest metin. arama=True ise Codex canlı web araması yapabilir."""
    return _iste("/yz/metin", {"sistem": sistem, "girdi": girdi, "arama": arama}, 900 if arama else 600)["metin"]


def json_(girdi: str, sema: dict, *, sistem: str = "", gorseller: list[bytes] | None = None) -> dict:
    """JSON şemasına uyan tek nesne. gorseller verilirse Codex onlara da bakar (Claude yedeği yok)."""
    govde = {"sistem": sistem, "girdi": girdi, "sema": sema,
             "gorseller": [base64.b64encode(g).decode() for g in gorseller or []]}
    veri = _iste("/yz/metin", govde, 600)["json"]
    if not isinstance(veri, dict):
        raise YzHatasi("Yapay zeka JSON döndürmedi")
    return veri


def json_model(girdi: str, model: type[BaseModel], *, gorseller: list[bytes] | None = None):
    """Pydantic modeline uyan cevap; uymazsa pydantic hatası (eski 'okunamadı' davranışı gibi)."""
    return model.model_validate(json_(girdi, model.model_json_schema(), gorseller=gorseller))


def gorsel(istem: str, tuval: bytes | None = None) -> bytes:
    """PNG. Yalnız Codex çizer; çizemezse YzHatasi."""
    govde = {"istem": istem, "tuval": base64.b64encode(tuval).decode() if tuval else None}
    return base64.b64decode(_iste("/yz/gorsel", govde, 600)["png"])
