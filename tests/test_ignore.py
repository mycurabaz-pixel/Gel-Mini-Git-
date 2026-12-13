""".gelignore testleri (opsiyonel, Kişi 3).

Kurallar gerçek git'in .gitignore'uyla karşılaştırılıyor: aynı dosyayı `.gitignore` adıyla
da yazıp `git check-ignore`'a soruyoruz.

Çalıştırma (proje kökünden):  py -m unittest tests.test_ignore -v
"""

import os
import subprocess
import unittest

from gel.ignore import is_ignored, parse_ignore
from gel.index import index_read
from gel.repository import GEL_DIR
from tests.test_checkout import CheckoutDepoTesti
from tests.test_objects import run_gel

KURALLAR = """\
# yorum
*.log
!onemli.log
build/
/kok.txt
docs/*.pdf
**/gecici
"""


class KuralTest(unittest.TestCase):
    def test_kurallar(self):
        r = parse_ignore(KURALLAR)
        beklenen = {
            ("a.log", False): True,
            ("src/derin/b.log", False): True,
            ("onemli.log", False): False,  # ! ile geri alındı
            ("build", True): True,
            ("build", False): False,  # "build/" sadece klasör
            ("build/cikti.o", False): True,  # klasör görmezden gelinince içi de
            ("src/build/x", False): True,
            ("kok.txt", False): True,
            ("src/kok.txt", False): False,  # başta / -> sadece kökte
            ("docs/a.pdf", False): True,
            ("docs/alt/a.pdf", False): False,  # * "/" ile eşleşmez
            ("gecici", True): True,
            ("a/b/gecici", False): True,
            ("normal.txt", False): False,
        }
        for (yol, klasor), sonuc in beklenen.items():
            with self.subTest(yol=yol, klasor=klasor):
                self.assertEqual(is_ignored(r, yol, klasor), sonuc)

    def test_bos_ve_yorum(self):
        self.assertEqual(parse_ignore("\n# sadece yorum\n   \n"), [])


class GelIgnoreTest(CheckoutDepoTesti):
    def setUp(self):
        super().setUp()
        self.yaz(".gelignore", KURALLAR.encode())
        self.yaz("a.txt", b"a\n")
        self.yaz("hata.log", b"log\n")
        self.yaz("onemli.log", b"onemli\n")
        self.yaz("build/cikti.o", b"\x00\x01")
        self.yaz("src/kod.py", b"x\n")
        self.yaz("src/kok.txt", b"alt\n")
        self.yaz("kok.txt", b"kok\n")

    def index_adlari(self):
        return [e.name for e in index_read(self.repo).entries]

    def test_add_gorulmezden_gelinenleri_eklemez(self):
        self.gel("add", ".")
        self.assertEqual(
            self.index_adlari(),
            [".gelignore", "a.txt", "onemli.log", "src/kod.py", "src/kok.txt"],
        )

    def test_status_gostermez(self):
        out, _ = self.gel("status", "-s")
        self.assertNotIn("hata.log", out)
        self.assertNotIn("build", out)
        self.assertIn("onemli.log", out)

    def test_takip_edilen_dosya_etkilenmez(self):
        self.gel("add", "hata.log")  # açıkça verilen dosya eklenir
        self.gel("commit", "-m", "log da var")
        self.yaz("hata.log", b"degisti\n")
        out, _ = self.gel("status", "-s")
        self.assertIn("hata.log", out)  # takip edildiği için değişikliği görünür
        self.gel("add", ".")
        self.assertIn("hata.log", self.index_adlari())

    def test_check_ignore(self):
        code, out, _ = run_gel(
            "check-ignore", "hata.log", "a.txt", "build/cikti.o", "onemli.log")
        self.assertEqual(code, 0)
        self.assertEqual(out, "hata.log\nbuild/cikti.o\n")
        code, out, _ = run_gel("check-ignore", "a.txt")
        self.assertEqual((code, out), (1, ""))

    def test_gercek_git_ile_ayni(self):
        # Aynı kurallar .gitignore olarak: git'in kararı gel'inkiyle aynı olmalı
        self.yaz(".gitignore", KURALLAR.encode())
        yollar = ["a.txt", "hata.log", "onemli.log", "build/cikti.o", "src/kod.py", "src/kok.txt", "kok.txt"]
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "check-ignore", "--no-index", *yollar],
            capture_output=True, cwd=self.tmp,
        )
        git_sonuc = r.stdout.decode().split()
        _, out, _ = run_gel("check-ignore", *yollar)
        self.assertEqual(out.split(), git_sonuc)


if __name__ == "__main__":
    unittest.main()
