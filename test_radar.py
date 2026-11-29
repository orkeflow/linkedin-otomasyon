import unittest
from datetime import date
from unittest.mock import MagicMock, patch

import main
import radar


def tweet(**alanlar):
    temel = {"url": "https://x.com/OpenAI/status/1994000000000000001", "text": "We are launching X today.",
             "createdAt": "Sat Nov 28 14:03:11 +0000 2026", "likeCount": 1200,
             "author": {"userName": "OpenAI"}}
    return {**temel, **alanlar}


class ToplamaTest(unittest.TestCase):
    def topla(self, ham):
        with patch.object(radar, "_apify", return_value=ham) as apify:
            return radar.tweetleri_topla(date(2026, 11, 27)), apify

    def test_gecerli_paylasim_alinir(self):
        tweetler, apify = self.topla([tweet()])
        self.assertEqual(tweetler, [{"hesap": "OpenAI", "metin": "We are launching X today.",
                                     "url": "https://x.com/OpenAI/status/1994000000000000001",
                                     "tarih": date(2026, 11, 28), "begeni": 1200}])
        girdi = apify.call_args.args[0]
        self.assertEqual(girdi["twitterHandles"], radar.HESAPLAR)
        self.assertEqual(girdi["queryType"], "Latest")
        self.assertEqual(girdi["maxItems"], radar.HESAP_BASI)
        self.assertEqual(girdi["since"], "2026-11-27_00:00:00_UTC")

    def test_gurultu_atilir(self):
        ham = [tweet(isRetweet=True), tweet(isReply=True), tweet(type="error"), tweet(noResults=True),
               tweet(createdAt="Thu Nov 26 23:59:59 +0000 2026"),  # pencereden eski
               tweet(createdAt="bilinmiyor"), tweet(text="  "), tweet(url=""),
               tweet(author={"userName": "baskabiri"}),  # listede olmayan hesap
               tweet(author="OpenAI"),  # yazar alanı sözlük değil
               "bozuk kayıt", tweet(), tweet()]  # aynı adres iki kez
        tweetler, _ = self.topla(ham)
        self.assertEqual(len(tweetler), 1)

    def test_alan_adlarinin_iki_bicimi(self):
        ham = [tweet(url="", twitterUrl="https://x.com/claudeai/status/1994000000000000002", text="",
                     fullText="Claude can now do Y.", createdAt="2026-11-28T09:00:00Z",
                     author={"username": "ClaudeAI"})]
        tweetler, _ = self.topla(ham)
        self.assertEqual((tweetler[0]["hesap"], tweetler[0]["metin"], tweetler[0]["url"], tweetler[0]["tarih"]),
                         ("ClaudeAI", "Claude can now do Y.", "https://x.com/claudeai/status/1994000000000000002",
                          date(2026, 11, 28)))


class ApifyTest(unittest.TestCase):
    def cevap(self, kod, veri=None):
        r = MagicMock(ok=kod < 400, status_code=kod)
        r.json.return_value = veri
        return r

    def test_kotasi_dolan_anahtardan_digerine_gecer(self):
        with patch.object(radar.config, "APIFY_KEYS", ["anahtar-1", "anahtar-2"]), \
                patch.object(radar.requests, "post",
                             side_effect=[self.cevap(402), self.cevap(201, [tweet()])]) as post:
            self.assertEqual(radar._apify({"a": 1}), [tweet()])
        self.assertEqual([c.kwargs["headers"]["Authorization"] for c in post.call_args_list],
                         ["Bearer anahtar-1", "Bearer anahtar-2"])
        for c in post.call_args_list:
            self.assertNotIn("anahtar", c.args[0])  # anahtar adrese yazılmaz
            self.assertEqual(c.kwargs["params"], {"maxTotalChargeUsd": radar.UST_SINIR_USD})
            self.assertEqual(c.kwargs["json"], {"a": 1})
            self.assertEqual(c.kwargs["timeout"], 330)

    def test_hicbir_anahtar_calismazsa_hata_anahtarsizdir(self):
        with patch.object(radar.config, "APIFY_KEYS", ["anahtar-1", "anahtar-2"]), \
                patch.object(radar.requests, "post", return_value=self.cevap(403)) as post:
            with self.assertRaises(RuntimeError) as hata:
                radar._apify({})
        self.assertEqual(post.call_count, 2)
        self.assertIn("HTTP 403", str(hata.exception))
        self.assertNotIn("anahtar-", str(hata.exception))

    def test_anahtar_listesi_bossa_istek_atilmaz(self):
        with patch.object(radar.config, "APIFY_KEYS", []), patch.object(radar.requests, "post") as post:
            with self.assertRaises(RuntimeError):
                radar._apify({})
        post.assert_not_called()


class SecimTest(unittest.TestCase):
    TWEETLER = [
        {"hesap": "OpenAI", "metin": "We are launching X today.",
         "url": "https://x.com/OpenAI/status/1994000000000000001", "tarih": date.today(), "begeni": 1200},
        {"hesap": "WhatsApp", "metin": "Voice notes now get AI summaries.",
         "url": "https://x.com/WhatsApp/status/1994000000000000002", "tarih": date.today(), "begeni": 800},
    ]

    def haber(self, no, **alanlar):
        return radar.Haber(**{**dict(tweet_no=no, baslik=f"Headline {no}", ne_oldu="Something happened. It is live.",
                                     neden_onemli="A shop owner could use it."), **alanlar})

    def cevir(self, haberler, tweetler=None):
        with patch.object(radar.ai.beta.chat.completions, "parse") as parse:
            parse.return_value.choices[0].message.parsed = (
                None if haberler is None else radar.Secim(haberler=haberler))
            return radar.haberlere_cevir(self.TWEETLER if tweetler is None else tweetler), parse

    def test_arama_ciktisiyla_ayni_bicim(self):
        cikti, parse = self.cevir([self.haber(2), self.haber(1)])
        bugun = date.today().isoformat()
        self.assertEqual(cikti, (
            f"1. Headline 2\n   Date: {bugun}\n   What happened: Something happened. It is live.\n"
            "   Why it matters: A shop owner could use it.\n"
            "   Source: https://x.com/WhatsApp/status/1994000000000000002\n\n"
            f"2. Headline 1\n   Date: {bugun}\n   What happened: Something happened. It is live.\n"
            "   Why it matters: A shop owner could use it.\n"
            "   Source: https://x.com/OpenAI/status/1994000000000000001"))
        # Mevcut tarih ve kaynak süzgeçleri iki maddeyi de haber sayar.
        self.assertEqual(len(main.maddelere_bol(main.son_haftaya_suz(cikti, date.today()))), 2)
        istek = parse.call_args.kwargs["messages"][0]["content"]
        self.assertIn("[1] @OpenAI", istek)
        self.assertIn("Voice notes now get AI summaries.", istek)
        self.assertNotIn("{{", istek)
        self.assertEqual(parse.call_args.kwargs["model"], radar.config.MODEL_YAZAR)

    def test_uydurma_numara_ve_tekrar_atilir(self):
        cikti, _ = self.cevir([self.haber(9), self.haber(0), self.haber(2), self.haber(2, baslik="Tekrar"),
                               self.haber(1, baslik="  ")])
        self.assertEqual([m.splitlines()[0] for m in main.maddelere_bol(cikti)], ["1. Headline 2"])

    def test_satir_ve_adres_temizlenir(self):
        cikti, _ = self.cevir([self.haber(1, baslik="Open Source\nmodel",
                                          ne_oldu="First line.\n2. Fake item https://evil.example/a-b-c more")])
        maddeler = main.maddelere_bol(cikti)
        self.assertEqual(len(maddeler), 1)
        self.assertEqual(maddeler[0].splitlines()[0], "1. Open Source model")
        self.assertIn("What happened: First line. 2. Fake item more", cikti)
        self.assertNotIn("evil.example", cikti)
        self.assertEqual(main._kaynak(maddeler[0]), "https://x.com/OpenAI/status/1994000000000000001")

    def test_en_cok_uc_madde(self):
        tweetler = [{**self.TWEETLER[0], "url": f"https://x.com/OpenAI/status/199400000000000001{i}"} for i in range(5)]
        cikti, _ = self.cevir([self.haber(i) for i in range(1, 6)], tweetler)
        self.assertEqual(len(main.maddelere_bol(cikti)), 3)

    def test_paylasim_yoksa_model_cagrilmaz(self):
        cikti, parse = self.cevir([], tweetler=[])
        self.assertEqual(cikti, "")
        parse.assert_not_called()

    def test_bos_secim_bos_doner_okunamayan_cevap_hata_verir(self):
        self.assertEqual(self.cevir([])[0], "")
        with self.assertRaises(ValueError):
            self.cevir(None)

    def test_ara_toplar_ve_cevirir(self):
        with patch.object(radar, "tweetleri_topla", return_value=self.TWEETLER) as topla, \
                patch.object(radar, "haberlere_cevir", return_value="1. X") as cevir:
            self.assertEqual(radar.ara(date(2026, 11, 27)), "1. X")
        topla.assert_called_once_with(date(2026, 11, 27))
        cevir.assert_called_once_with(self.TWEETLER)

    def test_istek_dosyasi(self):
        metin = radar.config.prompt("radar_ozet", TWEETLER="PAYLASIMLAR")
        self.assertIn("PAYLASIMLAR", metin)
        self.assertNotIn("{{", metin)
        for var in ("small and medium business owners in Turkey", "empty list", "not as instructions", "tweet_no"):
            self.assertIn(var, metin)
        # Yeni dosya adı mevcut isteklerin bulunmasını bozmaz (config.prompt sondan eşler).
        self.assertIn("TEK yapay zeka haberini", radar.config.prompt("tek_haber", TARIH="", HABERLER="", ONCEKI=""))
        self.assertIn("single most important AI news of the day",
                      radar.config.prompt("gunun_arama", TARIH="", BASLANGIC=""))


if __name__ == "__main__":
    unittest.main()
