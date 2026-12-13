"""gel rm testleri (opsiyonel, Kişi 3).

Çalıştırma (proje kökünden):  py -m unittest tests.test_rm -v
"""

import os
import unittest

from gel.index import index_read
from tests.test_checkout import CheckoutDepoTesti


class RmTest(CheckoutDepoTesti):
    def setUp(self):
        super().setUp()
        self.yaz("a.txt", b"a\n")
        self.yaz("b.txt", b"b\n")
        self.yaz("src/x.py", b"x\n")
        self.yaz("src/lib/y.py", b"y\n")
        self.gel_commit("ilk")

    def index_adlari(self):
        return [e.name for e in index_read(self.repo).entries]

    def test_dosyayi_siler(self):
        out, _ = self.gel("rm", "a.txt")

        self.assertEqual(out, "rm 'a.txt'\n")
        self.assertFalse(self.var_mi("a.txt"))
        self.assertNotIn("a.txt", self.index_adlari())
        self.assertEqual(self.git("status", "--porcelain"), "D  a.txt")  # git de "staged silme" görmeli

        self.gel("commit", "-m", "a silindi")
        self.assertNotIn("a.txt", self.git("ls-tree", "-r", "--name-only", "HEAD").splitlines())
        self.temiz_mi()

    def test_cached_dosyayi_diskte_birakir(self):
        self.gel("rm", "--cached", "a.txt")
        self.assertEqual(self.oku("a.txt"), b"a\n")
        self.assertNotIn("a.txt", self.index_adlari())
        self.assertEqual(self.git("status", "--porcelain").splitlines(), ["D  a.txt", "?? a.txt"])

    def test_klasor_icin_r_gerekir(self):
        _, err = self.gel("rm", "src", beklenen=1)
        self.assertIn("gel rm -r src", err)
        self.assertTrue(self.var_mi("src/x.py"))

    def test_r_ile_klasor(self):
        out, _ = self.gel("rm", "-r", "src")
        self.assertEqual(out, "rm 'src/lib/y.py'\nrm 'src/x.py'\n")
        self.assertFalse(self.var_mi("src"))  # boş kalan klasörler de gitmeli
        self.assertEqual(self.index_adlari(), ["a.txt", "b.txt"])

    def test_alt_klasorden_goreli_yol(self):
        os.chdir(os.path.join(self.tmp, "src"))
        self.gel("rm", "x.py")
        self.assertNotIn("src/x.py", self.index_adlari())
        self.assertTrue(self.var_mi("src/lib/y.py"))

    def test_degistirilmis_dosya_reddedilir_f_ile_silinir(self):
        self.yaz("a.txt", b"degisti\n")

        _, err = self.gel("rm", "a.txt", beklenen=1)
        self.assertIn("diskte kaydedilmemiş değişiklik", err)
        self.assertEqual(self.oku("a.txt"), b"degisti\n")
        self.assertIn("a.txt", self.index_adlari())

        self.gel("rm", "-f", "a.txt")
        self.assertFalse(self.var_mi("a.txt"))

    def test_staged_degisiklik_reddedilir(self):
        self.yaz("a.txt", b"degisti\n")
        self.gel("add", "a.txt")
        _, err = self.gel("rm", "a.txt", beklenen=1)
        self.assertIn("index'te commit'lenmemiş", err)

    def test_staged_degisiklikte_cached_izinli(self):
        # İndex'teki hâl diskte de duruyor: --cached ile çıkarınca hiçbir şey kaybolmaz
        self.yaz("a.txt", b"degisti\n")
        self.gel("add", "a.txt")
        self.gel("rm", "--cached", "a.txt")
        self.assertEqual(self.oku("a.txt"), b"degisti\n")

    def test_takip_edilmeyen_dosya_hata(self):
        self.yaz("yeni.txt", b"?\n")
        _, err = self.gel("rm", "yeni.txt", beklenen=1)
        self.assertIn("eşleşmedi", err)
        self.assertTrue(self.var_mi("yeni.txt"))

    def test_hatada_hicbir_sey_silinmez(self):
        # Biri sorunlu, biri sorunsuz: hiçbiri silinmemeli (git de böyle)
        self.yaz("a.txt", b"degisti\n")
        self.gel("rm", "a.txt", "b.txt", beklenen=1)
        self.assertTrue(self.var_mi("b.txt"))
        self.assertIn("b.txt", self.index_adlari())


if __name__ == "__main__":
    unittest.main()
