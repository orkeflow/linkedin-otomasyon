import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import sunucu as w

POST = ("Bu hafta AI tarafında öne çıkan 3 gelişme:\n\n1️⃣ A oldu.\n\n2️⃣ B oldu.\n\n"
        "3️⃣ C oldu.\n\nSizce hangisi önemli?\n\n#AI #YapayZeka")


def png(boyut=(1536, 1024), renk=(250, 247, 242)):
    cikti = io.BytesIO()
    Image.new("RGB", boyut, renk).save(cikti, "PNG")
    return cikti.getvalue()


def an(gun, saat, dakika=0):
    return datetime(2026, 11, gun, saat, dakika, tzinfo=w.SAAT)


class Temel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patches = [patch.object(w, "DURUM", self.root / "state.json"),
                        patch.object(w.main, "GECMIS", self.root / "gecmis.json"),
                        patch.object(w.tg, "bilgi"), patch.object(w.tg, "onizleme"),
                        patch.object(w.main, "log"),
                        patch.object(w, "SIRKET_DURUM", self.root / "sirket_state.json"),
                        patch.object(w.sirket, "GECMIS", self.root / "sirket_gecmis.json"),
                        patch.object(w.tg, "guncellemeler", return_value=[]),
                        patch.object(w.tg, "dugme_cevapla"),
                        patch.object(w.config, "TG_CHAT_ID", "111"),
                        patch.object(w.config, "SIRKET_MOD", "acik"),
                        patch.object(w, "UYARILAN", set()), patch.object(w, "OKUMA_HATASI", 0),
                        patch.object(w, "TG_DURUM", self.root / "telegram.json"),
                        patch.object(w.main, "eskileri_sil"),
                        patch.object(w.main, "en_iyi_saat", return_value=None)]
        for p in self.patches:
            p.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(lambda: [p.stop() for p in reversed(self.patches)])
        self.img = self.root / "gorsel.png"
        self.img.write_bytes(png())

    def saat(self, simdi):
        """sunucu.py içindeki datetime.now(SAAT) çağrısını sabitler."""
        sahte = patch.object(w, "datetime", wraps=datetime)
        dt = sahte.start()
        dt.now.return_value = simdi
        dt.fromisoformat = datetime.fromisoformat
        self.addCleanup(sahte.stop)

    def durum(self, asama, paylasim="2026-11-13T08:30:00+03:00"):
        return dict(asama=asama, sonraki="2026-11-16T05:00:00+03:00", paylasim=paylasim,
                    deneme=0, post=POST, gorsel=str(self.img), klasor=str(self.root))


class SunucuTest(Temel):
    def test_kisisel_pazartesi_liste(self):
        self.saat(an(16, 5, 1))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [], (8, "iyi"))) as hazirla:
            w.adim(self.durum("uretim", "2026-11-16T08:30:00+03:00"))
            hazirla.assert_called_with("liste")

    def test_kisisel_persembe_tek_haber(self):
        self.saat(an(19, 8, 1))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [], (8, "iyi"))) as hazirla:
            w.adim(self.durum("uretim", "2026-11-19T13:00:00+03:00"))
            hazirla.assert_called_with("tek")

    def test_paylasinca_ilk_saat_hatirlatmasi(self):
        s = self.durum("yayinlandi")
        s["post_id"] = "urn:li:share:1"
        w.adim(s)
        mesaj = w.tg.bilgi.call_args.args[0]
        self.assertIn("paylaşıldı ✅", mesaj)
        self.assertIn("ilk 60 dakika", mesaj)
        self.assertLess(mesaj.index("feed/update"), mesaj.index("ilk 60 dakika"))

    def test_takvim(self):
        pazar = an(8, 23)
        self.assertEqual(w.sonraki(pazar).isoformat(), "2026-11-09T08:00:00+03:00")
        self.assertEqual(w.sonraki(w.sonraki(pazar)).isoformat(), "2026-11-12T08:00:00+03:00")  # Perşembe
        s = w.baslat({"asama": "bitti", "sonraki": "2026-11-16T08:00:00+03:00"}, an(16, 8))
        self.assertEqual(s["paylasim"], "2026-11-16T13:00:00+03:00")  # yedek saat
        self.assertEqual(s["sonraki"], "2026-11-19T08:00:00+03:00")
        s = w.baslat({"asama": "bitti", "sonraki": "2026-11-19T08:00:00+03:00"}, an(19, 8))
        self.assertEqual(s["paylasim"], "2026-11-19T13:00:00+03:00")
        self.assertEqual(s["sonraki"], "2026-11-23T08:00:00+03:00")
        # Çarşamba ve Cuma üretim yok.
        self.assertEqual(w.sonraki(an(18, 7)).isoformat(), "2026-11-19T08:00:00+03:00")
        self.assertEqual(w.sonraki(an(20, 7)).isoformat(), "2026-11-23T08:00:00+03:00")

    def test_canli_durum_persembeye_tasinir(self):
        self.saat(an(25, 12))  # Çarşamba, canlıya alma günü
        s = w.gecis({"asama": "bitti", "sonraki": "2026-11-30T05:00:00+03:00"})
        self.assertEqual(s["sonraki"], "2026-11-26T08:00:00+03:00")
        self.assertEqual(w.oku(), s)
        dogru = {"asama": "bitti", "sonraki": "2026-11-26T08:00:00+03:00"}
        self.assertEqual(w.gecis(dict(dogru)), dogru)
        planli = self.durum("planli", "2026-11-26T13:00:00+03:00")
        self.assertEqual(w.gecis(dict(planli)), planli)

    def test_kacirilan_calisma_ertelenmez(self):
        self.saat(an(26, 8, 5))  # sunucu 08:00'i kaçırıp açıldı
        kacan = {"asama": "bitti", "sonraki": "2026-11-26T08:00:00+03:00"}
        self.assertEqual(w.gecis(dict(kacan)), kacan)

    def test_saat_secilirse_o_saatte_paylasir(self):
        self.saat(an(26, 8, 5))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [], (8, "iyi"))), \
                patch.object(w.main, "en_iyi_saat", return_value=("11:00", "Buffer verisi.")) as sec:
            w.adim(self.durum("uretim", "2026-11-26T13:00:00+03:00"))
        sec.assert_called_once_with(datetime(2026, 11, 26).date())
        s = w.oku()
        self.assertEqual(s["paylasim"], "2026-11-26T11:00:00+03:00")
        baslik = w.tg.onizleme.call_args.args[2]
        self.assertIn("11:00", baslik)
        self.assertIn("Kalite skoru: 8/10", baslik)
        self.assertIn("Saat seçimi: Buffer verisi.", baslik)
        self.saat(an(26, 10, 59))
        with patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:3") as paylas:
            w.adim(s)
            paylas.assert_not_called()
            self.saat(an(26, 11))
            w.adim(s)
            paylas.assert_called_once()

    def test_saat_secilemezse_yedek_saat(self):
        self.saat(an(26, 8, 5))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [], (7, "iyi"))):
            w.adim(self.durum("uretim", "2026-11-26T13:00:00+03:00"))
        self.assertEqual(w.oku()["paylasim"], "2026-11-26T13:00:00+03:00")
        self.assertNotIn("Saat seçimi", w.tg.onizleme.call_args.args[2])

    def test_dusuk_skor_paylasilmaz(self):
        self.saat(an(26, 8, 5))
        hata = ["Kalite skoru 6/10: Genel kalmış."]
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), hata, (6, "Genel kalmış."))), \
                patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(self.durum("uretim", "2026-11-26T13:00:00+03:00"))
            paylas.assert_not_called()
        self.assertEqual(w.oku()["asama"], "bitti")
        self.assertIn("6/10", w.tg.bilgi.call_args.args[0])
        w.main.en_iyi_saat.assert_not_called()

    def test_uretim_planlar_paylasmaz(self):
        self.saat(an(13, 5, 1))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [], (8, "iyi"))), \
                patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(self.durum("uretim"))
            paylas.assert_not_called()
        self.assertEqual(w.oku()["asama"], "planli")
        self.assertIn("08:30", w.tg.onizleme.call_args.args[2])

    def test_saat_gelmeden_paylasmaz(self):
        self.saat(an(13, 8, 29))
        with patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(self.durum("planli"))
            paylas.assert_not_called()

    def test_saati_gelince_paylasir(self):
        self.saat(an(13, 8, 30))
        with patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:1") as paylas:
            s = self.durum("planli")
            w.adim(s)
            w.adim(s)
            self.assertEqual(paylas.call_count, 1)
        self.assertEqual(w.oku()["asama"], "bitti")
        self.assertIn("urn:li:share:1", w.tg.bilgi.call_args.args[0])

    def test_dort_saatten_gec_paylasmaz(self):
        self.saat(an(13, 12, 31))
        with patch.object(w.main.linkedin, "paylas") as paylas, patch.object(w.main, "hazirla") as hazirla:
            w.adim(self.durum("planli"))
            w.adim(self.durum("uretim"))
            paylas.assert_not_called()
            hazirla.assert_not_called()
        self.assertEqual(w.oku()["asama"], "bitti")

    def test_kalite_kalirsa_paylasmaz(self):
        self.saat(an(13, 5, 1))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), ["Post boş."], None)):
            w.adim(self.durum("uretim"))
        self.assertEqual(w.oku()["asama"], "bitti")
        self.assertIn("Post boş.", w.tg.bilgi.call_args.args[0])

    def test_uretim_hatasi_sinirli_tekrarlanir(self):
        self.saat(an(13, 5, 1))
        s = self.durum("uretim")
        with patch.object(w.main, "hazirla", side_effect=RuntimeError) as hazirla:
            for _ in range(w.MAX_URETIM_DENEME):
                with self.assertRaises(RuntimeError):
                    w.adim(s)
                s = w.oku()
            w.adim(s)
            self.assertEqual(hazirla.call_count, w.MAX_URETIM_DENEME)
        self.assertEqual(w.oku()["asama"], "bitti")

    def test_belirsiz_paylasim_tekrarlanmaz(self):
        self.saat(an(13, 8, 31))
        with patch.object(w.main.linkedin, "paylas", side_effect=TimeoutError) as paylas:
            with self.assertRaises(TimeoutError):
                w.adim(self.durum("planli"))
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

    def test_eski_onay_durumu_kapatilir(self):
        eski = {"asama": "bekliyor", "sonraki": "2026-11-16T05:00:00+03:00", "offset": 1, "mesaj": 42}
        s = w.gecis(eski)
        self.assertEqual(s, {"asama": "bitti", "sonraki": "2026-11-16T05:00:00+03:00"})
        self.assertEqual(w.oku(), s)
        bitti = {"asama": "bitti", "sonraki": "2026-11-16T05:00:00+03:00"}
        self.assertEqual(w.gecis(dict(bitti)), bitti)

    def test_gunler_degisince_sonraki_duzelir(self):
        self.saat(an(21, 16))  # Cumartesi
        s = w.gecis({"asama": "bitti", "sonraki": "2026-11-24T05:00:00+03:00", "offset": 7}, w.SIRKET)
        self.assertEqual(s, {"asama": "bitti", "sonraki": "2026-11-25T08:00:00+03:00", "offset": 7})
        self.assertEqual(w.oku(w.SIRKET_DURUM), s)


SIRKET_SAATI = "2026-11-17T08:30:00+03:00"  # Salı


class SirketHattiTest(Temel):
    """Müşteri içeriği hattı: Çarşamba/Cuma 08:30, kişisel profile."""

    def uretim(self):
        return patch.object(w.sirket, "hazirla", return_value=(self.root, {"id": "k1"}, POST, png(), []))

    def dugme(self, data, sohbet="111", kimlik="q1", no=7):
        return {"update_id": no, "callback_query": {"id": kimlik, "data": data,
                                                    "message": {"chat": {"id": int(sohbet)}}}}

    def test_takvim_carsamba_cuma(self):
        s = w.baslat({"asama": "bitti", "sonraki": "2026-11-18T08:00:00+03:00"}, an(18, 8), w.SIRKET)
        self.assertEqual(s["paylasim"], "2026-11-18T08:30:00+03:00")
        self.assertEqual(s["sonraki"], "2026-11-20T08:00:00+03:00")
        self.assertEqual(w.sonraki(an(20, 9), w.SIRKET.gunler).isoformat(), "2026-11-25T08:00:00+03:00")
        self.assertEqual(w.sonraki(an(13, 9)).isoformat(), "2026-11-16T08:00:00+03:00")  # kişisel Pzt/Per

    def test_ilk_acilis(self):
        self.saat(an(13, 9))
        s = w.gecis({}, w.SIRKET)
        self.assertEqual(s, {"asama": "bitti", "sonraki": "2026-11-18T08:00:00+03:00"})
        self.assertEqual(w.oku(w.SIRKET_DURUM), s)
        self.assertFalse(w.DURUM.exists())

    def test_uretim_planlar_ve_dugme_koyar(self):
        self.saat(an(17, 5, 5))
        with self.uretim() as hazirla, patch.object(w.main.linkedin, "paylas") as paylas, \
                patch.object(w.sirket, "gun_turu", return_value="siparis_asistani") as gun_turu:
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
            paylas.assert_not_called()
        hazirla.assert_called_once_with("siparis_asistani")
        self.assertEqual(gun_turu.call_args.args[0].isoformat(), "2026-11-17")
        s = w.oku(w.SIRKET_DURUM)
        self.assertEqual((s["asama"], s["konu"]), ("planli", "k1"))
        self.assertEqual(w.tg.onizleme.call_args.kwargs["dugme"], ("Paylaşma", f"iptal:{SIRKET_SAATI}"))
        self.assertIn("08:30", w.tg.onizleme.call_args.args[2])
        self.assertFalse(w.DURUM.exists())

    def test_onizleme_modu_asla_paylasmaz(self):
        self.saat(an(17, 5, 5))
        with patch.object(w.config, "SIRKET_MOD", "onizleme"), self.uretim(), \
                patch.object(w.main.linkedin, "paylas") as paylas:
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
            self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")
            self.assertIn("Deneme modu", w.tg.onizleme.call_args.args[2])
            self.assertNotIn("dugme", w.tg.onizleme.call_args.kwargs)
            w.adim(self.durum("planli", "2026-11-17T05:00:00+03:00"), w.SIRKET)
            paylas.assert_not_called()
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")

    def test_bilinmeyen_mod_paylasmaz(self):
        self.saat(an(17, 8, 30))
        for mod in ("ACIK", "açık", ""):
            with self.subTest(mod=mod), patch.object(w.config, "SIRKET_MOD", mod), \
                    patch.object(w.main.linkedin, "paylas") as paylas:
                self.assertFalse(w.SIRKET.izinli())
                w.adim(self.durum("planli", SIRKET_SAATI), w.SIRKET)
                paylas.assert_not_called()

    def test_saati_gelince_kisisel_profilde_paylasir(self):
        self.saat(an(17, 8, 30))
        with patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:2") as paylas:
            s = self.durum("planli", SIRKET_SAATI)
            s.update(konu="k1", onizlendi=True)
            w.adim(s, w.SIRKET)
            w.adim(s, w.SIRKET)
        self.assertEqual(paylas.call_args.kwargs, {})  # yazar ve anahtar kişisel varsayılan
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")
        self.assertEqual(w.sirket.gecmis_oku()[0]["konu"], "k1")
        self.assertIn("profilinde paylaşıldı", w.tg.bilgi.call_args.args[0])
        self.assertFalse(w.main.GECMIS.exists())

    def test_paylasma_dugmesi_iptal_eder(self):
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}")]
        w.telegram_oku({w.SIRKET: self.durum("planli", SIRKET_SAATI)})
        d = w.oku(w.SIRKET_DURUM)
        self.assertEqual(d["asama"], "bitti")
        self.assertEqual(w.oku(w.TG_DURUM)["offset"], 8)
        w.tg.dugme_cevapla.assert_called_once_with("q1", "İptal edildi.")
        self.saat(an(17, 8, 30))
        with patch.object(w.main.linkedin, "paylas") as paylas:
            w.tur([w.SIRKET], {w.SIRKET: d}, set(), {})
            paylas.assert_not_called()

    def test_yanlis_sohbet_ve_eski_dugme_yok_sayilir(self):
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}", sohbet="999", no=1),
                                           self.dugme("iptal:2026-11-11T12:00:00+03:00", kimlik="q2", no=2)]
        w.telegram_oku({w.SIRKET: self.durum("planli", SIRKET_SAATI)})
        self.assertFalse(w.SIRKET_DURUM.exists())
        self.assertEqual(w.oku(w.TG_DURUM)["offset"], 3)
        w.tg.dugme_cevapla.assert_called_once_with("q2", "Bu önizleme artık geçerli değil.")

    def test_paylasimdan_sonra_dugme(self):
        s = self.durum("bitti", SIRKET_SAATI)
        s["post_id"] = "urn:li:share:2"
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}")]
        w.telegram_oku({w.SIRKET: s})
        self.assertFalse(w.SIRKET_DURUM.exists())
        w.tg.dugme_cevapla.assert_called_once_with("q1", "Zaten paylaşıldı.")

    def test_dugme_okuma_hatasi_paylasimi_engellemez(self):
        self.saat(an(17, 8, 30))
        w.tg.guncellemeler.side_effect = RuntimeError("409")
        durumlar = {w.SIRKET: dict(self.durum("planli", SIRKET_SAATI), onizlendi=True)}
        with patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:2") as paylas:
            w.tur([w.SIRKET], durumlar, set(), {})
        paylas.assert_called_once()
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "yayinlandi")

    def test_hatasi_kisisel_hatti_durdurmaz(self):
        self.saat(an(13, 8, 30))
        durumlar = {w.SIRKET: self.durum("uretim", SIRKET_SAATI), w.KISISEL: self.durum("planli")}
        bekle = {}
        with patch.object(w.sirket, "hazirla", side_effect=RuntimeError), \
                patch.object(w.sirket, "gun_turu", return_value="siparis_asistani"), \
                patch.object(w.main.linkedin, "paylas", return_value="urn:li:share:1"):
            w.tur([w.SIRKET, w.KISISEL], durumlar, set(), bekle)
        self.assertEqual(w.oku()["asama"], "yayinlandi")
        self.assertIn(w.SIRKET, bekle)
        self.assertTrue(w.tg.bilgi.call_args.args[0].startswith("Müşteri içeriği: "))

    def test_onizleme_gitmezse_paylasilmaz(self):
        self.saat(an(17, 5, 5))
        w.tg.onizleme.side_effect = RuntimeError("telegram")
        with self.uretim(), patch.object(w.sirket, "gun_turu", return_value="siparis_asistani"), \
                patch.object(w.main.linkedin, "paylas") as paylas:
            with self.assertRaises(RuntimeError):
                w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
            s = w.oku(w.SIRKET_DURUM)
            self.assertEqual(s["asama"], "planli")
            self.assertFalse(s.get("onizlendi"))
            self.saat(an(17, 8, 31))
            with self.assertRaises(RuntimeError):
                w.adim(s, w.SIRKET)
            paylas.assert_not_called()
            w.tg.onizleme.side_effect = None
            w.adim(w.oku(w.SIRKET_DURUM), w.SIRKET)  # önizleme bu kez gider, post hemen çıkmaz
            paylas.assert_not_called()
        s = w.oku(w.SIRKET_DURUM)
        self.assertTrue(s["onizlendi"])
        self.assertEqual(s["paylasim"], "2026-11-17T09:01:00+03:00")
        self.assertEqual(w.tg.onizleme.call_args.kwargs["dugme"][1], "iptal:2026-11-17T09:01:00+03:00")

    def test_gec_uretimde_iptal_penceresi_birakilir(self):
        self.saat(an(17, 8, 20))
        with self.uretim(), patch.object(w.sirket, "gun_turu", return_value="siparis_asistani"):
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
        s = w.oku(w.SIRKET_DURUM)
        self.assertEqual(s["paylasim"], "2026-11-17T08:50:00+03:00")
        self.assertIn("08:50", w.tg.onizleme.call_args.args[2])

    def test_kisa_kopuklukta_uyari_yok_uzun_kesintide_uyari_ve_duzeldi(self):
        w.tg.guncellemeler.side_effect = RuntimeError("ConnectionError")
        durumlar = {w.SIRKET: {"asama": "bitti", "sonraki": "2099-01-07T05:00:00+03:00"}}
        for _ in range(w.OKUMA_ESIGI - 1):
            w.tur([w.SIRKET], durumlar, set(), {})
        w.tg.bilgi.assert_not_called()
        w.tg.guncellemeler.side_effect = None
        w.tur([w.SIRKET], durumlar, set(), {})  # kısa kopukluk: ne uyarı ne "düzeldi"
        w.tg.bilgi.assert_not_called()
        w.tg.guncellemeler.side_effect = RuntimeError("ConnectionError")
        for _ in range(w.OKUMA_ESIGI + 2):
            w.tur([w.SIRKET], durumlar, set(), {})
        self.assertEqual(w.tg.bilgi.call_count, 1)
        self.assertIn("okunamıyor", w.tg.bilgi.call_args.args[0])
        self.assertIn("dugme", w.UYARILAN)
        w.tg.guncellemeler.side_effect = None
        w.tur([w.SIRKET], durumlar, set(), {})
        self.assertIn("düzeldi", w.tg.bilgi.call_args.args[0])
        self.assertNotIn("dugme", w.UYARILAN)

    def test_uyari_varken_onizleme_dugmesiz(self):
        self.saat(an(17, 5, 5))
        w.UYARILAN.add("dugme")
        with self.uretim(), patch.object(w.sirket, "gun_turu", return_value="siparis_asistani"):
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
        self.assertNotIn("dugme", w.tg.onizleme.call_args.kwargs)
        self.assertIn("çalışmıyor", w.tg.onizleme.call_args.args[2])

    def test_iptal_ve_deneme_modu_konuyu_kullanilmis_sayar(self):
        s = dict(self.durum("planli", SIRKET_SAATI), konu="k1", onizlendi=True)
        w.tg.guncellemeler.return_value = [self.dugme(f"iptal:{SIRKET_SAATI}")]
        w.telegram_oku({w.SIRKET: s})
        self.assertEqual(w.sirket.gecmis_oku()[-1]["konu"], "k1")
        self.assertFalse(w.sirket.gecmis_oku()[-1]["paylasildi"])
        self.saat(an(17, 5, 5))
        with patch.object(w.config, "SIRKET_MOD", "onizleme"), \
                patch.object(w.sirket, "gun_turu", return_value="siparis_asistani"), \
                patch.object(w.sirket, "hazirla", return_value=(self.root, {"id": "k2"}, POST + "x", png(), [])):
            w.adim(self.durum("uretim", SIRKET_SAATI), w.SIRKET)
        self.assertEqual(w.sirket.gecmis_oku()[-1]["konu"], "k2")

    def test_okuma_noktasi_eski_durumdan_devralinir(self):
        w.yaz({"asama": "bitti", "offset": 41}, w.SIRKET_DURUM)
        w.tg.guncellemeler.return_value = [self.dugme("iptal:eski", no=41)]
        w.telegram_oku({})
        w.tg.guncellemeler.assert_called_once_with(41)
        self.assertEqual(w.oku(w.TG_DURUM)["offset"], 42)
        w.tg.dugme_cevapla.assert_called_once_with("q1", "Bu önizleme artık geçerli değil.")

    def test_link_ilk_yoruma_bir_kez_yazilir(self):
        s = dict(self.durum("yayinlandi", SIRKET_SAATI), konu="k1", post_id="urn:li:share:2",
                 link="https://orkeflow.com/blog/yeni-yazi")
        with patch.object(w.main.linkedin, "yorum_yaz") as yorum:
            w.adim(s, w.SIRKET)
            w.adim(dict(s, asama="yayinlandi"), w.SIRKET)  # bildirim sonrası yeniden açılış
        yorum.assert_called_once_with("urn:li:share:2", "Yazının tamamı: https://orkeflow.com/blog/yeni-yazi")
        self.assertIn("Link ilk yoruma eklendi", w.tg.bilgi.call_args_list[0].args[0])

    def test_yorum_hatasi_paylasimi_bozmaz(self):
        s = dict(self.durum("yayinlandi", SIRKET_SAATI), konu="k1", post_id="urn:li:share:2",
                 link="https://orkeflow.com")
        with patch.object(w.main.linkedin, "yorum_yaz", side_effect=RuntimeError("403")):
            w.adim(s, w.SIRKET)
        self.assertEqual(w.oku(w.SIRKET_DURUM)["asama"], "bitti")
        self.assertIn("elle ekle: https://orkeflow.com", w.tg.bilgi.call_args.args[0])

    def test_uretim_linki_durumda_tutar(self):
        self.saat(an(18, 5, 5))
        with patch.object(w.sirket, "hazirla", return_value=(self.root, {"id": "blog:x", "link": "https://orkeflow.com/blog/x"},
                                                              POST, png(), [])), \
                patch.object(w.sirket, "gun_turu", return_value="blog"):
            w.adim(self.durum("uretim", "2026-11-18T08:30:00+03:00"), w.SIRKET)
        self.assertEqual(w.oku(w.SIRKET_DURUM)["link"], "https://orkeflow.com/blog/x")

    def test_hatlar_moda_gore_kurulur(self):
        with patch.object(w.config, "SIRKET_MOD", "kapali"):
            self.assertEqual(w.hatlari_kur(), [w.KISISEL])
        for mod in ("onizleme", "acik"):
            with patch.object(w.config, "SIRKET_MOD", mod):
                self.assertEqual(w.hatlari_kur(), [w.KISISEL, w.SIRKET])


class SaatVeSkorTest(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(w.main, "log"), patch.object(w.main.config, "PERPLEXITY_API_KEY", "pplx-test")):
            p.start()
            self.addCleanup(p.stop)

    def sec(self, cevap=None, hata=None):
        from datetime import date
        with patch.object(w.main, "perplexity_ara", return_value=cevap, side_effect=hata) as ara:
            sonuc = w.main.en_iyi_saat(date(2026, 11, 26))
        return sonuc, ara

    def test_aday_saat_kabul_edilir(self):
        sonuc, ara = self.sec("SAAT: 11:00\nGEREKCE: Buffer 2026 verisine göre Perşembe öğleden önce güçlü.[1][web:2]")
        self.assertEqual(sonuc, ("11:00", "Buffer 2026 verisine göre Perşembe öğleden önce güçlü."))
        self.assertIn("Perşembe", ara.call_args.args[0])
        self.assertIn("11:00, 13:00, 15:30", ara.call_args.args[0])
        self.assertEqual(ara.call_args.args[1], "year")

    def test_aday_disi_bozuk_ya_da_hata_yedege_duser(self):
        self.assertIsNone(self.sec("SAAT: 22:00\nGEREKCE: Akşam.")[0])
        self.assertIsNone(self.sec("Bence öğlen iyi.")[0])
        self.assertIsNone(self.sec(hata=TimeoutError)[0])

    def test_anahtar_yoksa_arama_yapilmaz(self):
        with patch.object(w.main.config, "PERPLEXITY_API_KEY", ""):
            sonuc, ara = self.sec("SAAT: 11:00")
        self.assertIsNone(sonuc)
        ara.assert_not_called()

    def hazirla(self, skorlar):
        with patch.object(w.main, "uret", return_value=(Path("k"), "haberler", POST, "", png())) as uret, \
                patch.object(w.main, "kalite_kontrol", return_value=[]), \
                patch.object(w.main, "kalite_skoru", side_effect=skorlar):
            return w.main.hazirla("liste"), uret

    def test_skor_esigi(self):
        (_, _, _, hatalar, skor), uret = self.hazirla([(8, "Güçlü.")])
        self.assertEqual((hatalar, skor, uret.call_count), ([], (8, "Güçlü."), 1))
        (_, _, _, hatalar, _), _ = self.hazirla([(7, "Yeterli.")])
        self.assertEqual(hatalar, [])  # 7 tam sınırda geçer

    def test_dusuk_skor_bir_kez_yeniden_uretilir(self):
        (_, _, _, hatalar, skor), uret = self.hazirla([(6, "Genel."), (8, "İyi.")])
        self.assertEqual((hatalar, skor, uret.call_count), ([], (8, "İyi."), 2))
        (_, _, _, hatalar, _), uret = self.hazirla([(6, "Genel."), (5, "Sıradan.")])
        self.assertEqual(hatalar, ["Kalite skoru 5/10: Sıradan."])
        self.assertEqual(uret.call_count, 2)

    def test_skorlanamayan_post_hata_verir(self):
        with self.assertRaises(ValueError):
            self.hazirla(ValueError("okunamadı"))

    def test_bicim_kalirsa_skor_istenmez(self):
        with patch.object(w.main, "uret", return_value=(Path("k"), "haberler", "", "", png())), \
                patch.object(w.main, "kalite_skoru") as skor:
            *_, hatalar, sonuc = w.main.hazirla("liste")
        skor.assert_not_called()
        self.assertEqual((hatalar, sonuc), (["Post boş."], None))

    def test_dusen_g_harfi_duzelir(self):
        duz = w.main.turkce_duzelt
        self.assertEqual(duz("Siz en çok hangisinin işinize yarayacagını, olacagını düşünüyorsunuz?"),
                         "Siz en çok hangisinin işinize yarayacağını, olacağını düşünüyorsunuz?")
        self.assertEqual(duz("AI'in hazırladıgı belge, işin oldugu yer, geleceginiz, tuttugu kayıt."),
                         "AI'in hazırladığı belge, işin olduğu yer, geleceğiniz, tuttuğu kayıt.")
        self.assertEqual(duz("Bu dogru degil, veriyi saglar ve yogun ekibe egitim verir."),
                         "Bu doğru değil, veriyi sağlar ve yoğun ekibe eğitim verir.")
        for ayni in ("Google, Digital, Portugal, Antigravity ve Copilot.", "agent program bilgi digital",
                     "olacağını hazırladığı değil", "Vertigo çıktı."):
            self.assertEqual(duz(ayni), ayni)

    def test_yazim_talimatlari_turkce_harfi_korur(self):
        for ad in ("post_yazari", "insanlastir"):
            self.assertIn("ç, ğ, ı, İ, ö, ş, ü", w.main.config.prompt(ad))

    def test_skor_talimati_post_ve_haberi_icerir(self):
        metin = w.main.config.prompt("kalite_skoru", POST="POSTMETNI", HABERLER="HABERMETNI")
        self.assertIn("POSTMETNI", metin)
        self.assertIn("HABERMETNI", metin)
        self.assertIn("7", metin)


class TemizlikTest(unittest.TestCase):
    def test_eski_ciktilar_silinir_gecmis_korunur(self):
        from datetime import date
        with tempfile.TemporaryDirectory() as tmp, patch.object(w.main.config, "CIKTI", Path(tmp)):
            kok = Path(tmp)
            for yol in ("2026-10-01_0500", "2026-11-20_0500", "sirket/2026-10-01_0500", "sirket/2026-11-21_0500"):
                (kok / yol).mkdir(parents=True)
                (kok / yol / "gorsel.png").write_bytes(b"x")
            (kok / "paylasilanlar.json").write_text("[]", encoding="utf-8")
            (kok / "kayit.log").write_text("satir\n" * (w.main.KAYIT_SATIR + 50), encoding="utf-8")
            self.assertEqual(w.main.eskileri_sil(date(2026, 11, 22)), 2)
            kalan = sorted(str(p.relative_to(kok)).replace("\\", "/") for p in kok.rglob("20*") if p.is_dir())
            self.assertEqual(kalan, ["2026-11-20_0500", "sirket/2026-11-21_0500"])
            self.assertTrue((kok / "paylasilanlar.json").exists())
            self.assertEqual(len((kok / "kayit.log").read_text(encoding="utf-8").splitlines()), w.main.KAYIT_SATIR)


class KaliteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(w.main, "GECMIS", Path(tmp.name) / "gecmis.json")
        p.start()
        self.addCleanup(p.stop)

    def hatalar(self, post=POST, gorsel=None):
        return w.main.kalite_kontrol(post, gorsel or png())

    def test_temiz_post_gecer(self):
        self.assertEqual(self.hatalar(), [])

    def test_her_kural_ayri_yakalanir(self):
        self.assertTrue(self.hatalar(""))
        self.assertTrue(self.hatalar(POST + "x" * 1300))
        self.assertTrue(self.hatalar(POST.replace("3️⃣ C oldu.", "")))
        self.assertTrue(self.hatalar(POST.replace("3 gelişme", "5 gelişme")))
        self.assertTrue(self.hatalar(POST.replace("A oldu", "YZ oldu")))
        self.assertTrue(self.hatalar(POST.replace("A oldu", "A — oldu")))
        self.assertTrue(self.hatalar(POST + " #a #b"))
        self.assertTrue(self.hatalar(gorsel=png((512, 512))))
        self.assertTrue(self.hatalar(gorsel=b"bozuk"))
        w.main.gecmise_ekle(POST)
        self.assertTrue(self.hatalar())

    def test_serbest_giris_sayisi_madde_sayilmaz(self):
        # Yeni giriş somut bir sonuç söyler; içindeki sayı madde sayısıyla karşılaştırılmaz.
        post = POST.replace("Bu hafta AI tarafında öne çıkan 3 gelişme:",
                            "Sesli siparişi 2 dakikada yazıya çevirmek artık mümkün.")
        self.assertEqual(self.hatalar(post), [])

    def test_ayni_giris_tekrarlanmaz(self):
        w.main.gecmise_ekle(POST)
        baska = POST.replace("A oldu", "D oldu")
        self.assertIn("Giriş satırı", " ".join(self.hatalar(baska)))
        farkli = baska.replace("Bu hafta AI tarafında", "Bu hafta işletmeler için")
        self.assertEqual(self.hatalar(farkli), [])

    def test_tek_haber_kalitesi(self):
        tek = ("OpenAI yeni bir model çıkardı.\n\nNe oldu?\nA oldu.\n\nNeden önemli?\nB.\n\n"
               "Siz deneyecek misiniz?\n\n#AI")
        self.assertEqual(w.main.kalite_kontrol(tek, png(), "tek"), [])
        self.assertTrue(w.main.kalite_kontrol(tek, png()))  # liste kuralı numaralı madde ister
        self.assertEqual(w.main.kalite_kontrol(tek + "x" * 1100, png(), "tek"), [])
        self.assertTrue(w.main.kalite_kontrol(tek + "x" * 1300, png(), "tek"))
        self.assertTrue(w.main.kalite_kontrol(tek.replace("A oldu", "YZ oldu"), png(), "tek"))
        self.assertTrue(w.main.kalite_kontrol(tek, png((512, 512)), "tek"))

    def test_tek_haber_talimatlari(self):
        istekler = []

        def sahte(model, metin):
            istekler.append(metin)
            return "post"
        with patch.object(w.main, "haberleri_bul", return_value="1. X"), \
                patch.object(w.main, "sohbet", side_effect=sahte), \
                patch.object(w.main, "onceki_postlar", return_value="(yok)"), \
                patch.object(w.main, "gorsel_ciz", return_value=png()), \
                patch.object(w.main, "kaydet") as kaydet, patch.object(w.main, "log"):
            w.main.uret("tek")
        self.assertIn("TEK AI gelişmesini", istekler[0])
        self.assertIn("LinkedIn postu yapay zeka ile yazıldı", istekler[1])  # humanizer adımı
        self.assertIn("Haftanın Öne Çıkan AI Gelişmesi", istekler[2])
        self.assertIn(("tur.txt", "tek"), [c.args[1:] for c in kaydet.call_args_list])

    def test_arastirma_ai_araclarini_ister_otomasyonu_dislar(self):
        metin = w.main.config.prompt("arastirma", TARIH="2026-11-20", BASLANGIC="2026-11-13")
        self.assertIn("New AI tools", metin)
        self.assertIn("Zapier, n8n, Make", metin)

    def test_kaynak_habere_gitmeli(self):
        haber = "1. X\n   Date: 2026-11-10\n   Source: ([bloomberg.com]({}))"
        self.assertTrue(w.main.kaynak_haber_mi(haber.format(
            "https://www.bloomberg.com/news/articles/2026-11-10/openai-yeni-model?utm_source=openai")))
        self.assertTrue(w.main.kaynak_haber_mi(haber.format(
            "https://apnews.com/article/afe254c608c3d1fe2ea792812ba9765a")))
        for kotu in ("https://bloomberg.com/authors/AVdm/philip", "https://www.theverge.com/",
                     "https://techcrunch.com/tag/ai/", "https://www.wiretensors.ai/news/",
                     "https://aiindigo.com/disruption-tracker/releases",
                     "https://launcharchive.ai/lists/most-watched-ai-frontier-companies-100",
                     "https://en.wikipedia.org/wiki/Mistral_AI"):
            self.assertFalse(w.main.kaynak_haber_mi(haber.format(kotu)))
        self.assertFalse(w.main.kaynak_haber_mi("1. X\n   Date: 2026-11-10\n   Source: yok"))

    def test_perplexity_hatasinda_openai_tamamlar(self):
        def madde(i):
            return (f"{i}. Haber {i}\n   Date: {datetime.now().date().isoformat()}\n"
                    f"   Source: https://techcrunch.com/2026/11/10/haber-numara-{i}/")
        openai_cevap = "\n".join(madde(i) for i in range(1, 7))
        with patch.object(w.main.config, "PERPLEXITY_API_KEY", "pplx-test"), \
                patch.object(w.main, "perplexity_ara", side_effect=TimeoutError), \
                patch.object(w.main, "openai_ara", return_value=openai_cevap) as openai_ara, \
                patch.object(w.main, "tekrarlari_ayikla", side_effect=lambda h: h), \
                patch.object(w.main, "log"):
            haberler = w.main.haberleri_bul()
        self.assertEqual(openai_ara.call_count, 1)
        self.assertEqual(len(w.main.maddelere_bol(haberler)), 6)

    def test_logo_sol_uste_basilir(self):
        once = png()
        sonra = Image.open(io.BytesIO(w.main.logo_bas(once)))
        self.assertEqual(sonra.size, (1536, 1024))
        self.assertEqual(sonra.format, "PNG")
        kose = sonra.convert("RGB").crop((36, 36, 36 + 320, 36 + 40))
        self.assertGreater(sum(1 for r in kose.getdata() if r != (250, 247, 242)), 2000)
        self.assertEqual(sonra.getpixel((1530, 1020))[:3], (250, 247, 242))

if __name__ == "__main__":
    unittest.main()
