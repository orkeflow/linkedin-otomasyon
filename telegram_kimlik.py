"""Tek seferlik: bota mesaj atan kişinin sohbet kimliğini bulur ve .env'e yazar."""
import requests

import config

if not config.TG_TOKEN:
    raise SystemExit("Önce LINKEDIN_TG_BOT_TOKEN .env dosyasına yazılmalı.")
guncel = requests.get(f"https://api.telegram.org/bot{config.TG_TOKEN}/getUpdates", timeout=30).json()
mesajlar = [u["message"] for u in guncel.get("result", []) if "message" in u]
if not mesajlar:
    raise SystemExit("Bota henüz mesaj gelmemiş. Telegram'da bota 'merhaba' yazıp tekrar dene.")
sohbet = mesajlar[-1]["chat"]
config.env_yaz("LINKEDIN_TG_CHAT_ID", str(sohbet["id"]))
print(f"Sohbet kimliği kaydedildi: {sohbet.get('first_name', '')} ({sohbet['id']})")
