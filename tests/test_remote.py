"""Uzak depo testleri: remote, fetch, push, pull, clone, init --bare (Mustafa).

Her test geçici bir klasörde üç depo kurar:
    merkez/   bare depo (gel init --bare)
    a/        birinci geliştirici
    b/        ikinci geliştirici (a'nın gönderdiğini çeker)

Çalıştırma (proje kökünden):  py -m unittest tests.test_remote -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest

from gel.refs import ref_resolve
from gel.remote import reachable, remote_list, upstream_get
from gel.repository import GelError, repo_config_write, repo_create, repo_open
from tests.test_objects import run_gel


class UzakDepoTesti(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.eski_cwd = os.getcwd()
        self.merkez = os.path.join(self.tmp, "merkez")
        repo_create(self.merkez, bare=True)
        self.a = self.depo("a")

    def tearDown(self):
        os.chdir(self.eski_cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- yardımcılar ---

    def depo(self, ad, remote=True):
        yol = os.path.join(self.tmp, ad)
        repo = repo_create(yol)
        repo.conf["user"] = {"name": "Test Kişi", "email": "test@ornek.com"}
        repo_config_write(repo)
        if remote:
            os.chdir(yol)
            self.gel("remote", "add", "origin", "../merkez")
        return yol

    def gel(self, *args, beklenen=0):
        code, out, err = run_gel(*args)
        self.assertEqual(code, beklenen, err or out)
        return out if beklenen == 0 else err

    def git_kimligi(self, yol):
        """clone ile açılan depoya kimlik yaz (commit yapabilsin)."""
        repo = repo_open(yol)
        repo.conf["user"] = {"name": "Test Kişi", "email": "test@ornek.com"}
        repo_config_write(repo)

    def commit(self, yol, mesaj, dosyalar):
        os.chdir(yol)
        for ad, icerik in dosyalar.items():
            tam = os.path.join(yol, *ad.split("/"))
            os.makedirs(os.path.dirname(tam), exist_ok=True)
            with open(tam, "wb") as f:
                f.write(icerik)
        self.gel("add", *dosyalar.keys())
        self.gel("commit", "-m", mesaj)
        return ref_resolve(repo_open(yol), "HEAD")

    def oku(self, yol, ad):
        with open(os.path.join(yol, *ad.split("/")), "rb") as f:
            return f.read()

    def merkez_sha(self, dal="main"):
        return ref_resolve(repo_open(self.merkez), f"refs/heads/{dal}")


class InitBareTest(UzakDepoTesti):
    def test_bare_yapisi(self):
        for p in ("HEAD", "config", "objects", "refs/heads", "refs/tags"):
            self.assertTrue(os.path.exists(os.path.join(self.merkez, p)), p)
        self.assertFalse(os.path.exists(os.path.join(self.merkez, ".gel")))
        repo = repo_open(self.merkez)
        self.assertTrue(repo.bare)
        self.assertEqual(repo.conf.get("core", "bare"), "true")

    def test_cli(self):
        os.chdir(self.tmp)
        out = self.gel("init", "--bare", "ikinci")
        self.assertIn("bare", out)
        self.assertTrue(repo_open(os.path.join(self.tmp, "ikinci")).bare)


class RemoteTest(UzakDepoTesti):
    def test_listele(self):
        self.assertEqual(self.gel("remote"), "origin\n")
        self.assertEqual(self.gel("remote", "-v"), "origin\t../merkez (fetch)\norigin\t../merkez (push)\n")

    def test_ayni_ad_iki_kez(self):
        err = self.gel("remote", "add", "origin", "../baska", beklenen=1)
        self.assertIn("zaten var", err)

    def test_sil(self):
        self.gel("remote", "remove", "origin")
        self.assertEqual(remote_list(repo_open(self.a)), {})
        self.gel("remote", "remove", "origin", beklenen=1)

    @unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
    def test_git_ayari_anliyor(self):
        r = subprocess.run(["git", "--git-dir", os.path.join(self.a, ".gel"), "remote", "-v"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("origin\t../merkez (fetch)", r.stdout)

    def test_olmayan_uzak_depo(self):
        err = self.gel("push", "yok", "main", beklenen=1)
        self.assertIn("uzak depo yok", err)


class PushTest(UzakDepoTesti):
    def test_ilk_push(self):
        sha = self.commit(self.a, "bir", {"a.txt": b"1\n", "src/b.txt": b"b\n"})
        out = self.gel("push", "-u", "origin", "main")
        self.assertIn("[new branch]", out)
        self.assertEqual(self.merkez_sha(), sha)
        self.assertEqual(ref_resolve(repo_open(self.a), "refs/remotes/origin/main"), sha)
        self.assertEqual(upstream_get(repo_open(self.a), "main"), ("origin", "main"))
        # bütün objeler (commit, 2 tree, 2 blob) merkezde
        self.assertEqual(reachable(repo_open(self.merkez), sha), reachable(repo_open(self.a), sha))
        self.assertEqual(len(reachable(repo_open(self.merkez), sha)), 5)

    def test_sadece_eksik_objeler_kopyalanir(self):
        self.commit(self.a, "bir", {"a.txt": b"1\n"})
        self.gel("push", "-u")
        sha = self.commit(self.a, "iki", {"a.txt": b"2\n"})
        eksik = reachable(repo_open(self.a), sha, repo_open(self.merkez))
        self.assertEqual(len(eksik), 3)  # yeni commit, yeni tree, yeni blob
        out = self.gel("push")
        self.assertIn("..", out)
        self.assertEqual(self.merkez_sha(), sha)

    def test_guncel(self):
        self.commit(self.a, "bir", {"a.txt": b"1\n"})
        self.gel("push", "-u")
        self.assertEqual(self.gel("push"), "Everything up-to-date\n")

    def test_fast_forward_degilse_reddedilir(self):
        self.commit(self.a, "bir", {"a.txt": b"1\n"})
        self.gel("push", "-u")
        b = self.depo("b")
        self.gel("pull")
        b_sha = self.commit(b, "b'nin", {"b.txt": b"b\n"})
        self.gel("push", "-u")
        self.commit(self.a, "a'nın", {"a.txt": b"2\n"})
        err = self.gel("push", beklenen=1)
        self.assertIn("fast-forward değil", err)
        self.assertEqual(self.merkez_sha(), b_sha)  # merkez değişmedi

    def test_commit_yokken(self):
        err = self.gel("push", beklenen=1)
        self.assertIn("commit'i yok", err)

    def test_calisma_klasorlu_depoda_acik_dala_push_reddedilir(self):
        b = self.depo("b", remote=False)
        self.commit(b, "b", {"b.txt": b"b\n"})
        os.chdir(self.a)
        self.gel("remote", "add", "b", "../b")
        self.commit(self.a, "bir", {"a.txt": b"1\n"})
        err = self.gel("push", "b", "main", beklenen=1)
        self.assertIn("--bare", err)

    @unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
    def test_git_merkezi_okuyabiliyor(self):
        sha = self.commit(self.a, "bir", {"a.txt": b"1\n", "src/b.txt": b"b\n"})
        self.gel("push", "-u")
        r = subprocess.run(["git", "--git-dir", self.merkez, "fsck", "--full", "--strict"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run(["git", "--git-dir", self.merkez, "rev-parse", "main"],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), sha)


class FetchPullTest(UzakDepoTesti):
    def setUp(self):
        super().setUp()
        self.ilk = self.commit(self.a, "bir", {"a.txt": b"1\n", "src/b.txt": b"b\n"})
        self.gel("push", "-u")
        self.b = self.depo("b")

    def test_bos_depoya_pull(self):
        out = self.gel("pull")
        self.assertIn("Fast-forward", out)
        self.assertEqual(self.oku(self.b, "src/b.txt"), b"b\n")
        self.assertEqual(ref_resolve(repo_open(self.b), "HEAD"), self.ilk)
        self.assertIn("nothing to commit", self.gel("status"))

    def test_fetch_yerel_dala_dokunmaz(self):
        self.gel("pull")
        self.commit(self.a, "iki", {"a.txt": b"2\n"})
        os.chdir(self.a)
        self.gel("push")
        os.chdir(self.b)
        out = self.gel("fetch")
        self.assertIn("origin/main", out)
        self.assertEqual(ref_resolve(repo_open(self.b), "HEAD"), self.ilk)
        self.assertEqual(self.oku(self.b, "a.txt"), b"1\n")
        self.assertEqual(self.gel("fetch"), "")  # değişiklik yoksa sessiz

    def test_pull_fast_forward_dosya_ekler_siler(self):
        self.gel("pull")
        os.chdir(self.a)
        self.gel("rm", "src/b.txt")
        son = self.commit(self.a, "iki", {"a.txt": b"2\n", "yeni/c.txt": b"c\n"})
        self.gel("push")
        os.chdir(self.b)
        out = self.gel("pull")
        self.assertIn(f"{self.ilk[:7]}..{son[:7]}", out)
        self.assertEqual(self.oku(self.b, "a.txt"), b"2\n")
        self.assertEqual(self.oku(self.b, "yeni/c.txt"), b"c\n")
        self.assertFalse(os.path.exists(os.path.join(self.b, "src")))
        self.assertIn("nothing to commit", self.gel("status"))

    def test_guncel(self):
        self.gel("pull")
        self.assertIn("Already up to date", self.gel("pull"))

    def test_kaydedilmemis_degisiklik_varsa_reddedilir(self):
        self.gel("pull")
        self.commit(self.a, "iki", {"a.txt": b"2\n"})
        os.chdir(self.a)
        self.gel("push")
        os.chdir(self.b)
        with open("a.txt", "wb") as f:
            f.write(b"yerel\n")
        err = self.gel("pull", beklenen=1)
        self.assertIn("Kaydedilmemiş", err)
        self.assertEqual(ref_resolve(repo_open(self.b), "HEAD"), self.ilk)  # dal ilerlemedi
        self.assertEqual(self.oku(self.b, "a.txt"), b"yerel\n")

    def test_ayrilmis_dallar(self):
        self.gel("pull")
        b_sha = self.commit(self.b, "b", {"b.txt": b"b\n"})
        self.commit(self.a, "a", {"a.txt": b"2\n"})
        os.chdir(self.a)
        self.gel("push")
        os.chdir(self.b)
        err = self.gel("pull", beklenen=1)
        self.assertIn("ayrılmış", err)
        self.assertEqual(ref_resolve(repo_open(self.b), "HEAD"), b_sha)

    def test_detached_head(self):
        self.gel("pull")
        self.gel("checkout", self.ilk)
        err = self.gel("pull", beklenen=1)
        self.assertIn("detached", err)


class CloneTest(UzakDepoTesti):
    def test_clone(self):
        sha = self.commit(self.a, "bir", {"a.txt": b"1\n", "src/b.txt": b"b\n"})
        self.gel("push", "-u")
        self.gel("checkout", "-b", "yan")
        self.gel("push", "origin", "yan")
        os.chdir(self.tmp)

        out = self.gel("clone", "merkez", "kopya")

        self.assertIn("Cloning into 'kopya'", out)
        kopya = os.path.join(self.tmp, "kopya")
        repo = repo_open(kopya)
        self.assertEqual(ref_resolve(repo, "HEAD"), sha)
        self.assertEqual(ref_resolve(repo, "refs/remotes/origin/yan"), sha)
        self.assertEqual(upstream_get(repo, "main"), ("origin", "main"))
        self.assertEqual(self.oku(kopya, "src/b.txt"), b"b\n")
        os.chdir(kopya)
        self.assertIn("nothing to commit", self.gel("status"))

        # kopyadan push, a'dan pull
        self.git_kimligi(kopya)
        son = self.commit(kopya, "kopyadan", {"a.txt": b"2\n"})
        self.gel("push")
        os.chdir(self.a)
        self.gel("checkout", "main")
        self.gel("pull")
        self.assertEqual(ref_resolve(repo_open(self.a), "HEAD"), son)

    def test_bos_depo(self):
        os.chdir(self.tmp)
        out = self.gel("clone", "merkez", "kopya")
        self.assertIn("empty repository", out)

    def test_hedef_dolu(self):
        os.chdir(self.tmp)
        err = self.gel("clone", "merkez", "a", beklenen=1)
        self.assertIn("boş değil", err)

    def test_depo_olmayan_kaynak(self):
        os.makedirs(os.path.join(self.tmp, "bos"))
        os.chdir(self.tmp)
        with self.assertRaises(GelError):
            repo_open(os.path.join(self.tmp, "bos"))
        self.gel("clone", "bos", "x", beklenen=1)


if __name__ == "__main__":
    unittest.main()
