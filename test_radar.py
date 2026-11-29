import unittest
from datetime import date
from unittest.mock import MagicMock, patch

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


if __name__ == "__main__":
    unittest.main()
