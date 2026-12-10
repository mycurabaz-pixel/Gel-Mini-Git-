"""gel tag testleri (opsiyonel, Kişi 3).

Çalıştırma (proje kökünden):  py -m unittest tests.test_tag -v
"""

import os
import unittest

from gel.objects import object_read
from gel.refs import ref_resolve
from tests.test_checkout import CheckoutDepoTesti


class TagTest(CheckoutDepoTesti):
    def setUp(self):
        super().setUp()
        self.yaz("a.txt", b"1\n")
        self.ilk = self.gel_commit("ilk")
        self.yaz("a.txt", b"2\n")
        self.ikinci = self.gel_commit("ikinci")

    def test_hafif_etiket(self):
        out, _ = self.gel("tag", "v1.0")
        self.assertEqual(out, "")
        self.assertEqual(ref_resolve(self.repo, "refs/tags/v1.0"), self.ikinci)
        self.assertEqual(self.git("rev-parse", "v1.0"), self.ikinci)

    def test_eski_commite_etiket(self):
        self.gel("tag", "v0.1", self.ilk[:7])
        self.assertEqual(self.git("rev-parse", "v0.1"), self.ilk)

    def test_aciklamali_etiket(self):
        self.gel("tag", "-a", "v1.0", "-m", "ilk sürüm")

        tag_sha = ref_resolve(self.repo, "refs/tags/v1.0")
        self.assertNotEqual(tag_sha, self.ikinci)  # ref, tag objesini gösterir
        tag = object_read(self.repo, tag_sha)
        self.assertEqual(tag.fmt, b"tag")
        # Gerçek git objeyi okuyabilmeli ve commit'e inebilmeli
        self.assertEqual(self.git("cat-file", "-t", "v1.0"), "tag")
        self.assertEqual(self.git("rev-parse", "v1.0^{commit}"), self.ikinci)
        self.assertEqual(self.git("tag", "-l", "-n1"), "v1.0            ilk sürüm")
        self.git("fsck", "--strict")

    def test_m_tek_basina_aciklamali_yapar(self):
        self.gel("tag", "v2", "-m", "mesaj")
        self.assertEqual(self.git("cat-file", "-t", "v2"), "tag")

    def test_a_mesajsiz_hata(self):
        _, err = self.gel("tag", "-a", "v1", beklenen=1)
        self.assertIn("-m", err)

    def test_listele(self):
        self.gel("tag", "v2.0")
        self.gel("tag", "-a", "v1.0", "-m", "x")
        out, _ = self.gel("tag")
        self.assertEqual(out, "v1.0\nv2.0\n")
        self.assertEqual(out, self.git("tag") + "\n")

    def test_etiketle_log_ve_checkout(self):
        self.gel("tag", "-a", "v1.0", "-m", "x", self.ilk)
        out, _ = self.gel("log", "--oneline", "v1.0")
        self.assertEqual(len(out.splitlines()), 1)  # sadece ilk commit
        self.gel("checkout", "v1.0")  # etiket -> commit, detached HEAD
        self.assertEqual(self.oku("a.txt"), b"1\n")
        self.assertEqual(ref_resolve(self.repo, "HEAD"), self.ilk)

    def test_sil(self):
        self.gel("tag", "surum/v1")
        out, _ = self.gel("tag", "-d", "surum/v1")
        self.assertEqual(out, f"'surum/v1' etiketi silindi ({self.ikinci[:7]} idi).\n")
        self.assertIsNone(ref_resolve(self.repo, "refs/tags/surum/v1"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".gel", "refs", "tags", "surum")))
        self.assertEqual(self.git("tag"), "")

    def test_hatalar(self):
        self.gel("tag", "v1")
        _, err = self.gel("tag", "v1", beklenen=1)
        self.assertIn("zaten var", err)
        _, err = self.gel("tag", "a b", beklenen=1)
        self.assertIn("Geçersiz etiket adı", err)
        _, err = self.gel("tag", "-d", "yok", beklenen=1)
        self.assertIn("etiket yok", err)
        _, err = self.gel("tag", "v9", "olmayan", beklenen=1)
        self.assertIn("bulunamadı", err)


if __name__ == "__main__":
    unittest.main()
