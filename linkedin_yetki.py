"""Tek seferlik LinkedIn girişi. Tarayıcı açılır, onay verilir, anahtar .env'e yazılır.

  python linkedin_yetki.py            kişisel profil (LINKEDIN_CLIENT_ID/SECRET)

LinkedIn uygulamasının Auth sekmesine yönlendirme adresi olarak şunu ekle:
  http://localhost:8765/callback
Anahtar 60 gün geçerlidir; bitince bu dosyayı yeniden çalıştır.
"""
import secrets
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

import config

YONLENDIRME = "http://localhost:8765/callback"
durum = secrets.token_urlsafe(16)
gelen = {}


class Karsilayici(BaseHTTPRequestHandler):
    def do_GET(self):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        if q.get("state") == durum:
            gelen.update(q)
            mesaj = "Tamam, bu pencereyi kapatabilirsin."
        else:
            # Eski bir giriş sekmesinden gelen dönüş; yok say, doğru sekmeyi beklemeye devam et.
            mesaj = "Bu eski bir giriş sayfası. Lütfen en son açılan LinkedIn sekmesini kullan."
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(mesaj.encode())

    def log_message(self, *a):
        pass


kimlik, sir, kapsam = config.LI_CLIENT_ID, config.LI_CLIENT_SECRET, "openid profile w_member_social"
if not (kimlik and sir):
    raise SystemExit("Önce LINKEDIN_CLIENT_ID ve LINKEDIN_CLIENT_SECRET .env dosyasına yazılmalı.")

adres = "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode({
    "response_type": "code", "client_id": kimlik, "redirect_uri": YONLENDIRME,
    "state": durum, "scope": kapsam})
print("Tarayıcıda LinkedIn girişi açılıyor...")
webbrowser.open(adres)
sunucu = HTTPServer(("localhost", 8765), Karsilayici)
while "code" not in gelen and "error" not in gelen:
    sunucu.handle_request()

if gelen.get("state") != durum or "code" not in gelen:
    raise SystemExit(f"Giriş başarısız: {gelen.get('error_description') or gelen.get('error')}")

r = requests.post("https://www.linkedin.com/oauth/v2/accessToken", timeout=30, data={
    "grant_type": "authorization_code", "code": gelen["code"], "redirect_uri": YONLENDIRME,
    "client_id": kimlik, "client_secret": sir})
r.raise_for_status()
token = r.json()["access_token"]

kim = requests.get("https://api.linkedin.com/v2/userinfo", timeout=30,
                   headers={"Authorization": f"Bearer {token}"}).json()
config.env_yaz("LINKEDIN_ACCESS_TOKEN", token)
config.env_yaz("LINKEDIN_PERSON_URN", f"urn:li:person:{kim['sub']}")
print(f"LinkedIn bağlandı: {kim.get('name', '')}")
