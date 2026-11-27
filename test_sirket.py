import io
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

import linkedin
import sirket
import telegram_onay

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Orkeflow Blog</title>
<item><title>Yeni yazı</title><link>https://orkeflow.com/blog/yeni-yazi</link>
<description>Yeni yazının kısa özeti.</description><category>siparis</category>
<pubDate>Thu, 19 Nov 2026 06:00:00 GMT</pubDate>
<guid isPermaLink="true">https://orkeflow.com/blog/yeni-yazi</guid></item>
<item><title>Orta yazı</title><link>https://orkeflow.com/blog/orta-yazi</link>
<description>Orta yazının özeti.</description>
<pubDate>Tue, 10 Nov 2026 06:00:00 GMT</pubDate>
<guid isPermaLink="true">https://orkeflow.com/blog/orta-yazi</guid></item>
<item><title>Eski yazı</title><link>https://orkeflow.com/blog/eski-yazi</link>
<description>Eski yazının özeti.</description>
<pubDate>Mon, 02 Nov 2026 06:00:00 GMT</pubDate>
<guid isPermaLink="true">https://orkeflow.com/blog/eski-yazi</guid></item>
</channel></rss>"""

POST = ("Bayileriniz siparişi WhatsApp'tan mı yazıyor?\n\n\"5 koli spagetti, 2 çuval şeker.\"\n\n"
        "Bu mesajı birinin okuyup sisteme girmesi gerekiyor. Müşterileriniz beklemesin.\n\n"
        "✔ Ürünleri listenizle eşleştirir.\n✔ Bayi onaylayınca sipariş kaydolur.\n\n"
        "Konuşalım, linki ilk yoruma bıraktım.\n\n#WhatsApp #Otomasyon")


def png(boyut=(1536, 1024), renk=(250, 247, 242)):
    cikti = io.BytesIO()
    Image.new("RGB", boyut, renk).save(cikti, "PNG")
    return cikti.getvalue()


class LinkedinTest(unittest.TestCase):
    def paylas(self, **kw):
        cevap = MagicMock(status_code=201, headers={"x-restli-id": "urn:li:share:3"})
        cevap.json.return_value = {"value": {"uploadUrl": "https://yukle", "image": "urn:li:image:1"}}
        with patch.object(linkedin.requests, "post", return_value=cevap) as post, \
                patch.object(linkedin.requests, "put") as put:
            sonuc = linkedin.paylas("metin", b"png", **kw)
        return sonuc, post, put

    def test_gorselsiz_post_yalniz_yazi(self):
        cevap = MagicMock(status_code=201, headers={"x-restli-id": "urn:li:share:4"})
        with patch.object(linkedin.requests, "post", return_value=cevap) as post, \
                patch.object(linkedin.requests, "put") as put, \
                patch.object(linkedin.config, "LI_PERSON_URN", "urn:li:person:x"), \
                patch.object(linkedin.config, "LI_TOKEN", "t"):
            self.assertEqual(linkedin.paylas("metin", None), "urn:li:share:4")
        put.assert_not_called()
        self.assertEqual(post.call_count, 1)
        self.assertNotIn("content", post.call_args.kwargs["json"])

    def test_yorum_ilk_yoruma_link_yazar(self):
        with patch.object(linkedin.requests, "post", side_effect=[MagicMock(status_code=500, text="x"),
                                                                 MagicMock(status_code=201)]) as post, \
                patch.object(linkedin.time, "sleep"), \
                patch.object(linkedin.config, "LI_PERSON_URN", "urn:li:person:x"):
            linkedin.yorum_yaz("urn:li:share:7", "Ayrıntılar: https://orkeflow.com")
        self.assertEqual(post.call_count, 2)  # ilk deneme kalırsa bir kez daha
        self.assertEqual(post.call_args.args[0],
                         "https://api.linkedin.com/rest/socialActions/urn%3Ali%3Ashare%3A7/comments")
        self.assertEqual(post.call_args.kwargs["json"], {"actor": "urn:li:person:x", "object": "urn:li:share:7",
                                                         "message": {"text": "Ayrıntılar: https://orkeflow.com"}})
        with patch.object(linkedin.requests, "post", return_value=MagicMock(status_code=403, text="yetki")), \
                patch.object(linkedin.time, "sleep"), self.assertRaises(RuntimeError):
            linkedin.yorum_yaz("urn:li:share:7", "x")

    def test_varsayilan_kisisel(self):
        with patch.object(linkedin.config, "LI_PERSON_URN", "urn:li:person:x"), \
                patch.object(linkedin.config, "LI_TOKEN", "kisi-t"):
            _, post, _ = self.paylas()
        self.assertEqual(post.call_args_list[1].kwargs["json"]["author"], "urn:li:person:x")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer kisi-t")


class SirketTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for p in (patch.object(sirket, "GECMIS", self.root / "sirket.json"),
                  patch.object(sirket.main, "GECMIS", self.root / "kisisel.json"),
                  patch.object(sirket.main, "insanlastir", side_effect=lambda post, *_: post)):  # ayrı sınanır
            p.start()
            self.addCleanup(p.stop)

    def hatalar(self, post=POST, gorsel=None):
        return sirket.kalite_kontrol(post, gorsel or png())

    def test_temiz_post_gecer(self):
        self.assertEqual(self.hatalar(), [])

    def test_yanlis_alarm_yok(self):
        # Bayi alıntısındaki rakam ve "müşterileriniz" serbest.
        self.assertEqual(self.hatalar(POST.replace("5 koli", "50 koli")), [])
        self.assertEqual(self.hatalar(POST.replace("Bu mesajı", "Ücretsiz profil var ama bu mesajı")), [])

    def test_tekil_musteri_ve_yazili_yuzde_yakalanir(self):
        for kotu in ("Bir müşterimiz geçen ay", "Müşterimiz memnun", "yüzde 30 daha az iş", "Yüzde yüz kontrol"):
            with self.subTest(kotu=kotu):
                self.assertTrue(self.hatalar(POST.replace("Bu mesajı", kotu + ". Bu mesajı")))

    def test_her_kural_ayri_yakalanir(self):
        kotuler = ["", POST + "x" * 900, POST.replace("Konuşalım,", "Konuşalım: https://orkeflow.com"),
                   POST.replace("Konuşalım,", "orkeflow.com adresinden konuşalım,"),
                   POST.replace("Konuşalım,", "www.ornek.net, konuşalım,"),
                   POST.replace("Konuşalım", "Kurulum 9.900 TL, konuşalım"),
                   POST.replace("Konuşalım", "Fiyat için konuşalım"),
                   POST.replace("Konuşalım", "%40 tasarruf, konuşalım"),
                   POST.replace("Konuşalım", "Müşterilerimiz memnun, konuşalım"),
                   POST.replace("eşleştirir", "API ile eşleştirir"),
                   POST.replace("eşleştirir", "OpenAI ile eşleştirir"),
                   POST.replace("eşleştirir", "veritabanına yazar"),
                   POST.replace("Bu mesajı", "YZ bu mesajı"),
                   POST.replace("Bu mesajı", "Bu mesajı — hep"),
                   POST + " #a #b"]
        for kotu in kotuler:
            with self.subTest(kotu=kotu[-60:]):
                self.assertTrue(self.hatalar(kotu))
        self.assertTrue(self.hatalar(gorsel=png((512, 512))))
        self.assertTrue(self.hatalar(gorsel=b"bozuk"))

    def test_tekrar_iki_hesapta_da_yakalanir(self):
        sirket.main.gecmise_ekle(POST)
        self.assertTrue(self.hatalar())
        sirket.main.GECMIS.unlink()
        sirket.gecmise_ekle(POST, "k1")
        self.assertTrue(self.hatalar())

    def test_konu_secimi_en_eskiyi_secer(self):
        konular = {"ipucu": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}

        def gecmis(*kayit):
            sirket.GECMIS.write_text(json.dumps([{"tarih": t, "konu": k, "post": k} for k, t in kayit]),
                                     encoding="utf-8")
        with patch.object(sirket, "konulari_oku", return_value=konular):
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "a")
            gecmis(("a", "2026-11-06T12:00:00"))
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "b")
            gecmis(("a", "2026-11-06T12:00:00"), ("b", "2026-11-13T12:00:00"), ("c", "2026-11-20T12:00:00"))
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "a")

    def test_paylasilmayan_konu_da_kullanilmis_sayilir(self):
        konular = {"ipucu": [{"id": "a"}, {"id": "b"}]}
        with patch.object(sirket, "konulari_oku", return_value=konular):
            sirket.gecmise_ekle("iptal edilen post", "a", paylasildi=False)
            self.assertEqual(sirket.konu_sec("ipucu")["id"], "b")
        self.assertFalse(sirket.gecmis_oku()[0]["paylasildi"])

    def test_konu_bankasi_yeterli(self):
        konular = sirket.konulari_oku()
        self.assertEqual(sorted(konular), ["ipucu", "otomasyon", "siparis_asistani"])
        for tur, liste in konular.items():
            self.assertGreaterEqual(len(liste), 10, tur)
            self.assertTrue(all(k["id"] and k["baslik"] and k["aci"] for k in liste))
        idler = [k["id"] for liste in konular.values() for k in liste]
        self.assertEqual(len(idler), len(set(idler)))

    def test_her_cuma_siparis_asistani(self):
        konular = {"otomasyon": [{"id": "o1"}], "ipucu": [{"id": "i1"}], "siparis_asistani": [{"id": "s1"}]}
        with patch.object(sirket, "yeni_bloglar", return_value=[{"id": "blog:x"}]) as blog,                 patch.object(sirket, "konulari_oku", return_value=konular):
            self.assertEqual(sirket.gun_turu(date(2026, 11, 27)), "siparis_asistani")
            self.assertEqual(sirket.gun_turu(date(2026, 12, 4)), "siparis_asistani")  # Cuma blog tanıtmaz
            self.assertEqual(sirket.gun_turu(date(2026, 12, 11)), "siparis_asistani")
            self.assertEqual(sirket.gun_turu(date(2027, 1, 8)), "siparis_asistani")  # yıl dönümünde kaymaz
            blog.assert_not_called()

    def test_carsamba_yeni_blog_varsa_blog(self):
        with patch.object(sirket, "yeni_bloglar", return_value=[{"id": "blog:x"}]):
            self.assertEqual(sirket.gun_turu(date(2026, 11, 18)), "blog")

    def test_carsamba_blog_yoksa_donusumlu(self):
        konular = {"otomasyon": [{"id": "o1"}], "ipucu": [{"id": "i1"}], "siparis_asistani": [{"id": "s1"}]}
        with patch.object(sirket, "yeni_bloglar", return_value=[]), \
                patch.object(sirket, "konulari_oku", return_value=konular):
            self.assertEqual(sirket.gun_turu(date(2026, 11, 18)), "otomasyon")
            sirket.gecmise_ekle("p", "o1")
            self.assertEqual(sirket.gun_turu(date(2026, 11, 18)), "ipucu")
            sirket.gecmise_ekle("p2", "i1")
            self.assertEqual(sirket.gun_turu(date(2026, 11, 18)), "otomasyon")

    def test_yeni_bloglar_rss_den_secilir(self):
        bugun = datetime(2026, 11, 19, 5, tzinfo=timezone.utc)
        with patch.object(sirket.requests, "get", return_value=MagicMock(status_code=200, text=RSS, ok=True)):
            yazilar = sirket.yeni_bloglar(bugun)
            self.assertEqual([y["id"] for y in yazilar], ["blog:https://orkeflow.com/blog/yeni-yazi",
                                                          "blog:https://orkeflow.com/blog/orta-yazi"])  # eski: 14 günü geçti
            self.assertEqual(yazilar[0]["link"], "https://orkeflow.com/blog/yeni-yazi")
            self.assertEqual(yazilar[0]["baslik"], "Yeni yazı")
            self.assertIn("özet", yazilar[0]["aci"])
            sirket.gecmise_ekle("paylaşıldı", "blog:https://orkeflow.com/blog/yeni-yazi")
            self.assertEqual([y["id"] for y in sirket.yeni_bloglar(bugun)], ["blog:https://orkeflow.com/blog/orta-yazi"])
            sirket.gecmise_ekle("paylaşıldı", "blog:https://orkeflow.com/blog/orta-yazi")
            self.assertEqual(sirket.yeni_bloglar(bugun), [])

    def test_birlikte_tanitilan_yazilar_ikisi_de_kullanildi_sayilir(self):
        bugun = datetime(2026, 11, 19, 5, tzinfo=timezone.utc)
        with patch.object(sirket.requests, "get", return_value=MagicMock(status_code=200, text=RSS, ok=True)):
            konu = sirket.blog_konusu(sirket.yeni_bloglar(bugun))
            sirket.gecmise_ekle("paylaşıldı", konu["id"])
            self.assertEqual(sirket.yeni_bloglar(bugun), [])
        self.assertEqual(sirket.yorum_metni(konu["link"]), "Yazıların tamamı:\nhttps://orkeflow.com/blog/yeni-yazi\n"
                                                           "https://orkeflow.com/blog/orta-yazi")

    def test_iki_yazi_tek_postta_tanitilir(self):
        yazilar = [{"id": "blog:https://orkeflow.com/blog/a", "baslik": "Yazı A", "aci": "A özeti.",
                    "link": "https://orkeflow.com/blog/a"},
                   {"id": "blog:https://orkeflow.com/blog/b", "baslik": "Yazı B", "aci": "B özeti.",
                    "link": "https://orkeflow.com/blog/b"}]
        with patch.object(sirket.config, "CIKTI", self.root), patch.object(sirket, "yeni_bloglar", return_value=yazilar),                 patch.object(sirket, "blog_kapagi", return_value=png()) as kapak,                 patch.object(sirket.main, "sohbet", return_value=POST) as sohbet, patch.object(sirket.main, "log"):
            _, konu, *_, hatalar = sirket.hazirla("blog")
        istek = sohbet.call_args.args[1]
        for parca in ("Yazı A", "A özeti.", "Yazı B", "B özeti.", "hiçbirini atlama"):
            self.assertIn(parca, istek)
        self.assertNotIn("orkeflow.com/blog/", istek)
        self.assertEqual(konu["id"], "blog:https://orkeflow.com/blog/a|blog:https://orkeflow.com/blog/b")
        kapak.assert_called_once_with("https://orkeflow.com/blog/a\nhttps://orkeflow.com/blog/b")
        self.assertEqual(hatalar, [])

    def test_blog_kapagi_varsa_yeni_gorsel_cizilmez(self):
        yazi = {"id": "blog:https://orkeflow.com/blog/yeni-yazi", "baslik": "Yeni yazı", "aci": "Özet.",
                "link": "https://orkeflow.com/blog/yeni-yazi"}
        with patch.object(sirket.config, "CIKTI", self.root), patch.object(sirket, "yeni_bloglar", return_value=[yazi]), \
                patch.object(sirket, "blog_kapagi", return_value=png()) as kapak, \
                patch.object(sirket.main, "sohbet", return_value=POST) as sohbet, \
                patch.object(sirket.main, "gorsel_ciz") as ciz, patch.object(sirket.main, "log"):
            *_, hatalar = sirket.hazirla("blog")
        kapak.assert_called_once_with(yazi["link"])
        ciz.assert_not_called()
        self.assertEqual(sohbet.call_count, 1)  # yalnız post; görsel talimatı yok
        self.assertEqual(hatalar, [])

    def test_blog_kapagi_indirilir_ve_denetlenir(self):
        jpg = io.BytesIO()
        Image.new("RGB", (1536, 1024), (250, 247, 242)).save(jpg, "JPEG")
        with patch.object(sirket.requests, "get", return_value=MagicMock(ok=True, content=jpg.getvalue())) as get:
            gorsel = sirket.blog_kapagi("https://orkeflow.com/blog/yeni-yazi")
        self.assertEqual(get.call_args.args[0], "https://orkeflow.com/media/blog/yeni-yazi.jpg")
        self.assertEqual(Image.open(io.BytesIO(gorsel)).format, "PNG")
        with patch.object(sirket.requests, "get", return_value=MagicMock(ok=False)):
            self.assertIsNone(sirket.blog_kapagi("https://orkeflow.com/blog/yok"))
        kucuk = io.BytesIO()
        Image.new("RGB", (100, 100)).save(kucuk, "JPEG")
        with patch.object(sirket.requests, "get", return_value=MagicMock(ok=True, content=kucuk.getvalue())):
            self.assertIsNone(sirket.blog_kapagi("https://orkeflow.com/blog/x"))

    def test_rss_okunamazsa_blog_yok(self):
        with patch.object(sirket.requests, "get", side_effect=TimeoutError), patch.object(sirket.main, "log"):
            self.assertEqual(sirket.yeni_bloglar(), [])
        with patch.object(sirket.requests, "get", return_value=MagicMock(status_code=404, text="", ok=False)), \
                patch.object(sirket.main, "log"):
            self.assertEqual(sirket.yeni_bloglar(), [])

    def test_blog_tanitimi_linksiz_link_yorumda(self):
        yazi = {"id": "blog:https://orkeflow.com/blog/yeni-yazi", "baslik": "Yeni yazı", "aci": "Bir özet.",
                "link": "https://orkeflow.com/blog/yeni-yazi"}
        self.assertTrue(sirket.kalite_kontrol(POST + "\n" + yazi["link"], png()))
        self.assertEqual(sirket.yorum_metni(yazi["link"]), f"Yazının tamamı: {yazi['link']}")
        self.assertEqual(sirket.yorum_metni(sirket.LINK), "Ayrıntılar: https://orkeflow.com")
        istekler = []

        def sahte(model, metin):
            istekler.append(metin)
            return POST if len(istekler) == 1 else "talimat"
        with patch.object(sirket.config, "CIKTI", self.root), patch.object(sirket, "yeni_bloglar", return_value=[yazi]), \
                patch.object(sirket, "blog_kapagi", return_value=None), \
                patch.object(sirket.main, "sohbet", side_effect=sahte), \
                patch.object(sirket.main, "gorsel_ciz", return_value=png()), patch.object(sirket.main, "log"):
            _, konu, *_ , hatalar = sirket.hazirla("blog")
        self.assertEqual(konu["id"], yazi["id"])
        self.assertIn("Yeni yazı", istekler[0])
        self.assertNotIn(yazi["link"], istekler[0])
        self.assertIn("ilk yorum", istekler[0])
        self.assertIn("Blogda Yeni Yazı", istekler[1])  # blog görsel talimatı
        self.assertIn("Bir özet.", istekler[1])
        self.assertEqual(hatalar, [])

    def test_uret_dogru_talimatlari_kullanir(self):
        istekler = []

        def sahte(model, metin):
            istekler.append(metin)
            return POST if len(istekler) == 1 else "talimat"
        with patch.object(sirket.config, "CIKTI", self.root), \
                patch.object(sirket.main, "sohbet", side_effect=sahte), \
                patch.object(sirket.main, "gorsel_ciz", return_value=png()), \
                patch.object(sirket.main, "log"):
            klasor, konu, post, gorsel = sirket.uret("siparis_asistani")
        self.assertEqual(post, POST)
        self.assertIn("Bugünün post türü: siparis_asistani", istekler[0])
        self.assertIn(konu["baslik"], istekler[0])
        self.assertIn("Asla yazılmayacaklar", istekler[0])  # bilgi notu
        self.assertIn("dertten sonuca", istekler[1])
        self.assertIn("Bu Postta:", istekler[1])  # ortak görsel tasarımı
        self.assertTrue((klasor / "gorsel.png").exists() and (klasor / "konu.txt").exists())

    def test_hazirla_kalirsa_bir_kez_yeniden_uretir(self):
        with patch.object(sirket, "uret", return_value=(self.root, {"id": "k"}, "", png())) as uret, \
                patch.object(sirket.main, "log"):
            *_, hatalar = sirket.hazirla("ipucu")
        self.assertEqual(uret.call_count, 2)
        self.assertEqual(hatalar, ["Post boş."])


class InsanlastirTest(unittest.TestCase):
    def test_humanizer_kurallariyla_elden_gecirir(self):
        cevap = "<kaliplar>2: \"İşte bu.\"</kaliplar>\n<kalanlar>yok</kalanlar>\n<son_post>\nElden geçmiş post.\n</son_post>"
        with patch.object(sirket.main, "sohbet", return_value=cevap) as sohbet, patch.object(sirket.main, "log") as log:
            self.assertEqual(sirket.main.insanlastir(POST, 900), "Elden geçmiş post.")
        self.assertIn('2: "İşte bu."', log.call_args.args[0])
        istek = sohbet.call_args.args[1]
        for parca in ("X değil, Y", "Uzun tire", "Biçimi koru", "900 karakteri", POST):
            self.assertIn(parca, istek)
        self.assertNotIn("{{", istek)

    def test_hata_ya_da_bos_cevapta_post_aynen_kalir(self):
        with patch.object(sirket.main, "sohbet", side_effect=RuntimeError("503")), patch.object(sirket.main, "log"):
            self.assertEqual(sirket.main.insanlastir(POST), POST)
        for bozuk in ("", "Elden geçmiş post.", "<son_post> </son_post>"):
            with patch.object(sirket.main, "sohbet", return_value=bozuk), patch.object(sirket.main, "log"):
                self.assertEqual(sirket.main.insanlastir(POST), POST)

    def test_musteri_postu_paylasimdan_once_elden_gecer(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sirket.config, "CIKTI", Path(tmp)),                 patch.object(sirket, "GECMIS", Path(tmp) / "g.json"),                 patch.object(sirket.main, "sohbet", return_value=POST),                 patch.object(sirket.main, "insanlastir", return_value="insan") as ins,                 patch.object(sirket.main, "gorsel_ciz", return_value=png()), patch.object(sirket.main, "log"):
            _, _, post, _ = sirket.uret("ipucu")
        ins.assert_called_once_with(POST, sirket.SINIR)
        self.assertEqual(post, "insan")


class TelegramTest(unittest.TestCase):
    def test_dugmeli_onizleme(self):
        with patch.object(telegram_onay, "_cagir") as cagir:
            telegram_onay.onizleme("metin", b"g", "baslik", dugme=("Paylaşma", "iptal:x"))
        self.assertEqual(json.loads(cagir.call_args.kwargs["data"]["reply_markup"]),
                         {"inline_keyboard": [[{"text": "Paylaşma", "callback_data": "iptal:x"}]]})

    def test_dugmesiz_onizleme_eskisi_gibi(self):
        with patch.object(telegram_onay, "_cagir") as cagir:
            telegram_onay.onizleme("metin", b"g", "baslik")
        self.assertNotIn("reply_markup", cagir.call_args.kwargs["data"])

    def test_guncellemeler_yalniz_dugme_ister(self):
        with patch.object(telegram_onay, "_cagir", return_value=[]) as cagir:
            self.assertEqual(telegram_onay.guncellemeler(5), [])
        self.assertEqual(cagir.call_args.args[0], "getUpdates")
        self.assertEqual(cagir.call_args.kwargs["data"]["offset"], 5)
        self.assertEqual(json.loads(cagir.call_args.kwargs["data"]["allowed_updates"]), ["callback_query"])

    def test_uzun_post_kesilmeden_ayri_mesajla_gider(self):
        # Telegram 1024 sınırını UTF-16 birimiyle sayar; emoji iki birimdir.
        metin = "😀" * 700
        with patch.object(telegram_onay, "_cagir") as cagir:
            telegram_onay.onizleme(metin, b"g", "baslik", dugme=("Paylaşma", "iptal:x"))
        foto, mesaj = cagir.call_args_list
        self.assertEqual(foto.args[0], "sendPhoto")
        self.assertEqual(foto.kwargs["data"]["caption"], "baslik")
        self.assertNotIn("reply_markup", foto.kwargs["data"])
        self.assertEqual(mesaj.args[0], "sendMessage")
        self.assertEqual(mesaj.kwargs["data"]["text"], metin)
        self.assertIn("reply_markup", mesaj.kwargs["data"])

    def test_kisa_post_tek_mesajda(self):
        with patch.object(telegram_onay, "_cagir") as cagir:
            telegram_onay.onizleme("metin", b"g", "baslik")
        cagir.assert_called_once()
        self.assertEqual(cagir.call_args.kwargs["data"]["caption"], "baslik\n\nmetin")

    def test_eski_dugme_cevabi_hata_firlatmaz(self):
        with patch.object(telegram_onay, "_cagir", side_effect=RuntimeError):
            telegram_onay.dugme_cevapla("q", "x")


if __name__ == "__main__":
    unittest.main()
