"""Radar: resmi AI hesaplarının X paylaşımlarından günün haber adaylarını çıkarır.

main.haberleri_bul bunu ilk kaynak olarak kullanır. Çıktı arama çıktısıyla aynı biçimdedir (numaralı
madde, Date, What happened, Why it matters, Source); böylece tarih, kaynak ve tekrar süzgeçleri aynen
çalışır. Buradaki her hata çağırana çıkar; çağıran kaydeder ve aramaya geçer, paylaşım durmaz.

Elle bakmak için: python radar.py [gün]   (LinkedIn'e ve Telegram'a dokunmaz)
"""
import re
from datetime import date, datetime, time, timedelta, timezone

import requests
from openai import OpenAI
from pydantic import BaseModel

import config

ai = OpenAI(api_key=config.OPENAI_API_KEY)

# Yalnız şirketlerin ve yöneticilerinin kendi hesapları. Haber derleyen hesap eklenmez: tek kaynaklı
# söylenti onaysız paylaşıma girmesin.
HESAPLAR = [
    "OpenAI", "OpenAIDevs", "sama",
    "AnthropicAI", "claudeai",
    "GoogleDeepMind", "GeminiApp", "OfficialLoganK", "sundarpichai",
    "AIatMeta",
    "GoogleWorkspace", "MSFTCopilot", "WhatsApp",  # Microsoft 365 hesabı 2026-09'da Copilot hesabına taşındı
]
AKTOR = "xquik~x-tweet-scraper"
HESAP_BASI = 10  # hesap başına en yeni kaç paylaşım okunur (ücret paylaşım başınadır)
UST_SINIR_USD = "0.25"  # tek okumanın en çok tutabileceği ücret; fiyat değişirse fatura büyümesin


def _apify(girdi: dict) -> list:
    """Okumayı çalıştırır, kayıtları döner. Anahtarlar sırayla denenir: birinin kotası dolduysa öbürü.
    Anahtar adrese değil başlığa yazılır; hata iletisinde yalnız durum kodu bulunur."""
    son = "anahtar yok"
    for anahtar in config.APIFY_KEYS:
        r = requests.post(f"https://api.apify.com/v2/acts/{AKTOR}/run-sync-get-dataset-items",
                          headers={"Authorization": f"Bearer {anahtar}"},
                          params={"maxTotalChargeUsd": UST_SINIR_USD}, json=girdi, timeout=330)
        if r.ok:
            return r.json()
        son = f"HTTP {r.status_code}"
    raise RuntimeError(f"Apify cevap vermedi ({son})")


def _an(ham) -> datetime | None:
    """Paylaşım zamanı. Kaynak iki biçim döndürür: 'Sat Nov 28 14:03:11 +0000 2026' ya da ISO."""
    try:
        return datetime.strptime(str(ham), "%a %b %d %H:%M:%S %z %Y")
    except ValueError:
        pass
    try:
        an = datetime.fromisoformat(str(ham))
    except ValueError:
        return None
    return an if an.tzinfo else an.replace(tzinfo=timezone.utc)


def tweetleri_topla(baslangic: date) -> list[dict]:
    """HESAPLAR'ın `baslangic` gününden (UTC 00:00) bugüne kendi paylaşımları; retweet ve yanıt atılır.
    Her kayıt: hesap, metin, url, tarih (UTC günü), begeni."""
    sinir = datetime.combine(baslangic, time.min, tzinfo=timezone.utc)
    # maxItems koşunun toplam sınırıdır, hesap başına sınır maxItemsPerTarget. Retweet ve yanıtlar kaynakta
    # elenir: hem ücrete girmez hem hesabın payını doldurmaz.
    ham = _apify({"twitterHandles": HESAPLAR, "maxItemsPerTarget": HESAP_BASI,
                  "maxItems": HESAP_BASI * len(HESAPLAR),
                  "tweetTypes": {"excludeReplies": True, "excludeRetweets": True},
                  "since": sinir.strftime("%Y-%m-%d_%H:%M:%S_UTC")})
    resmi = {h.lower() for h in HESAPLAR}
    tweetler, gorulen = [], set()
    for t in ham:
        if not isinstance(t, dict) or t.get("type") == "error" or t.get("noResults") \
                or t.get("isRetweet") or t.get("isReply"):
            continue
        yazar = t.get("author") if isinstance(t.get("author"), dict) else {}
        hesap = yazar.get("userName") or yazar.get("username") or t.get("username") or ""
        metin = (t.get("text") or t.get("fullText") or "").strip()
        url = t.get("url") or t.get("twitterUrl") or ""
        an = _an(t.get("createdAt") or t.get("created_at"))
        if hesap.lower() not in resmi or not metin or not url.startswith("https://") or url in gorulen \
                or not an or an < sinir:
            continue
        gorulen.add(url)
        tweetler.append({"hesap": hesap, "metin": metin, "url": url,
                         "tarih": an.astimezone(timezone.utc).date(), "begeni": t.get("likeCount") or 0})
    return tweetler


class Haber(BaseModel):
    tweet_no: int
    baslik: str
    ne_oldu: str
    neden_onemli: str


class Secim(BaseModel):
    haberler: list[Haber]


EN_COK = 3


def _tek_satir(metin: str) -> str:
    """Model çıktısını tek satıra indirir, adresleri atar: maddenin tek adresi kaynak satırındaki olmalı
    ve satır başı yeni bir numaralı madde gibi okunmamalı (main.maddelere_bol, main._kaynak)."""
    return " ".join(re.sub(r"https?://\S+", "", metin).split())


def haberlere_cevir(tweetler: list[dict]) -> str:
    """Paylaşımlardan işletme sahibini ilgilendiren duyuruları seçtirir, arama çıktısıyla aynı biçimde
    döner. Kaynak adresi ve tarih modelden değil paylaşımın kendisinden alınır; model yalnız numara verir."""
    if not tweetler:
        return ""
    liste = "\n\n".join(f"[{i}] @{t['hesap']} | {t['tarih'].isoformat()} | {t['begeni']} likes\n{t['metin']}"
                        for i, t in enumerate(tweetler, 1))
    cevap = ai.beta.chat.completions.parse(
        model=config.MODEL_YAZAR, response_format=Secim,
        messages=[{"role": "user", "content": config.prompt("radar_ozet", TWEETLER=liste)}])
    secim = cevap.choices[0].message.parsed
    if secim is None:
        raise ValueError("Radar seçimi okunamadı")
    maddeler, kullanilan = [], set()
    for h in secim.haberler:
        baslik, ne_oldu, neden = _tek_satir(h.baslik), _tek_satir(h.ne_oldu), _tek_satir(h.neden_onemli)
        if not 1 <= h.tweet_no <= len(tweetler) or h.tweet_no in kullanilan or not (baslik and ne_oldu):
            continue
        kullanilan.add(h.tweet_no)
        t = tweetler[h.tweet_no - 1]
        maddeler.append(f"{len(maddeler) + 1}. {baslik}\n   Date: {t['tarih'].isoformat()}\n"
                        f"   What happened: {ne_oldu}\n   Why it matters: {neden}\n   Source: {t['url']}")
        if len(maddeler) == EN_COK:
            break
    return "\n\n".join(maddeler)


def ara(baslangic: date) -> str:
    """`baslangic` gününden beri resmi hesaplarda duyurulan haberler; yoksa boş metin."""
    return haberlere_cevir(tweetleri_topla(baslangic))


if __name__ == "__main__":
    import sys
    from collections import Counter

    gun = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    bulunan = tweetleri_topla(date.today() - timedelta(days=gun))
    print(f"Son {gun} gün: {len(bulunan)} paylaşım", dict(Counter(t["hesap"] for t in bulunan)))
    print(haberlere_cevir(bulunan) or "(haber yok)")
