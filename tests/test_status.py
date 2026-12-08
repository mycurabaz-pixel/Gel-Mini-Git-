"""Adım 8 testleri: `gel status` ve çalışma klasörü temizlik kontrolü (Kişi 2).

Çalıştırma (proje kökünden):  python3 -m unittest tests.test_status -v
"""

import os
import shutil
import subprocess
import unittest

from gel.refs import head_detach, ref_resolve
from gel.repository import GEL_DIR, repo_config_write
from gel.status import is_working_tree_clean, repo_status
from tests.test_objects import DepoTesti, run_gel


class StatusDepoTesti(DepoTesti):
    def setUp(self):
        super().setUp()
        self.repo.conf["user"] = {"name": "Test Kişi", "email": "test@ornek.com"}
        repo_config_write(self.repo)

    def ekle_ve_commit(self, mesaj, dosyalar):
        for yol, icerik in dosyalar.items():
            tam = os.path.join(self.tmp, *yol.split("/"))
            os.makedirs(os.path.dirname(tam), exist_ok=True)
            with open(tam, "wb") as f:
                f.write(icerik)
        self.assertEqual(run_gel("add", ".")[0], 0)
        code, _, err = run_gel("commit", "-m", mesaj)
        self.assertEqual(code, 0, err)


class StatusTest(StatusDepoTesti):
    def test_bos_depo_temiz(self):
        self.assertTrue(is_working_tree_clean(self.repo))
        self.assertTrue(is_working_tree_clean(self.repo, include_untracked=True))
        code, out, err = run_gel("status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("On branch main", out)
        self.assertIn("No commits yet", out)
        self.assertIn("nothing to commit", out)

    def test_untracked_dosya(self):
        self.dosya("yeni.txt", b"merhaba\n")
        st = repo_status(self.repo)
        self.assertEqual(st.staged, [])
        self.assertEqual(st.unstaged, [])
        self.assertEqual(st.untracked, ["yeni.txt"])
        self.assertTrue(is_working_tree_clean(self.repo))
        self.assertFalse(is_working_tree_clean(self.repo, include_untracked=True))

        code, out, _ = run_gel("status")
        self.assertEqual(code, 0)
        self.assertIn("Untracked files:", out)
        self.assertIn("\tyeni.txt", out)

    def test_ilk_commit_oncesi_staged(self):
        self.dosya("a.txt", b"merhaba\n")
        run_gel("add", "a.txt")
        self.assertFalse(is_working_tree_clean(self.repo))

        code, out, _ = run_gel("status")
        self.assertEqual(code, 0)
        self.assertIn("No commits yet", out)
        self.assertIn("Changes to be committed:", out)
        self.assertIn("\tnew file:   a.txt", out)

    def test_commit_sonrasi_temiz(self):
        self.ekle_ve_commit("ilk", {"a.txt": b"1\n", "src/main.py": b"print(1)\n"})
        self.assertTrue(is_working_tree_clean(self.repo))

        code, out, _ = run_gel("status")
        self.assertEqual(code, 0)
        self.assertIn("On branch main", out)
        self.assertIn("nothing to commit, working tree clean", out)

        code_s, out_s, _ = run_gel("status", "--short")
        self.assertEqual((code_s, out_s), (0, ""))

    def test_degismis_ve_silinmis_dosyalar(self):
        self.ekle_ve_commit("ilk", {"a.txt": b"1\n", "b.txt": b"2\n", "c.txt": b"3\n", "d.txt": b"4\n"})

        # a.txt: staged modified
        self.dosya("a.txt", b"1-degisti\n")
        run_gel("add", "a.txt")
        # b.txt: staged deleted
        os.remove("b.txt")
        run_gel("add", "b.txt")
        # c.txt: unstaged modified (aynı boyutta içerik değişikliği dahil)
        self.dosya("c.txt", b"9\n")
        # d.txt: unstaged deleted
        os.remove("d.txt")
        # e.txt: untracked
        self.dosya("e.txt", b"yeni\n")

        st = repo_status(self.repo)
        self.assertEqual(st.staged, [("modified", "a.txt"), ("deleted", "b.txt")])
        self.assertEqual(st.unstaged, [("modified", "c.txt"), ("deleted", "d.txt")])
        self.assertEqual(st.untracked, ["e.txt"])
        self.assertFalse(is_working_tree_clean(self.repo))

        _, out, _ = run_gel("status")
        self.assertIn("Changes to be committed:", out)
        self.assertIn("\tmodified:   a.txt", out)
        self.assertIn("\tdeleted:    b.txt", out)
        self.assertIn("Changes not staged for commit:", out)
        self.assertIn("\tmodified:   c.txt", out)
        self.assertIn("\tdeleted:    d.txt", out)
        self.assertIn("Untracked files:", out)
        self.assertIn("\te.txt", out)

    def test_ayni_dosya_hem_staged_hem_unstaged(self):
        self.ekle_ve_commit("ilk", {"a.txt": b"v1\n"})
        self.dosya("a.txt", b"v2\n")
        run_gel("add", "a.txt")
        self.dosya("a.txt", b"v3\n")

        st = repo_status(self.repo)
        self.assertEqual(st.staged, [("modified", "a.txt")])
        self.assertEqual(st.unstaged, [("modified", "a.txt")])
        _, out_s, _ = run_gel("status", "-s")
        self.assertEqual(out_s, "MM a.txt\n")

    def test_detached_head(self):
        self.ekle_ve_commit("ilk", {"a.txt": b"1\n"})
        sha = ref_resolve(self.repo, "HEAD")
        head_detach(self.repo, sha)

        _, out, _ = run_gel("status")
        self.assertTrue(out.startswith(f"HEAD detached at {sha[:7]}\n"))

    def test_alt_klasorden_goreli_yollar(self):
        self.ekle_ve_commit("ilk", {"a.txt": b"1\n", "src/main.py": b"print(1)\n"})
        self.dosya("a.txt", b"degisti\n")
        self.dosya("src/yeni.py", b"x = 1\n")

        os.chdir("src")
        _, out_s, _ = run_gel("status", "-s")
        self.assertEqual(out_s, " M ../a.txt\n?? yeni.py\n")


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(StatusDepoTesti):
    """Asıl kontrol: `gel status -s` çıktısı gerçek `git status --short -uall` ile birebir aynı mı?"""

    def git(self, *args, cwd=None):
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "core.autocrlf=false", *args],
            capture_output=True, cwd=cwd or self.tmp,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8")

    def test_karisik_senaryo_git_ile_birebir(self):
        self.ekle_ve_commit(
            "ilk",
            {
                "degisen_staged.txt": b"1\n",
                "silinen_staged.txt": b"2\n",
                "degisen_unstaged.txt": b"3\n",
                "silinen_unstaged.txt": b"4\n",
                "ikisi_birden.txt": b"5\n",
                "src/sabit.py": b"ok\n",
            },
        )

        self.dosya("yeni_staged.txt", b"yeni\n")
        self.dosya("degisen_staged.txt", b"1-yeni\n")
        os.remove("silinen_staged.txt")
        self.dosya("ikisi_birden.txt", b"5-staged\n")
        run_gel("add", "yeni_staged.txt", "degisen_staged.txt", "silinen_staged.txt", "ikisi_birden.txt")

        self.dosya("degisen_unstaged.txt", b"3-unstaged\n")
        os.remove("silinen_unstaged.txt")
        self.dosya("ikisi_birden.txt", b"5-unstaged\n")
        self.dosya("src/takipsiz.py", b"u\n")
        self.dosya("çalışma.md", b"tr\n")

        _, gel_out, _ = run_gel("status", "-s")
        self.assertEqual(gel_out, self.git("status", "--short", "-uall"))

        # core.quotepath=false iken Türkçe dosya adı düz yazılmalı ve git ile aynı olmalı
        self.git("config", "core.quotepath", "false")
        _, gel_out_tr, _ = run_gel("status", "-s")
        self.assertIn("?? çalışma.md\n", gel_out_tr)
        self.assertEqual(gel_out_tr, self.git("status", "--short", "-uall"))

        # Alt klasörden de birebir aynı olmalı
        os.chdir("src")
        _, gel_sub, _ = run_gel("status", "-s")
        self.assertEqual(gel_sub, self.git("status", "--short", "-uall", cwd=os.path.join(self.tmp, "src")))


if __name__ == "__main__":
    unittest.main()
