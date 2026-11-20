import json
from datetime import date, timezone
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import sunucu as w


class SunucuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patches = [patch.object(w, "DURUM", self.root / "state.json"),
                        patch.object(w.main, "GECMIS", self.root / "gecmis.json"),
                        patch.object(w.blog, "GECMIS", self.root / "blog.json"),
                        patch.object(w.tg, "bilgi"), patch.object(w.main, "log")]
        for p in self.patches:
            p.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(lambda: [p.stop() for p in reversed(self.patches)])
        self.img = self.root / "image.png"
        self.img.write_bytes(b"image")

    def durum(self, asama):
        return dict(asama=asama, post="post", gorsel=str(self.img), tur=0,
                    haberler="haber", prompt="prompt", klasor=str(self.root),
                    offset=1, mesaj=42, secilen=None, bitis=time.time() + 60)

    def test_takvim(self):
        pazar = datetime(2026, 11, 8, 23, tzinfo=w.SAAT)
        self.assertEqual(w.sonraki(pazar).isoformat(), "2026-11-09T05:00:00+03:00")
        self.assertEqual(w.sonraki(w.sonraki(pazar)).weekday(), 2)
        cuma = datetime(2026, 11, 20, 5, tzinfo=w.SAAT)
        self.assertEqual(w.sonraki(cuma).isoformat(), "2026-11-22T05:00:00+03:00")
        self.assertEqual(w.sonraki(w.sonraki(cuma)).weekday(), 0)

    def test_kalici_onay_uretim_tekrarlanmaz(self):
        s = self.durum("hazir")
        with patch.object(w.tg, "onaya_gonder", return_value=(7, 42)), patch.object(w.main, "uret") as uret:
            w.adim(s)
            self.assertEqual(w.oku()["asama"], "bekliyor")
            self.assertEqual(w.oku()["bitis"], s["bitis"])
            uret.assert_not_called()

    def test_baska_sohbet_ve_eski_buton_onay_sayilmaz(self):
        s = self.durum("bekliyor")
        updates = [{"update_id": 2, "callback_query": {"id": "a", "data": "onay",
                    "message": {"message_id": 42, "chat": {"id": "wrong"}}}},
                   {"update_id": 3, "callback_query": {"id": "b", "data": "onay",
                    "message": {"message_id": 41, "chat": {"id": w.config.TG_CHAT_ID}}}}]
        with patch.object(w.tg, "_cagir", side_effect=[updates, {}, {}]):
            w.adim(s)
        self.assertEqual(w.oku()["asama"], "bekliyor")

    def test_onay_diske_telegram_okundu_olmadan_yazilir(self):
        s = self.durum("bekliyor")
        updates = [{"update_id": 2, "callback_query": {"id": "a", "data": "onay",
                    "message": {"message_id": 42, "chat": {"id": w.config.TG_CHAT_ID}}}}]
        def api(metot, **kw):
            if metot == "getUpdates":
                return updates
            self.assertEqual(w.oku()["asama"], "karar")
            return {}
        with patch.object(w.tg, "_cagir", side_effect=api):
            w.adim(s)
        self.assertEqual(w.oku()["buton"], "onay")

    def test_sure_dolunca_paylasilmaz(self):
        s = self.durum("bekliyor")
        s["bitis"] = 0
        with patch.object(w.tg, "_butonlari_kaldir"), patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(s)
            paylas.assert_not_called()
        self.assertEqual(w.oku()["asama"], "bitti")

    def test_belirsiz_paylasim_tekrarlanmaz(self):
        s = self.durum("karar")
        s.update(buton="onay", cevap="")
        with patch.object(w.main.linkedin, "paylas", side_effect=TimeoutError) as paylas:
            with self.assertRaises(TimeoutError):
                w.adim(s)
            s = w.oku()
            self.assertEqual(s["asama"], "yayinlaniyor")
            w.adim(s)
            self.assertEqual(paylas.call_count, 1)
        self.assertEqual(w.oku()["asama"], "bitti")

    def test_yayin_gecmisi_tekrarlanmaz(self):
        s = self.durum("yayinlandi")
        s["post_id"] = "urn:post"
        w.adim(s)
        s["asama"] = "yayinlandi"
        w.adim(s)
        self.assertEqual(len(json.loads(w.main.GECMIS.read_text(encoding="utf-8"))), 1)

    RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>Yeni yazi</title><link>https://orkeflow.com/blog/yeni</link>
<guid isPermaLink="true">https://orkeflow.com/blog/yeni</guid><description>Ozet &amp; detay</description>
<pubDate>Thu, 26 Nov 2026 06:00:00 GMT</pubDate></item>
<item><title>Eski yazi</title><link>https://orkeflow.com/blog/eski</link>
<guid isPermaLink="true">https://orkeflow.com/blog/eski</guid><description>Eski</description>
<pubDate>Fri, 06 Nov 2026 06:00:00 GMT</pubDate></item>
</channel></rss>"""

    def test_haber_penceresi_onceki_haber_gunu(self):
        p = w.main.pencere_baslangici
        self.assertEqual(p(date(2026, 11, 23)), date(2026, 11, 20))  # Pzt > Cuma
        self.assertEqual(p(date(2026, 11, 25)), date(2026, 11, 23))  # Çar > Pzt
        self.assertEqual(p(date(2026, 11, 27)), date(2026, 11, 25))  # Cuma > Çar
        self.assertEqual(p(date(2026, 11, 29)), date(2026, 11, 27))  # Paz > Cuma

    def test_blog_yeni_yazi_secimi(self):
        pazar = datetime(2026, 11, 29, 2, tzinfo=timezone.utc)
        y = w.blog.yeni_yazi(pazar, self.RSS)
        self.assertEqual(y["link"], "https://orkeflow.com/blog/yeni")
        self.assertEqual(y["ozet"], "Ozet & detay")
        w.blog.paylasildi(y["guid"])
        self.assertIsNone(w.blog.yeni_yazi(pazar, self.RSS))  # eski yazı 7 günden eski

    def test_pazar_blog_varsa_blog_yoksa_haber(self):
        yazi = {"guid": "g1", "baslik": "b", "ozet": "o", "link": "https://orkeflow.com/blog/x"}
        sonuc = (self.root, "ozet", "post", "", b"img")
        for zaman, yeni, beklenen in [("2026-11-29T05:00:00+03:00", yazi, "blog_uret"),
                                      ("2026-11-29T05:00:00+03:00", None, "uret"),
                                      ("2026-11-27T05:00:00+03:00", yazi, "uret")]:
            with patch.object(w.blog, "yeni_yazi", return_value=yeni), \
                 patch.object(w.main, "blog_uret", return_value=sonuc) as b, \
                 patch.object(w.main, "uret", return_value=sonuc) as u:
                s = {"asama": "uretim", "zaman": zaman, "sonraki": zaman}
                w.adim(s)
                (b if beklenen == "blog_uret" else u).assert_called_once()
                (u if beklenen == "blog_uret" else b).assert_not_called()
                self.assertEqual(w.oku().get("blog_guid"), "g1" if beklenen == "blog_uret" else None)

    def test_blog_akisi_hata_verirse_haber(self):
        sonuc = (self.root, "ozet", "post", "", b"img")
        with patch.object(w.blog, "yeni_yazi", side_effect=OSError), \
             patch.object(w.main, "uret", return_value=sonuc) as u:
            w.adim({"asama": "uretim", "zaman": "2026-11-29T05:00:00+03:00"})
            u.assert_called_once()

    def test_blog_paylasilinca_kaydedilir(self):
        s = self.durum("yayinlandi")
        s.update(post_id="urn:post", blog_guid="g1")
        w.adim(s)
        self.assertEqual(w.blog.paylasilanlar(), ["g1"])


if __name__ == "__main__":
    unittest.main()
