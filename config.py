import os
from pathlib import Path

from dotenv import load_dotenv

PROJE = Path(__file__).resolve().parent
KOK = PROJE.parent.parent
load_dotenv(KOK / "_knowledge" / "credentials" / "master.env")
load_dotenv(PROJE / ".env", override=True)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
# Haber aramasında ana kaynak; yoksa ya da hata verirse OpenAI web araması kullanılır.
PERPLEXITY_API_KEY = os.getenv("PERPLEXITY_API_KEY", "")
PERPLEXITY_EFFORT = os.getenv("PERPLEXITY_EFFORT", "medium")
TG_TOKEN = os.getenv("LINKEDIN_TG_BOT_TOKEN", "")
TG_CHAT_ID = os.getenv("LINKEDIN_TG_CHAT_ID", "")
LI_CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID", "")
LI_CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET", "")
LI_TOKEN = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
LI_PERSON_URN = os.getenv("LINKEDIN_PERSON_URN", "")
# Orkeflow şirket sayfası: yalnız Community Management API ürünü olan ayrı LinkedIn uygulaması.
LI_ORG_CLIENT_ID = os.getenv("LINKEDIN_ORG_CLIENT_ID", "")
LI_ORG_CLIENT_SECRET = os.getenv("LINKEDIN_ORG_CLIENT_SECRET", "")
LI_ORG_TOKEN = os.getenv("LINKEDIN_ORG_ACCESS_TOKEN", "")
LI_ORG_URN = os.getenv("LINKEDIN_ORG_URN", "")
LI_ORG_SCOPE = os.getenv("LINKEDIN_ORG_SCOPE", "w_organization_social rw_organization_admin")
# kapali: şirket hattı çalışmaz; onizleme: üretir ve Telegram'a gösterir, paylaşmaz; acik: paylaşır.
SIRKET_MOD = os.getenv("SIRKET_MOD", "kapali").strip()

# Europe/Istanbul saatiyle. Üretim sabah yapılır, post aynı gün paylaşım saatinde çıkar.
URETIM_SAATI = os.getenv("URETIM_SAATI", "05:00")
PAYLASIM_SAATI = os.getenv("PAYLASIM_SAATI", "08:30")
GEC_KALMA_SAAT = float(os.getenv("GEC_KALMA_SAAT", "4"))
# Müşteri içeriği (Salı, Perşembe) kişisel profilde bu saatte çıkar.
SIRKET_PAYLASIM_SAATI = os.getenv("SIRKET_PAYLASIM_SAATI", "08:30")
# Perşembe tanıtılacak yeni blog yazısı bu akıştan okunur.
BLOG_RSS = os.getenv("BLOG_RSS", "https://orkeflow.com/blog/rss.xml")

MODEL_ARASTIRMA = "gpt-4.1"
MODEL_YAZAR = "gpt-4.1"
MODEL_KUCUK = "gpt-4.1-mini"
MODEL_GORSEL = "gpt-image-2"

# Sunucuda kalıcı disk (volume) yolu CIKTI_DIR ile verilir.
CIKTI = Path(os.getenv("CIKTI_DIR") or PROJE / "cikti")


def prompt(ad: str, **degerler: str) -> str:
    """prompts/<ad>.md dosyasını okur, {{ANAHTAR}} yerlerini doldurur. {{GORSEL_STIL}} ortak görsel tasarımdır."""
    metin = next((PROJE / "prompts").glob(f"*{ad}.md")).read_text(encoding="utf-8")
    if "{{GORSEL_STIL}}" in metin:
        metin = metin.replace("{{GORSEL_STIL}}", prompt("gorsel_stil").strip())
    for k, v in degerler.items():
        metin = metin.replace("{{" + k + "}}", v)
    return metin


def env_yaz(anahtar: str, deger: str) -> None:
    """Projenin .env dosyasında bir satırı ekler ya da günceller."""
    yol = PROJE / ".env"
    satirlar = yol.read_text(encoding="utf-8").splitlines() if yol.exists() else []
    satirlar = [s for s in satirlar if not s.startswith(anahtar + "=")]
    satirlar.append(f"{anahtar}={deger}")
    yol.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
