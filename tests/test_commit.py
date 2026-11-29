"""Adım 7 testleri: gel commit (Kişi 3).

`gel add` henüz yok (Kişi 2), bu yüzden index'i gerçek git'e doldurtuyoruz,
commit'i gel ile yapıyoruz, sonucu yine gerçek git'e kontrol ettiriyoruz.

Çalıştırma (proje kökünden):  py -m unittest tests.test_commit -v
"""

import os
import shutil
import subprocess
import unittest

from gel.refs import ref_resolve
from gel.repository import GEL_DIR, repo_config_write
from tests.test_objects import DepoTesti, run_gel


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class CommitDepoTesti(DepoTesti):
    """Kimliği ayarlanmış geçici depo + gerçek git yardımcıları. test_branch de kullanır."""

    def setUp(self):
        super().setUp()
        # Testler bilgisayardaki kişisel git ayarına bağlı olmasın: kimliği depoya yaz.
        self.repo.conf["user"] = {"name": "Test Kişi", "email": "test@ornek.com"}
        repo_config_write(self.repo)

    def git(self, *args):
        """Gerçek git'i bizim .gel klasörümüz üzerinde çalıştırır, çıktısını döndürür."""
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "core.autocrlf=false", *args],
            capture_output=True, cwd=self.tmp,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8").rstrip("\n")  # sadece sondaki satır sonu; baştaki boşluk kalsın

    def dosyalari_ekle(self, dosyalar):
        """Dosyaları oluşturur ve gerçek git ile index'e ekler (gel add gelene kadar)."""
        for yol, icerik in dosyalar.items():
            tam = os.path.join(self.tmp, *yol.split("/"))
            os.makedirs(os.path.dirname(tam), exist_ok=True)
            with open(tam, "wb") as f:
                f.write(icerik)
        self.git("add", ".")

    def commit(self, mesaj, dosyalar):
        """Dosyaları ekleyip gel ile commit yapar, yeni commit'in SHA'sını döndürür."""
        self.dosyalari_ekle(dosyalar)
        code, _, err = run_gel("commit", "-m", mesaj)
        self.assertEqual(code, 0, err)
        return ref_resolve(self.repo, "HEAD")

    def head_yaz(self, icerik):
        """HEAD'i elle değiştirir (gel checkout gelene kadar): "ref: refs/heads/x" veya bir SHA."""
        with open(os.path.join(self.tmp, GEL_DIR, "HEAD"), "w") as f:
            f.write(icerik + "\n")


class CommitTest(CommitDepoTesti):
    # --- Başarılı durumlar -----------------------------------------------------

    def test_ilk_commit(self):
        self.dosyalari_ekle({"a.txt": b"merhaba\n", "src/oyuncu.py": b"hp = 100\n"})

        code, out, err = run_gel("commit", "-m", "ilk kayıt")

        self.assertEqual(code, 0, err)
        sha = ref_resolve(self.repo, "refs/heads/main")
        self.assertEqual(out, f"[main (root-commit) {sha[:7]}] ilk kayıt\n")
        # Commit'in tree'si, index'in tree'siyle aynı olmalı (git kendisi hesaplıyor)
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}"), self.git("write-tree"))
        # Yazar ve mesaj doğru yazılmış mı?
        self.assertEqual(self.git("log", "--format=%an <%ae>|%s"), "Test Kişi <test@ornek.com>|ilk kayıt")
        # git, depoda bozuk ya da eksik obje var mı diye kontrol etsin
        self.git("fsck", "--strict")

    def test_ikinci_commit_parent(self):
        self.dosyalari_ekle({"a.txt": b"merhaba\n"})
        run_gel("commit", "-m", "bir")
        ilk = ref_resolve(self.repo, "HEAD")

        self.dosyalari_ekle({"a.txt": b"degisti\n"})
        code, out, err = run_gel("commit", "-m", "iki")

        self.assertEqual(code, 0, err)
        ikinci = ref_resolve(self.repo, "HEAD")
        self.assertNotEqual(ilk, ikinci)
        self.assertEqual(out, f"[main {ikinci[:7]}] iki\n")  # ilk commit değil: "(root-commit)" yok
        self.assertEqual(self.git("rev-parse", "HEAD^"), ilk)  # parent = önceki commit
        self.git("fsck", "--strict")

    def test_gel_log_ile_gorunur(self):
        self.dosyalari_ekle({"a.txt": b"1\n"})
        run_gel("commit", "-m", "bir")
        self.dosyalari_ekle({"a.txt": b"2\n"})
        run_gel("commit", "-m", "iki")

        _, out, _ = run_gel("log", "--oneline")
        satirlar = out.splitlines()
        self.assertEqual(len(satirlar), 2)
        self.assertTrue(satirlar[0].endswith(" iki"))  # en yeni en üstte
        self.assertTrue(satirlar[1].endswith(" bir"))
        self.assertEqual(out, self.git("log", "--oneline") + "\n")

    def test_baska_dalda_commit(self):
        self.dosyalari_ekle({"a.txt": b"1\n"})
        run_gel("commit", "-m", "bir")
        # HEAD'i "deneme" dalına çevir (gel checkout gelene kadar elle)
        with open(os.path.join(self.tmp, GEL_DIR, "HEAD"), "w") as f:
            f.write("ref: refs/heads/deneme\n")
        self.dosyalari_ekle({"a.txt": b"2\n"})

        code, out, err = run_gel("commit", "-m", "denemede")

        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("[deneme (root-commit) "))
        # main yerinde kalmalı, deneme yeni commit'i göstermeli
        self.assertNotEqual(ref_resolve(self.repo, "refs/heads/main"),
                            ref_resolve(self.repo, "refs/heads/deneme"))

    # --- Hata durumları ----------------------------------------------------------

    def test_bos_index_hata(self):
        code, out, err = run_gel("commit", "-m", "boş")
        self.assertEqual(code, 1)
        self.assertIn("Kaydedilecek bir şey yok", err)
        self.assertIsNone(ref_resolve(self.repo, "HEAD"))  # hiçbir şey yazılmamalı

    def test_degisiklik_yoksa_hata(self):
        self.dosyalari_ekle({"a.txt": b"merhaba\n"})
        run_gel("commit", "-m", "bir")
        once = ref_resolve(self.repo, "HEAD")

        code, _, err = run_gel("commit", "-m", "aynı")

        self.assertEqual(code, 1)
        self.assertIn("değişiklik yok", err)
        self.assertEqual(ref_resolve(self.repo, "HEAD"), once)  # dal yerinde kalmalı

    def test_bos_mesaj_hata(self):
        self.dosyalari_ekle({"a.txt": b"merhaba\n"})
        code, _, err = run_gel("commit", "-m", "   ")
        self.assertEqual(code, 1)
        self.assertIn("mesajı boş", err)


if __name__ == "__main__":
    unittest.main()
