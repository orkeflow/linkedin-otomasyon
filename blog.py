"""Pazar günleri orkeflow.com blogundaki yeni yazıyı LinkedIn'de tanıtmak için."""
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

import config

RSS = os.getenv("BLOG_RSS_URL", "https://orkeflow.com/blog/rss.xml")
GECMIS = config.CIKTI / "blog_paylasilanlar.json"
YENI_GUN = 7  # Yalnız son bir haftada yayınlanan yazı "yeni" sayılır.


def yazilari_ayikla(xml_metni: str) -> list[dict]:
    """RSS 2.0 akışındaki yazıları en yeni üstte olacak şekilde döner."""
    yazilar = []
    for item in ET.fromstring(xml_metni).iter("item"):
        al = lambda ad: (item.findtext(ad) or "").strip()
        link = al("link")
        try:
            tarih = parsedate_to_datetime(al("pubDate"))
        except (TypeError, ValueError):
            continue
        if not link.startswith("https://"):
            continue
        yazilar.append({"guid": al("guid") or link, "baslik": al("title"), "link": link,
                        "ozet": al("description"), "tarih": tarih.isoformat()})
    return sorted(yazilar, key=lambda y: y["tarih"], reverse=True)


def paylasilanlar() -> list[str]:
    try:
        return json.loads(GECMIS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []


def paylasildi(guid: str) -> None:
    kayit = paylasilanlar()
    if guid not in kayit:
        kayit.append(guid)
    GECMIS.parent.mkdir(parents=True, exist_ok=True)
    GECMIS.write_text(json.dumps(kayit[-200:], ensure_ascii=False, indent=1), encoding="utf-8")


def yeni_yazi(simdi: datetime | None = None, xml_metni: str | None = None) -> dict | None:
    """Son 7 günde yayınlanmış ve daha önce paylaşılmamış en yeni yazı; yoksa None."""
    if xml_metni is None:
        r = requests.get(RSS, timeout=30)
        r.raise_for_status()
        xml_metni = r.text
    sinir = (simdi or datetime.now(timezone.utc)) - timedelta(days=YENI_GUN)
    eski = set(paylasilanlar())
    for y in yazilari_ayikla(xml_metni):
        if datetime.fromisoformat(y["tarih"]) >= sinir and y["guid"] not in eski:
            return y
    return None


def paylasim_gorseli(link: str) -> bytes | None:
    """Sitenin yazı için ürettiği paylaşım görseli (og:image). Alınamazsa None."""
    try:
        sayfa = requests.get(link, timeout=30)
        sayfa.raise_for_status()
        m = (re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', sayfa.text)
             or re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', sayfa.text))
        if not m:
            return None
        gorsel = requests.get(m.group(1).replace("&amp;", "&"), timeout=60)
        gorsel.raise_for_status()
        return gorsel.content if gorsel.headers.get("Content-Type", "").startswith("image/") else None
    except requests.RequestException:
        return None
