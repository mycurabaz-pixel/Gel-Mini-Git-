"""Adım 1 testleri: gel init ve repo_find().

Çalıştırma (proje kökünden):  python -m unittest -v
"""

import io
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from gel.cli import main
from gel.repository import GEL_DIR, GelError, GelRepository, repo_create, repo_find


def run_gel(*args):
    """gel'i alt süreç açmadan çalıştırır; (çıkış kodu, stdout, stderr) döner."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class InitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_klasor_yapisi(self):
        code, out, _ = run_gel("init", self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("Boş gel deposu", out)

        g = os.path.join(self.tmp, GEL_DIR)
        for d in ["objects", "refs/heads", "refs/tags", "branches"]:
            self.assertTrue(os.path.isdir(os.path.join(g, d)), d)
        for f in ["HEAD", "config", "description"]:
            self.assertTrue(os.path.isfile(os.path.join(g, f)), f)

        with open(os.path.join(g, "HEAD")) as f:
            self.assertEqual(f.read(), "ref: refs/heads/main\n")

    def test_olmayan_klasoru_olusturur(self):
        hedef = os.path.join(self.tmp, "yeni", "proje")
        code, _, _ = run_gel("init", hedef)
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isdir(os.path.join(hedef, GEL_DIR)))

    def test_iki_kez_init_hata_verir(self):
        run_gel("init", self.tmp)
        code, _, err = run_gel("init", self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("Zaten bir gel deposu var", err)

    def test_depo_acilabilir(self):
        repo_create(self.tmp)
        repo = GelRepository(self.tmp)
        self.assertEqual(repo.conf.get("core", "repositoryformatversion"), "0")


    def test_girintili_config_okunur(self):
        # Gerçek git ayarları sekmeyle girintili yazar; gel bunları doğru okumalı
        repo_create(self.tmp)
        with open(os.path.join(self.tmp, GEL_DIR, "config"), "w", encoding="utf-8") as f:
            f.write("[core]\n\trepositoryformatversion = 0\n\tbare = false\n\tquotepath = false\n")
        repo = GelRepository(self.tmp)
        self.assertEqual(repo.conf.get("core", "bare"), "false")
        self.assertFalse(repo.conf.getboolean("core", "quotepath"))


class RepoFindTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_alt_klasorden_bulur(self):
        repo_create(self.tmp)
        alt = os.path.join(self.tmp, "a", "b", "c")
        os.makedirs(alt)
        self.assertEqual(repo_find(alt).worktree, self.tmp)

    def test_depo_yoksa(self):
        self.assertIsNone(repo_find(self.tmp, required=False))
        with self.assertRaises(GelError):
            repo_find(self.tmp)


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(unittest.TestCase):
    """Asıl kontrol: gerçek git, gel'in oluşturduğu .gel klasörünü depo olarak tanıyor mu?"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def git(self, *args):
        return subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp, *args],
            capture_output=True,
            text=True,
        )

    def test_git_status_calisiyor(self):
        repo_create(self.tmp)
        r = self.git("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("main", r.stdout)
        # .gel klasörü takip edilmeyen dosya olarak görünmemeli
        self.assertNotIn(".gel", r.stdout)

    def test_git_dali_main_goruyor(self):
        repo_create(self.tmp)
        r = self.git("symbolic-ref", "HEAD")
        self.assertEqual(r.stdout.strip(), "refs/heads/main")


if __name__ == "__main__":
    unittest.main()
