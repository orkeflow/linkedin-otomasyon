"""Tek seferlik LinkedIn girişi. Tarayıcı açılır, onay verilir, anahtar .env'e yazılır.

  python linkedin_yetki.py            kişisel profil (LINKEDIN_CLIENT_ID/SECRET)
  python linkedin_yetki.py --sirket   Orkeflow sayfası (LINKEDIN_ORG_CLIENT_ID/SECRET, ayrı uygulama)

LinkedIn uygulamasının Auth sekmesine yönlendirme adresi olarak şunu ekle:
  http://localhost:8765/callback
Anahtar 60 gün geçerlidir; bitince bu dosyayı yeniden çalıştır.
"""
import secrets
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

import config
import linkedin

YONLENDIRME = "http://localhost:8765/callback"
SIRKET = "--sirket" in sys.argv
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


if SIRKET:
    kimlik, sir, kapsam = config.LI_ORG_CLIENT_ID, config.LI_ORG_CLIENT_SECRET, config.LI_ORG_SCOPE
    eksik = "LINKEDIN_ORG_CLIENT_ID ve LINKEDIN_ORG_CLIENT_SECRET"
else:
    kimlik, sir, kapsam = config.LI_CLIENT_ID, config.LI_CLIENT_SECRET, "openid profile w_member_social"
    eksik = "LINKEDIN_CLIENT_ID ve LINKEDIN_CLIENT_SECRET"
if not (kimlik and sir):
    raise SystemExit(f"Önce {eksik} .env dosyasına yazılmalı.")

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

if SIRKET:
    config.env_yaz("LINKEDIN_ORG_ACCESS_TOKEN", token)
    r = requests.get("https://api.linkedin.com/rest/organizationAcls?q=roleAssignee&state=APPROVED",
                     headers=linkedin._basliklar(token), timeout=30)
    sayfalar = [e.get("organization") or e.get("organizationalTarget") for e in r.json().get("elements", [])
                if e.get("role") in ("ADMINISTRATOR", "CONTENT_ADMINISTRATOR")] if r.ok else []
    if len(sayfalar) == 1:
        config.env_yaz("LINKEDIN_ORG_URN", sayfalar[0])
        print(f"Orkeflow sayfası bağlandı: {sayfalar[0]}")
    else:
        print(f"Sayfa kendiliğinden seçilemedi (durum {r.status_code}, sayfalar {sayfalar}). "
              "LINKEDIN_ORG_URN elle yazılmalı: urn:li:organization:<sayfa numarası>.")
else:
    kim = requests.get("https://api.linkedin.com/v2/userinfo", timeout=30,
                       headers={"Authorization": f"Bearer {token}"}).json()
    config.env_yaz("LINKEDIN_ACCESS_TOKEN", token)
    config.env_yaz("LINKEDIN_PERSON_URN", f"urn:li:person:{kim['sub']}")
    print(f"LinkedIn bağlandı: {kim.get('name', '')}")
