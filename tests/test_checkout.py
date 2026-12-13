"""Adım 10 testleri: gel checkout ve checkout_tree (Kişi 3).

Bütün zincir gel ile kuruluyor (gel add + gel commit + gel branch), sonuç gerçek git ile
kontrol ediliyor: checkout'tan sonra `git status --porcelain` boş olmalı.

Çalıştırma (proje kökünden):  py -m unittest tests.test_checkout -v
"""

import os
import unittest

from gel.checkout import checkout_tree
from gel.refs import head_branch, ref_create, ref_resolve
from tests.test_commit import CommitDepoTesti
from tests.test_objects import run_gel


class CheckoutDepoTesti(CommitDepoTesti):
    def yaz(self, yol, icerik: bytes):
        tam = os.path.join(self.tmp, *yol.split("/"))
        os.makedirs(os.path.dirname(tam), exist_ok=True)
        with open(tam, "wb") as f:
            f.write(icerik)

    def sil(self, yol):
        os.remove(os.path.join(self.tmp, *yol.split("/")))

    def oku(self, yol):
        tam = os.path.join(self.tmp, *yol.split("/"))
        if not os.path.isfile(tam):
            return None
        with open(tam, "rb") as f:
            return f.read()

    def var_mi(self, yol):
        return os.path.exists(os.path.join(self.tmp, *yol.split("/")))

    def gel_commit(self, mesaj):
        """Klasördeki her şeyi gel add ile ekleyip gel commit yapar."""
        code, _, err = run_gel("add", ".")
        self.assertEqual(code, 0, err)
        code, _, err = run_gel("commit", "-m", mesaj)
        self.assertEqual(code, 0, err)
        return ref_resolve(self.repo, "HEAD")

    def gel(self, *args, beklenen=0):
        code, out, err = run_gel(*args)
        self.assertEqual(code, beklenen, err or out)
        return out, err

    def temiz_mi(self):
        """Gerçek git'e göre çalışma klasörü + index, HEAD ile birebir aynı mı?"""
        self.assertEqual(self.git("status", "--porcelain"), "")

    def iki_dal_kur(self):
        """main: a.txt=1, src/x.py   deneme: a.txt=2, b.txt, src/x.py silinmiş"""
        self.yaz("a.txt", b"1\n")
        self.yaz("src/x.py", b"x = 1\n")
        self.ana = self.gel_commit("ana")
        self.gel("branch", "deneme")
        self.gel("checkout", "deneme")
        self.yaz("a.txt", b"2\n")
        self.yaz("b.txt", b"yeni\n")
        self.sil("src/x.py")
        self.yan = self.gel_commit("deneme commit'i")


class CheckoutTest(CheckoutDepoTesti):
    # --- Dal değiştirme ---------------------------------------------------------

    def test_dallar_arasi_gecis(self):
        self.iki_dal_kur()
        self.assertEqual(head_branch(self.repo), "deneme")

        out, _ = self.gel("checkout", "main")

        self.assertEqual(out, "'main' dalına geçildi.\n")
        self.assertEqual(head_branch(self.repo), "main")
        self.assertEqual(self.oku("a.txt"), b"1\n")
        self.assertEqual(self.oku("src/x.py"), b"x = 1\n")  # geri geldi
        self.assertIsNone(self.oku("b.txt"))  # main'de yok, silindi
        self.temiz_mi()

        self.gel("checkout", "deneme")

        self.assertEqual(self.oku("a.txt"), b"2\n")
        self.assertEqual(self.oku("b.txt"), b"yeni\n")
        self.assertFalse(self.var_mi("src"))
        self.temiz_mi()

    def test_gecisten_sonra_commit_dogru_dala_gider(self):
        self.iki_dal_kur()
        self.gel("checkout", "main")
        self.yaz("c.txt", b"c\n")
        yeni = self.gel_commit("main'de yeni")
        self.assertEqual(ref_resolve(self.repo, "refs/heads/main"), yeni)
        self.assertEqual(ref_resolve(self.repo, "refs/heads/deneme"), self.yan)  # deneme yerinde
        self.assertEqual(self.git("rev-parse", "HEAD^"), self.ana)

    def test_zaten_o_dalda(self):
        self.iki_dal_kur()
        out, _ = self.gel("checkout", "deneme")
        self.assertEqual(out, "Zaten 'deneme' dalındasınız.\n")

    def test_dosya_klasor_yer_degistirir(self):
        # main'de "a" bir dosya, diger'de "a" bir klasör
        self.yaz("a", b"dosya\n")
        self.gel_commit("a dosya")
        self.gel("checkout", "-b", "diger")
        self.sil("a")
        self.yaz("a/ic.txt", b"klasor\n")
        self.gel_commit("a klasör")

        self.gel("checkout", "main")
        self.assertEqual(self.oku("a"), b"dosya\n")
        self.temiz_mi()

        self.gel("checkout", "diger")
        self.assertEqual(self.oku("a/ic.txt"), b"klasor\n")
        self.temiz_mi()

    # --- Güvenlik: kaydedilmemiş değişiklik -------------------------------------

    def test_degistirilmis_dosya_varsa_reddeder(self):
        self.iki_dal_kur()
        self.yaz("a.txt", b"kaydedilmedi\n")

        _, err = self.gel("checkout", "main", beklenen=1)

        self.assertIn("Kaydedilmemiş değişiklikler var", err)
        self.assertIn("a.txt", err)
        self.assertEqual(head_branch(self.repo), "deneme")  # hiçbir şey değişmemeli
        self.assertEqual(self.oku("a.txt"), b"kaydedilmedi\n")
        self.assertEqual(self.oku("b.txt"), b"yeni\n")

    def test_staged_degisiklik_varsa_reddeder(self):
        self.iki_dal_kur()
        self.yaz("a.txt", b"staged\n")
        self.gel("add", "a.txt")

        _, err = self.gel("checkout", "main", beklenen=1)

        self.assertIn("Kaydedilmemiş değişiklikler var", err)
        self.assertEqual(head_branch(self.repo), "deneme")

    def test_silinmis_dosya_varsa_reddeder(self):
        self.iki_dal_kur()
        self.sil("b.txt")
        _, err = self.gel("checkout", "main", beklenen=1)
        self.assertIn("b.txt", err)

    # --- Takip edilmeyen dosyalar -----------------------------------------------

    def test_takip_edilmeyen_dosya_korunur(self):
        self.iki_dal_kur()
        self.yaz("notlar.txt", b"benim notlarim\n")

        self.gel("checkout", "main")

        self.assertEqual(self.oku("notlar.txt"), b"benim notlarim\n")
        self.assertEqual(self.git("status", "--porcelain"), "?? notlar.txt")

    def test_takip_edilmeyen_dosyanin_ustune_yazmaz(self):
        self.iki_dal_kur()
        self.gel("checkout", "main")
        self.yaz("b.txt", b"main'deki baska b\n")  # deneme'de takip edilen b.txt ile çakışır

        _, err = self.gel("checkout", "deneme", beklenen=1)

        self.assertIn("üzerine yazılacaktı", err)
        self.assertIn("b.txt", err)
        self.assertEqual(self.oku("b.txt"), b"main'deki baska b\n")
        self.assertEqual(head_branch(self.repo), "main")

    def test_ayni_icerikli_takip_edilmeyen_dosya_sorun_degil(self):
        self.iki_dal_kur()
        self.gel("checkout", "main")
        self.yaz("b.txt", b"yeni\n")  # deneme'deki b.txt ile birebir aynı
        self.gel("checkout", "deneme")
        self.temiz_mi()

    # --- Diğer biçimler ----------------------------------------------------------

    def test_commit_ile_detached_head(self):
        self.iki_dal_kur()
        out, _ = self.gel("checkout", self.ana[:7])

        self.assertIn("detached HEAD", out)
        self.assertIsNone(head_branch(self.repo))
        self.assertEqual(ref_resolve(self.repo, "HEAD"), self.ana)
        self.assertEqual(self.oku("a.txt"), b"1\n")
        self.temiz_mi()

    def test_b_ile_yeni_dal(self):
        self.iki_dal_kur()
        out, _ = self.gel("checkout", "-b", "ozellik")

        self.assertEqual(out, "'ozellik' adında yeni dal açıldı ve geçildi.\n")
        self.assertEqual(head_branch(self.repo), "ozellik")
        self.assertEqual(ref_resolve(self.repo, "refs/heads/ozellik"), self.yan)
        self.temiz_mi()

    def test_b_ile_var_olan_dal_hata(self):
        self.iki_dal_kur()
        _, err = self.gel("checkout", "-b", "main", beklenen=1)
        self.assertIn("zaten var", err)

    def test_olmayan_dal(self):
        self.iki_dal_kur()
        _, err = self.gel("checkout", "yok", beklenen=1)
        self.assertIn("dal ya da commit yok", err)


class CheckoutTreeTest(CheckoutDepoTesti):
    """Kişi 4'ün pull'u: dal ileri alınmadan önce çalışma klasörü yeni commit'e eşitlenir."""

    def test_pull_benzeri_ileri_alma(self):
        self.iki_dal_kur()
        self.gel("checkout", "main")

        checkout_tree(self.repo, self.yan)  # çalışma klasörü + index -> deneme'nin commit'i
        ref_create(self.repo, "refs/heads/main", self.yan)  # sonra dal ilerletilir

        self.assertEqual(head_branch(self.repo), "main")
        self.assertEqual(self.oku("a.txt"), b"2\n")
        self.assertEqual(self.oku("b.txt"), b"yeni\n")
        self.temiz_mi()

    def test_bos_depoya_ilk_checkout(self):
        # clone senaryosu: commit'ler var ama çalışma klasörü ve index boş
        self.iki_dal_kur()
        for ad in ["a.txt", "b.txt"]:
            self.sil(ad)
        os.remove(os.path.join(self.tmp, ".gel", "index"))
        with open(os.path.join(self.tmp, ".gel", "HEAD"), "w") as f:
            f.write("ref: refs/heads/yeni\n")  # henüz commit'i olmayan dal (clone öncesi gibi)

        checkout_tree(self.repo, self.yan)
        ref_create(self.repo, "refs/heads/yeni", self.yan)

        self.assertEqual(self.oku("a.txt"), b"2\n")
        self.temiz_mi()


if __name__ == "__main__":
    unittest.main()
