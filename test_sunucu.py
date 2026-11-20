import json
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


if __name__ == "__main__":
    unittest.main()
