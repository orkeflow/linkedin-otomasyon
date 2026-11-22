import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import not_post as n

POST = "Bu hafta bir toptancıyla konuştum. Siparişleri hala defterle tutuyor.\n\nSiz nasıl tutuyorsunuz?\n\n#KOBİ"


def an(gun, saat, dakika=0):
    return datetime(2026, 11, gun, saat, dakika, tzinfo=n.SAAT)


def dugme(data, kimlik="q1"):
    return {"id": kimlik, "data": data}


class NotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.zaman = an(22, 21)  # Pazar akşamı
        for p in (patch.object(n, "DURUM", self.root / "not.json"),
                  patch.object(n, "GECMIS", self.root / "not_gecmis.json"),
                  patch.object(n, "KLASOR", self.root / "not"),
                  patch.object(n, "_simdi", side_effect=lambda: self.zaman),
                  patch.object(n.tg, "bilgi"), patch.object(n.tg, "dugme_cevapla"),
                  patch.object(n.main, "log")):
            p.start()
            self.addCleanup(p.stop)
        self.yaz_ = patch.object(n, "post_yaz", return_value=(POST, []))
        self.post_yaz = self.yaz_.start()
        self.addCleanup(self.yaz_.stop)

    def taslak_kimligi(self):
        return n.oku()["taslak"]["kimlik"]

    def mesaj(self, **m):
        n.isle([{"update_id": 1, "message": {"chat": {"id": 111}, **m}}])

    def bas(self, islem, kimlik=None):
        n.isle([{"update_id": 2, "callback_query": dugme(f"not:{islem}:{kimlik or self.taslak_kimligi()}")}])

    def test_not_taslak_olur_dugmelerle_gelir(self):
        self.mesaj(text="bir toptancı defterle sipariş tutuyor")
        self.post_yaz.assert_called_once_with(["bir toptancı defterle sipariş tutuyor"])
        t = n.oku()["taslak"]
        self.assertEqual(t["post"], POST)
        metin, dugmeler = n.tg.bilgi.call_args.args[0], n.tg.bilgi.call_args.kwargs["dugmeler"]
        self.assertIn(POST, metin)
        self.assertEqual([d[1] for d in dugmeler], [f"not:onay:{t['kimlik']}", f"not:yeni:{t['kimlik']}",
                                                     f"not:iptal:{t['kimlik']}"])

    def test_taslak_beklerken_mesaj_duzeltmedir(self):
        self.mesaj(text="not")
        eski = self.taslak_kimligi()
        self.post_yaz.return_value = (POST + " düzeltildi", [])
        self.mesaj(text="daha kısa olsun")
        self.post_yaz.assert_called_with(["not"], POST, ["daha kısa olsun"])
        t = n.oku()["taslak"]
        self.assertNotEqual(t["kimlik"], eski)  # eski taslağın düğmeleri geçersiz
        self.bas("onay", eski)
        n.tg.dugme_cevapla.assert_called_with("q1", "Bu taslak artık geçerli değil.")
        self.assertEqual(n.oku()["sira"], [])

    def test_onay_siradaki_pazartesiye_koyar(self):
        self.mesaj(text="not")
        self.bas("onay")
        s = n.oku()
        self.assertIsNone(s["taslak"])
        self.assertEqual(s["sira"][0]["paylasim"], "2026-11-23T08:30:00+03:00")
        self.assertIn("23 Kasım Pazartesi 08:30", n.tg.bilgi.call_args.args[0])
        self.assertTrue(n.o_gun_var(an(23, 0).date()))
        self.mesaj(text="ikinci not")  # dolu Pazartesi atlanır
        self.bas("onay")
        self.assertEqual(n.oku()["sira"][1]["paylasim"], "2026-11-30T08:30:00+03:00")

    def test_pazartesi_uretimi_basladiysa_sonraki_hafta(self):
        self.zaman = an(23, 5, 1)
        self.mesaj(text="not")
        self.bas("onay")
        self.assertEqual(n.oku()["sira"][0]["paylasim"], "2026-11-30T08:30:00+03:00")
        self.zaman = an(23, 4, 59)
        self.assertEqual(n.bos_pazartesi({"sira": []}, self.zaman), "2026-11-23T08:30:00+03:00")

    def test_saatinde_bir_kez_paylasilir(self):
        self.mesaj(text="not")
        self.bas("onay")
        with patch.object(n.linkedin, "paylas", return_value="urn:li:share:9") as paylas:
            self.zaman = an(23, 8, 29)
            n.ilerlet()
            paylas.assert_not_called()
            self.zaman = an(23, 8, 30)
            n.ilerlet()
            n.ilerlet()
        paylas.assert_called_once_with(POST, None)
        self.assertEqual(n.oku()["sira"], [])
        self.assertEqual(n.gecmis_oku()[0]["post"], POST)
        self.assertIn("urn:li:share:9", n.tg.bilgi.call_args.args[0])

    def test_belirsiz_gonderim_tekrarlanmaz(self):
        n.yaz({"taslak": None, "sira": [{"kimlik": "a", "post": POST, "foto": None, "asama": "yayinlaniyor",
                                         "paylasim": "2026-11-23T08:30:00+03:00"}]})
        self.zaman = an(23, 8, 31)
        with patch.object(n.linkedin, "paylas") as paylas:
            n.ilerlet()
        paylas.assert_not_called()
        self.assertEqual(n.oku()["sira"], [])
        self.assertIn("belirsiz", n.tg.bilgi.call_args.args[0])

    def test_gec_kalan_post_sonraki_pazartesiye_kayar(self):
        n.yaz({"taslak": None, "sira": [{"kimlik": "a", "post": POST, "foto": None, "asama": "planli",
                                         "paylasim": "2026-11-23T08:30:00+03:00"}]})
        self.zaman = an(23, 13)
        with patch.object(n.linkedin, "paylas") as paylas:
            n.ilerlet()
        paylas.assert_not_called()
        self.assertEqual(n.oku()["sira"][0]["paylasim"], "2026-11-30T08:30:00+03:00")

    def test_vazgec_ve_siradan_cikar(self):
        self.mesaj(text="not")
        self.bas("iptal")
        self.assertIsNone(n.oku()["taslak"])
        self.mesaj(text="not")
        kimlik = self.taslak_kimligi()
        self.bas("onay")
        self.bas("cikar", kimlik)
        self.assertEqual(n.oku()["sira"], [])
        self.assertFalse(n.o_gun_var(an(23, 0).date()))
        self.bas("cikar", kimlik)
        n.tg.dugme_cevapla.assert_called_with("q1", "Bu post artık sırada değil.")

    def test_yeniden_yaz_farkli_kurgu_ister(self):
        self.mesaj(text="not")
        self.bas("yeni")
        self.assertEqual(self.post_yaz.call_args.args, (["not"], POST, [n.YENIDEN]))
        self.assertEqual(n.oku()["taslak"]["duzeltmeler"], [])  # yeniden yazma isteği birikmez

    def test_sesli_not_yaziya_cevrilir(self):
        with patch.object(n.tg, "dosya_indir", return_value=b"ses") as indir, \
                patch.object(n, "yaziya_cevir", return_value="sesli anlattığım not") as cevir:
            self.mesaj(voice={"file_id": "f1"})
        indir.assert_called_once_with("f1")
        cevir.assert_called_once_with(b"ses")
        self.post_yaz.assert_called_once_with(["sesli anlattığım not"])

    def test_fotograf_posta_eklenir(self):
        with patch.object(n.tg, "dosya_indir", return_value=b"jpg"):
            self.mesaj(photo=[{"file_id": "kucuk"}, {"file_id": "buyuk"}], caption="depodan bir kare")
        self.assertIn("fotoğraf", n.tg.bilgi.call_args.args[0])
        self.bas("onay")
        self.zaman = an(23, 8, 30)
        with patch.object(n.linkedin, "paylas", return_value="") as paylas:
            n.ilerlet()
        paylas.assert_called_once_with(POST, b"jpg")

    def test_bos_mesaj_ve_komut_taslak_uretmez(self):
        self.mesaj(text="/start")
        self.mesaj(sticker={"file_id": "x"})
        self.post_yaz.assert_not_called()
        self.assertIsNone(n.oku()["taslak"])

    def test_kalite_kalirsa_taslak_gelmez(self):
        self.post_yaz.return_value = ("x", ["Postta link var."])
        self.mesaj(text="not")
        self.assertIsNone(n.oku()["taslak"])
        self.assertIn("Postta link var", n.tg.bilgi.call_args.args[0])

    def test_bir_mesajin_hatasi_digerini_durdurmaz(self):
        self.post_yaz.side_effect = [RuntimeError("openai"), (POST, [])]
        n.isle([{"update_id": 1, "message": {"chat": {"id": 111}, "text": "a"}},
                {"update_id": 2, "message": {"chat": {"id": 111}, "text": "b"}}])
        self.assertTrue(any("sorun çıktı" in c.args[0] for c in n.tg.bilgi.call_args_list))
        self.assertEqual(n.oku()["taslak"]["notlar"], ["b"])

    def test_pazar_sorusu_yalniz_not_yoksa(self):
        self.zaman = an(22, 19, 59)
        n.ilerlet()
        n.tg.bilgi.assert_not_called()
        self.zaman = an(22, 20, 5)
        n.ilerlet()
        n.ilerlet()
        self.assertEqual(n.tg.bilgi.call_count, 1)
        self.assertIn("Bu haftanın sorusu", n.tg.bilgi.call_args.args[0])
        ilk = set(n.oku()["sorulan"])
        self.zaman = an(29, 20, 5)  # gelecek hafta başka soru
        n.ilerlet()
        self.assertEqual(len(set(n.oku()["sorulan"]) - ilk), 1)

    def test_bu_hafta_not_geldiyse_soru_yok(self):
        self.zaman = an(18, 10)  # Çarşamba
        self.mesaj(text="not")
        self.bas("iptal")
        n.tg.bilgi.reset_mock()
        self.zaman = an(22, 20, 5)
        n.ilerlet()
        n.tg.bilgi.assert_not_called()

    def test_soru_bankasi_yeterli(self):
        import json
        sorular = json.loads(n.SORULAR.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(sorular), 12)
        self.assertEqual(len({q["id"] for q in sorular}), len(sorular))


class PostYazTest(unittest.TestCase):
    def test_kalite_kurallari(self):
        self.assertEqual(n.kalite_kontrol(POST), [])
        for kotu in ("", POST + "x" * 1000, POST + " https://orkeflow.com", POST + " orkeflow.com",
                     POST.replace("Bu hafta", "YZ ile bu hafta"), POST.replace("konuştum.", "konuştum — "),
                     POST + " #a #b #c"):
            with self.subTest(kotu=kotu[-40:]):
                self.assertTrue(n.kalite_kontrol(kotu))

    def test_kalirsa_bir_kez_daha_yazar_ve_duzeltmeyi_iletir(self):
        istekler = []

        def sahte(model, metin):
            istekler.append(metin)
            return POST + " https://orkeflow.com" if len(istekler) == 1 else POST
        with patch.object(n.main, "sohbet", side_effect=sahte), \
                patch.object(n.main, "sinira_indir", side_effect=lambda p, *a: p), \
                patch.object(n, "onceki_postlar", return_value="(yok)"), patch.object(n.main, "log"):
            self.assertEqual(n.post_yaz(["notum"]), (POST, []))
            n.post_yaz(["notum"], "eski taslak", ["daha kısa"])
        self.assertIn("notum", istekler[0])
        self.assertNotIn("mevcut_taslak", istekler[0])
        self.assertIn("eski taslak", istekler[2])
        self.assertIn("daha kısa", istekler[2])
        self.assertIn("Notta olmayan olay", istekler[0])  # talimat dosyası


if __name__ == "__main__":
    unittest.main()
