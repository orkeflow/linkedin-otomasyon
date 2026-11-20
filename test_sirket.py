import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

import linkedin


def png(boyut=(1024, 1024), renk=(250, 247, 242)):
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

    def test_sirket_adina_paylasir(self):
        sonuc, post, put = self.paylas(yazar="urn:li:organization:9", anahtar="org-t")
        self.assertEqual(sonuc, "urn:li:share:3")
        yukleme, gonderi = post.call_args_list
        self.assertEqual(yukleme.kwargs["json"]["initializeUploadRequest"]["owner"], "urn:li:organization:9")
        self.assertEqual(gonderi.kwargs["json"]["author"], "urn:li:organization:9")
        self.assertTrue(all(c.kwargs["headers"]["Authorization"] == "Bearer org-t" for c in post.call_args_list))
        self.assertEqual(put.call_args.kwargs["headers"]["Authorization"], "Bearer org-t")

    def test_varsayilan_kisisel(self):
        with patch.object(linkedin.config, "LI_PERSON_URN", "urn:li:person:x"), \
                patch.object(linkedin.config, "LI_TOKEN", "kisi-t"):
            _, post, _ = self.paylas()
        self.assertEqual(post.call_args_list[1].kwargs["json"]["author"], "urn:li:person:x")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer kisi-t")


if __name__ == "__main__":
    unittest.main()
