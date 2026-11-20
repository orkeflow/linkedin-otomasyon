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


def png(boyut=(1024, 1024), renk=(250, 247, 242)):
    cikti = io.BytesIO()
    Image.new("RGB", boyut, renk).save(cikti, "PNG")
    return cikti.getvalue()


def an(gun, saat, dakika=0):
    return datetime(2026, 11, gun, saat, dakika, tzinfo=w.SAAT)


class SunucuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patches = [patch.object(w, "DURUM", self.root / "state.json"),
                        patch.object(w.main, "GECMIS", self.root / "gecmis.json"),
                        patch.object(w.tg, "bilgi"), patch.object(w.tg, "onizleme"),
                        patch.object(w.main, "log")]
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

    def test_takvim(self):
        pazar = an(8, 23)
        self.assertEqual(w.sonraki(pazar).isoformat(), "2026-11-09T05:00:00+03:00")
        self.assertEqual(w.sonraki(w.sonraki(pazar)).weekday(), 2)
        s = w.baslat({"asama": "bitti", "sonraki": "2026-11-13T05:00:00+03:00"}, an(13, 5))
        self.assertEqual(s["paylasim"], "2026-11-13T08:30:00+03:00")
        self.assertEqual(s["sonraki"], "2026-11-16T05:00:00+03:00")

    def test_uretim_planlar_paylasmaz(self):
        self.saat(an(13, 5, 1))
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), [])), \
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
        with patch.object(w.main, "hazirla", return_value=(self.root, POST, png(), ["Post boş."])):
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
        eski = {"asama": "bekliyor", "sonraki": "2026-11-13T05:00:00+03:00", "offset": 1, "mesaj": 42}
        s = w.gecis(eski)
        self.assertEqual(s, {"asama": "bitti", "sonraki": "2026-11-13T05:00:00+03:00"})
        self.assertEqual(w.oku(), s)
        bitti = {"asama": "bitti", "sonraki": "2026-11-13T05:00:00+03:00"}
        self.assertEqual(w.gecis(dict(bitti)), bitti)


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
        self.assertTrue(self.hatalar(POST + "x" * 700))
        self.assertTrue(self.hatalar(POST.replace("3️⃣ C oldu.", "")))
        self.assertTrue(self.hatalar(POST.replace("3 gelişme", "5 gelişme")))
        self.assertTrue(self.hatalar(POST.replace("A oldu", "YZ oldu")))
        self.assertTrue(self.hatalar(POST.replace("A oldu", "A — oldu")))
        self.assertTrue(self.hatalar(POST + " #a #b"))
        self.assertTrue(self.hatalar(gorsel=png((512, 512))))
        self.assertTrue(self.hatalar(gorsel=b"bozuk"))
        w.main.gecmise_ekle(POST)
        self.assertTrue(self.hatalar())

    def test_tek_haber_kalitesi(self):
        tek = ("OpenAI yeni bir model çıkardı.\n\nNe oldu?\nA oldu.\n\nNeden önemli?\nB.\n\n"
               "Siz deneyecek misiniz?\n\n#AI")
        self.assertEqual(w.main.kalite_kontrol(tek, png(), "tek"), [])
        self.assertTrue(w.main.kalite_kontrol(tek, png()))  # liste kuralı numaralı madde ister
        self.assertEqual(w.main.kalite_kontrol(tek + "x" * 750, png(), "tek"), [])
        self.assertTrue(w.main.kalite_kontrol(tek + "x" * 900, png(), "tek"))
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
        self.assertIn("Haftanın Öne Çıkan AI Gelişmesi", istekler[1])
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

    def test_amblem_sag_alta_basilir(self):
        once = png()
        sonra = Image.open(io.BytesIO(w.main.amblem_bas(once)))
        self.assertEqual(sonra.size, (1024, 1024))
        self.assertEqual(sonra.format, "PNG")
        kose = sonra.convert("RGB").crop((1024 - 32 - 110, 1024 - 32 - 96, 1024 - 32, 1024 - 32))
        self.assertGreater(sum(1 for r in kose.getdata() if r != (250, 247, 242)), 2000)
        self.assertEqual(sonra.getpixel((10, 10))[:3], (250, 247, 242))


if __name__ == "__main__":
    unittest.main()
