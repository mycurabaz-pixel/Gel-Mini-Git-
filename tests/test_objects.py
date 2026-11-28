"""Adım 2 testleri: object deposu, hash-object, cat-file.

Çalıştırma (proje kökünden):  py -m unittest -v   (Linux/macOS: python3 -m unittest -v)
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout

from gel.cli import main
from gel.objects import GelBlob, object_find, object_hash, object_path, object_read, object_write
from gel.repository import GEL_DIR, GelError, repo_create

# `printf 'merhaba\n' | git hash-object --stdin` -> bilinen sabit değer
MERHABA_SHA = "e995d8e1c89654fd0a6453c2da61fb6e9da262e6"
BOS_SHA = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"  # boş blob, her git deposunda aynı


def run_gel(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class DepoTesti(unittest.TestCase):
    """Her test geçici bir depoda ve o deponun içinde (cwd) çalışır."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.repo = repo_create(self.tmp)
        self.eski_cwd = os.getcwd()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.eski_cwd)
        # Git objeleri salt-okunur yapar; Windows'ta silebilmek için izni aç.
        def izin_ac(func, path, _):
            os.chmod(path, 0o666)
            func(path)

        if sys.version_info >= (3, 12):
            shutil.rmtree(self.tmp, onexc=izin_ac)
        else:
            shutil.rmtree(self.tmp, onerror=izin_ac)

    def dosya(self, ad, icerik: bytes):
        with open(os.path.join(self.tmp, ad), "wb") as f:
            f.write(icerik)
        return ad


class ObjectDeposuTest(DepoTesti):
    def test_bilinen_sha(self):
        self.assertEqual(object_hash(b"merhaba\n", b"blob"), MERHABA_SHA)
        self.assertEqual(object_hash(b"", b"blob"), BOS_SHA)

    def test_yazmadan_hash_diske_dokunmaz(self):
        object_hash(b"merhaba\n", b"blob")
        self.assertFalse(os.path.exists(object_path(self.repo, MERHABA_SHA)))

    def test_yaz_ve_oku(self):
        blob = GelBlob(b"ikili \x00\xff veri\r\n")
        sha = object_write(blob, self.repo)
        yol = object_path(self.repo, sha)
        self.assertTrue(yol.endswith(os.path.join("objects", sha[:2], sha[2:])))

        okunan = object_read(self.repo, sha)
        self.assertIsInstance(okunan, GelBlob)
        self.assertEqual(okunan.blobdata, b"ikili \x00\xff veri\r\n")

    def test_disk_formati(self):
        sha = object_hash(b"merhaba\n", b"blob", self.repo)
        with open(object_path(self.repo, sha), "rb") as f:
            self.assertEqual(zlib.decompress(f.read()), b"blob 8\x00merhaba\n")

    def test_iki_kez_yazmak_sorun_degil(self):
        a = object_hash(b"x", b"blob", self.repo)
        b = object_hash(b"x", b"blob", self.repo)
        self.assertEqual(a, b)

    def test_olmayan_obje(self):
        with self.assertRaises(GelError):
            object_read(self.repo, "0" * 40)

    def test_desteklenmeyen_tur(self):
        # Elle bir "tag" objesi yaz: sınıfı henüz yok, ama anlaşılır hata vermeli.
        raw = b"tag 3\x00abc"
        import hashlib

        sha = hashlib.sha1(raw).hexdigest()
        with open(object_path(self.repo, sha, mkdir=True), "wb") as f:
            f.write(zlib.compress(raw))
        with self.assertRaisesRegex(GelError, "henüz desteklenmiyor"):
            object_read(self.repo, sha)

    def test_object_find(self):
        self.assertEqual(object_find(self.repo, MERHABA_SHA.upper()), MERHABA_SHA)
        with self.assertRaises(GelError):
            object_find(self.repo, "HEAD")


class KomutTest(DepoTesti):
    def test_hash_object(self):
        self.dosya("a.txt", b"merhaba\n")
        code, out, _ = run_gel("hash-object", "a.txt")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), MERHABA_SHA)
        self.assertFalse(os.path.exists(object_path(self.repo, MERHABA_SHA)))

    def test_hash_object_w_ve_cat_file(self):
        self.dosya("a.txt", b"merhaba\n")
        code, out, _ = run_gel("hash-object", "-w", "a.txt")
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(object_path(self.repo, MERHABA_SHA)))

        code, out, _ = run_gel("cat-file", "blob", MERHABA_SHA)
        self.assertEqual(code, 0)
        self.assertEqual(out, "merhaba\n")

    def test_alt_klasorden_calisir(self):
        os.makedirs("alt/klasor")
        self.dosya("alt/klasor/b.txt", b"merhaba\n")
        os.chdir("alt/klasor")
        code, out, _ = run_gel("hash-object", "-w", "b.txt")
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(object_path(self.repo, MERHABA_SHA)))

    def test_hatalar(self):
        code, _, err = run_gel("hash-object", "yok.txt")
        self.assertEqual(code, 1)
        self.assertIn("Dosya okunamadı", err)

        code, _, err = run_gel("cat-file", "blob", "0" * 40)
        self.assertEqual(code, 1)
        self.assertIn("Obje bulunamadı", err)

        object_hash(b"x", b"blob", self.repo)
        code, _, err = run_gel("cat-file", "tree", object_hash(b"x", b"blob"))
        self.assertEqual(code, 1)
        self.assertIn("blob", err)


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(DepoTesti):
    """Asıl kontrol: gel ve gerçek git birbirinin objelerini okuyabiliyor mu?"""

    def git(self, *args, girdi=None):
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp, *args],
            capture_output=True,
            input=girdi,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_ayni_sha(self):
        # Satır sonu dönüşümü olmasın diye --no-filters (Windows'ta autocrlf açık olabilir).
        for icerik in [b"merhaba\n", b"", b"satir1\r\nsatir2\r\n", bytes(range(256))]:
            self.dosya("f.bin", icerik)
            _, out, _ = run_gel("hash-object", "f.bin")
            git_sha = self.git("hash-object", "--no-filters", "f.bin").decode().strip()
            self.assertEqual(out.strip(), git_sha, icerik)

    def test_gel_yazar_git_okur(self):
        sha = object_hash(b"gel yazdi\n", b"blob", self.repo)
        self.assertEqual(self.git("cat-file", "-p", sha), b"gel yazdi\n")
        self.assertEqual(self.git("cat-file", "-t", sha).strip(), b"blob")

    def test_git_yazar_gel_okur(self):
        sha = self.git("hash-object", "-w", "--stdin", girdi=b"git yazdi\n").decode().strip()
        self.assertEqual(object_read(self.repo, sha).blobdata, b"git yazdi\n")

    def test_git_fsck_temiz(self):
        object_hash(b"bir\n", b"blob", self.repo)
        object_hash(b"iki\n", b"blob", self.repo)
        self.git("fsck", "--strict")


if __name__ == "__main__":
    unittest.main()
