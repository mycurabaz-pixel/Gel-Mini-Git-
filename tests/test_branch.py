"""Adım 9 testleri: gel branch ve is_ancestor (Kişi 3).

Çalıştırma (proje kökünden):  py -m unittest tests.test_branch -v
"""

import os
import unittest

from gel.branches import branch_check_name
from gel.commits import is_ancestor
from gel.refs import ref_resolve
from gel.repository import GelError
from tests.test_commit import CommitDepoTesti
from tests.test_objects import run_gel


class BranchListeTest(CommitDepoTesti):
    def test_tek_dal(self):
        self.commit("bir", {"a.txt": b"1\n"})
        code, out, _ = run_gel("branch")
        self.assertEqual(code, 0)
        self.assertEqual(out, "* main\n")
        self.assertEqual(out, self.git("branch") + "\n")

    def test_hic_commit_yokken_bos(self):
        code, out, _ = run_gel("branch")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_detached_head(self):
        sha = self.commit("bir", {"a.txt": b"1\n"})
        self.head_yaz(sha)
        _, out, _ = run_gel("branch")
        self.assertEqual(out, f"* (HEAD detached at {sha[:7]})\n  main\n")
        # Gerçek git burada "(no branch)" yazar: hangi commit'ten ayrıldığını reflog'dan
        # okur, gel reflog tutmuyor. O yüzden bu satırı git ile karşılaştırmıyoruz.


class BranchOlusturTest(CommitDepoTesti):
    def test_olustur_ve_listele(self):
        sha = self.commit("bir", {"a.txt": b"1\n"})

        code, out, err = run_gel("branch", "deneme")

        self.assertEqual(code, 0, err)
        self.assertEqual(out, "")  # git de dal açınca bir şey yazmaz
        self.assertEqual(ref_resolve(self.repo, "refs/heads/deneme"), sha)
        _, out, _ = run_gel("branch")
        self.assertEqual(out, "  deneme\n* main\n")  # sıralı, şu anki dal "*" ile
        self.assertEqual(out, self.git("branch") + "\n")

    def test_baslangic_noktasi(self):
        ilk = self.commit("bir", {"a.txt": b"1\n"})
        self.commit("iki", {"a.txt": b"2\n"})

        code, _, err = run_gel("branch", "eski", ilk[:7])  # kısa SHA da olur

        self.assertEqual(code, 0, err)
        self.assertEqual(ref_resolve(self.repo, "refs/heads/eski"), ilk)

    def test_egik_cizgili_ad(self):
        self.commit("bir", {"a.txt": b"1\n"})
        code, _, err = run_gel("branch", "ozellik/ziplama")
        self.assertEqual(code, 0, err)
        _, out, _ = run_gel("branch")
        self.assertEqual(out, self.git("branch") + "\n")
        self.assertIn("  ozellik/ziplama\n", out)

    def test_zaten_var(self):
        self.commit("bir", {"a.txt": b"1\n"})
        code, _, err = run_gel("branch", "main")
        self.assertEqual(code, 1)
        self.assertIn("zaten var", err)

    def test_gecersiz_adlar(self):
        self.commit("bir", {"a.txt": b"1\n"})
        for ad in ["a b", "..x", "a..b", "x.lock", "x/", "HEAD", "a~1", "a:b", ".gizli", "a//b"]:
            with self.subTest(ad=ad):
                code, _, err = run_gel("branch", ad)
                self.assertEqual(code, 1)
                self.assertIn("Geçersiz dal adı", err)

    def test_tire_ile_baslayan_ad(self):
        # Komut satırında "-x" seçenek sanılır; fonksiyonu doğrudan deniyoruz.
        with self.assertRaises(GelError):
            branch_check_name("-x")

    def test_hic_commit_yokken_hata(self):
        code, _, err = run_gel("branch", "deneme")
        self.assertEqual(code, 1)
        self.assertIn("commit yok", err)


class BranchSilTest(CommitDepoTesti):
    def test_birlesmis_dali_sil(self):
        sha = self.commit("bir", {"a.txt": b"1\n"})
        run_gel("branch", "deneme")

        code, out, err = run_gel("branch", "-d", "deneme")

        self.assertEqual(code, 0, err)
        self.assertEqual(out, f"'deneme' dalı silindi ({sha[:7]} idi).\n")
        self.assertIsNone(ref_resolve(self.repo, "refs/heads/deneme"))
        self.assertEqual(self.git("branch"), "* main")

    def test_su_anki_dal_silinemez(self):
        self.commit("bir", {"a.txt": b"1\n"})
        code, _, err = run_gel("branch", "-d", "main")
        self.assertEqual(code, 1)
        self.assertIn("silinemez", err)

    def test_birlesmemis_dal_d_ile_silinmez_D_ile_silinir(self):
        self.commit("bir", {"a.txt": b"1\n"})
        run_gel("branch", "deneme")
        self.head_yaz("ref: refs/heads/deneme")
        self.commit("sadece denemede", {"a.txt": b"2\n"})
        self.head_yaz("ref: refs/heads/main")

        code, _, err = run_gel("branch", "-d", "deneme")
        self.assertEqual(code, 1)
        self.assertIn("gel branch -D deneme", err)
        self.assertIsNotNone(ref_resolve(self.repo, "refs/heads/deneme"))  # silinmemeli

        code, _, err = run_gel("branch", "-D", "deneme")
        self.assertEqual(code, 0, err)
        self.assertIsNone(ref_resolve(self.repo, "refs/heads/deneme"))

    def test_olmayan_dal(self):
        self.commit("bir", {"a.txt": b"1\n"})
        code, _, err = run_gel("branch", "-d", "yok")
        self.assertEqual(code, 1)
        self.assertIn("dal yok", err)

    def test_ad_vermeden_d(self):
        self.commit("bir", {"a.txt": b"1\n"})
        code, _, err = run_gel("branch", "-d")
        self.assertEqual(code, 1)
        self.assertIn("adını verin", err)

    def test_egik_cizgili_silinince_klasor_temizlenir(self):
        self.commit("bir", {"a.txt": b"1\n"})
        run_gel("branch", "ozellik/ziplama")
        run_gel("branch", "-d", "ozellik/ziplama")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".gel", "refs", "heads", "ozellik")))
        # Artık "ozellik" adında dal açılabilmeli
        code, _, err = run_gel("branch", "ozellik")
        self.assertEqual(code, 0, err)


class AncestorTest(CommitDepoTesti):
    def test_dogrusal_gecmis(self):
        a = self.commit("bir", {"a.txt": b"1\n"})
        b = self.commit("iki", {"a.txt": b"2\n"})
        c = self.commit("üç", {"a.txt": b"3\n"})
        self.assertTrue(is_ancestor(self.repo, a, c))
        self.assertTrue(is_ancestor(self.repo, b, c))
        self.assertTrue(is_ancestor(self.repo, c, c))  # kendisi de sayılır
        self.assertFalse(is_ancestor(self.repo, c, a))  # ters yön değil

    def test_ayrismis_dallar(self):
        kok = self.commit("kök", {"a.txt": b"1\n"})
        run_gel("branch", "yan")
        ana = self.commit("ana", {"a.txt": b"2\n"})
        self.head_yaz("ref: refs/heads/yan")
        yan = self.commit("yan", {"a.txt": b"3\n"})
        self.assertTrue(is_ancestor(self.repo, kok, ana))
        self.assertTrue(is_ancestor(self.repo, kok, yan))
        self.assertFalse(is_ancestor(self.repo, ana, yan))
        self.assertFalse(is_ancestor(self.repo, yan, ana))

    def test_depoda_olmayan_sha(self):
        a = self.commit("bir", {"a.txt": b"1\n"})
        self.assertFalse(is_ancestor(self.repo, "0" * 40, a))


if __name__ == "__main__":
    unittest.main()
