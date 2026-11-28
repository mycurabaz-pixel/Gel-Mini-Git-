"""Adım 6 testleri: index okuma (v2/v3), sağlama toplamı, ls-files, yol tırnaklama.

Çalıştırma (proje kökünden):  py -m unittest -v   (Linux/macOS: python3 -m unittest -v)
"""

import hashlib
import os
import shutil
import struct
import subprocess
import unittest

from gel.index import GelIndex, index_parse, index_read, index_to_dict, quote_path
from gel.repository import GEL_DIR, GelError, repo_path
from tests.test_objects import DepoTesti, run_gel

SHA_A = "e995d8e1c89654fd0a6453c2da61fb6e9da262e6"  # "merhaba\n"
SHA_BOS = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def girdi(name, sha, mode=0o100644, size=8, flags_extra=0, ext=None, mtime=(1795856400, 5)):
    """Test için tek bir index girdisinin baytlarını üretir (git'in formatıyla)."""
    nb = name.encode("utf-8")
    flags = min(len(nb), 0xFFF) | flags_extra
    b = struct.pack(">IIIIIIIIII20sH", 1795856400, 7, mtime[0], mtime[1], 65024, 42, mode, 1000, 1000, size,
                    bytes.fromhex(sha), flags)
    if ext is not None:
        b += struct.pack(">H", ext)
    b += nb
    b += b"\x00" * (8 - len(b) % 8)  # 1–8 adet \0
    return b


def index_baytlari(girdiler, version=2, uzanti=b""):
    body = b"DIRC" + struct.pack(">II", version, len(girdiler)) + b"".join(girdiler) + uzanti
    return body + hashlib.sha1(body).digest()


class IndexFormatTest(unittest.TestCase):
    def test_bos_index(self):
        idx = index_parse(index_baytlari([]))
        self.assertEqual(idx.version, 2)
        self.assertEqual(idx.entries, [])

    def test_girdiler(self):
        raw = index_baytlari([girdi("a.txt", SHA_A), girdi("src/alt/uzun_bir_dosya_adi.py", SHA_BOS, size=0)])
        idx = index_parse(raw)
        self.assertEqual([e.name for e in idx.entries], ["a.txt", "src/alt/uzun_bir_dosya_adi.py"])
        a = idx.entries[0]
        self.assertEqual((a.mode, a.sha, a.size, a.stage), ("100644", SHA_A, 8, 0))
        self.assertEqual(a.mtime, (1795856400, 5))
        self.assertEqual((a.dev, a.ino, a.uid, a.gid), (65024, 42, 1000, 1000))
        self.assertEqual(index_to_dict(idx), {"a.txt": SHA_A, "src/alt/uzun_bir_dosya_adi.py": SHA_BOS})

    def test_dolgu_her_uzunlukta(self):
        # Ad uzunluğu 1..16: dolgu 1 ile 8 arasında değişir, hepsi doğru okunmalı
        adlar = ["x" * n for n in range(1, 17)]
        idx = index_parse(index_baytlari([girdi(n, SHA_A) for n in adlar]))
        self.assertEqual([e.name for e in idx.entries], adlar)

    def test_modlar_ve_utf8(self):
        raw = index_baytlari([girdi("çalış.sh", SHA_A, mode=0o100755), girdi("link", SHA_A, mode=0o120000)])
        idx = index_parse(raw)
        self.assertEqual([(e.name, e.mode) for e in idx.entries], [("çalış.sh", "100755"), ("link", "120000")])

    def test_v3_extended_bayrak(self):
        raw = index_baytlari([girdi("yeni.txt", SHA_BOS, flags_extra=0x4000, ext=0x2000), girdi("z", SHA_A)], version=3)
        idx = index_parse(raw)
        self.assertTrue(idx.entries[0].intent_to_add)
        self.assertEqual(idx.entries[1].name, "z")

    def test_uzantilar(self):
        uz = b"TREE" + struct.pack(">I", 5) + b"12345"
        idx = index_parse(index_baytlari([girdi("a", SHA_A)], uzanti=uz))
        self.assertEqual(idx.extensions, [(b"TREE", b"12345")])

    def test_bozuk(self):
        iyi = index_baytlari([girdi("a", SHA_A)])
        with self.assertRaisesRegex(GelError, "sağlama"):
            index_parse(iyi[:-1] + bytes([iyi[-1] ^ 1]))
        with self.assertRaisesRegex(GelError, "DIRC"):
            body = b"XXXX" + iyi[4:-20]
            index_parse(body + hashlib.sha1(body).digest())
        with self.assertRaisesRegex(GelError, "sürümü 4"):
            body = b"DIRC" + struct.pack(">II", 4, 0)
            index_parse(body + hashlib.sha1(body).digest())
        with self.assertRaisesRegex(GelError, "kısa"):
            index_parse(b"DIRC")


class QuotePathTest(unittest.TestCase):
    def test_tirnaklama(self):
        self.assertEqual(quote_path("a.txt"), "a.txt")
        self.assertEqual(quote_path("a b.txt"), "a b.txt")  # boşluk tırnaklanmaz
        self.assertEqual(quote_path('çalışma "q".md'), '"\\303\\247al\\304\\261\\305\\237ma \\"q\\".md"')
        self.assertEqual(quote_path('çalışma "q".md', quotepath=False), '"çalışma \\"q\\".md"')
        self.assertEqual(quote_path("çalışma.md", quotepath=False), "çalışma.md")
        self.assertEqual(quote_path("a\tb\\c"), '"a\\tb\\\\c"')


class LsFilesTest(DepoTesti):
    def index_yaz(self, girdiler):
        with open(repo_path(self.repo, "index"), "wb") as f:
            f.write(index_baytlari(girdiler))

    def test_index_yoksa_bos(self):
        self.assertEqual(index_read(self.repo).entries, [])
        code, out, _ = run_gel("ls-files")
        self.assertEqual((code, out), (0, ""))

    def test_ls_files(self):
        self.index_yaz([girdi("a.txt", SHA_A), girdi("src/main.py", SHA_BOS, size=0)])
        _, out, _ = run_gel("ls-files")
        self.assertEqual(out, "a.txt\nsrc/main.py\n")
        _, out, _ = run_gel("ls-files", "-s")
        self.assertEqual(out, f"100644 {SHA_A} 0\ta.txt\n100644 {SHA_BOS} 0\tsrc/main.py\n")

    def test_alt_klasorden(self):
        self.index_yaz([girdi("a.txt", SHA_A), girdi("src/alt/z", SHA_BOS), girdi("src/main.py", SHA_BOS)])
        os.makedirs("src/alt")
        os.chdir("src")
        _, out, _ = run_gel("ls-files")
        self.assertEqual(out, "alt/z\nmain.py\n")

    def test_debug(self):
        self.index_yaz([girdi("a.txt", SHA_A)])
        _, out, _ = run_gel("ls-files", "--debug")
        self.assertEqual(
            out,
            "a.txt\n  ctime: 1795856400:7\n  mtime: 1795856400:5\n  dev: 65024\tino: 42\n"
            "  uid: 1000\tgid: 1000\n  size: 8\tflags: 0\n",
        )

    def test_bozuk_index_hatasi(self):
        with open(repo_path(self.repo, "index"), "wb") as f:
            f.write(b"bozuk dosya icerigi burada" * 3)
        code, _, err = run_gel("ls-files")
        self.assertEqual(code, 1)
        self.assertIn("Bozuk index", err)


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(DepoTesti):
    """Asıl kontrol: gerçek git'in yazdığı index'i gel aynen okuyabiliyor mu?"""

    def git(self, *args, cwd=None):
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "core.autocrlf=false", *args],
            capture_output=True, cwd=cwd or self.tmp,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8")

    def kur(self):
        for yol in ["a.txt", "a/ic.txt", "a0", "B", "src/main.py", "src/lib/x.py", "çalışma.md", "boş dosya"]:
            os.makedirs(os.path.dirname(os.path.join(self.tmp, yol)) or self.tmp, exist_ok=True)
            self.dosya(yol, yol.encode("utf-8") + b"\n")
        self.git("add", ".")

    def test_ls_files_ayni(self):
        self.kur()
        _, out, _ = run_gel("ls-files")
        self.assertEqual(out, self.git("ls-files"))

    def test_ls_files_s_ayni(self):
        self.kur()
        _, out, _ = run_gel("ls-files", "-s")
        self.assertEqual(out, self.git("ls-files", "-s"))

    def test_quotepath_false_ayni(self):
        self.kur()
        self.git("config", "core.quotepath", "false")  # git bunu sekmeyle girintili yazar
        _, out, _ = run_gel("ls-files")
        self.assertIn("çalışma.md\n", out)
        self.assertEqual(out, self.git("ls-files"))

    def test_debug_ayni(self):
        self.kur()
        _, out, _ = run_gel("ls-files", "--debug")
        self.assertEqual(out, self.git("ls-files", "--debug"))

    def test_girdiler_dosyalarla_tutarli(self):
        self.kur()
        for e in index_read(self.repo).entries:
            yol = os.path.join(self.tmp, *e.name.split("/"))
            st = os.stat(yol)
            self.assertEqual(e.size, st.st_size, e.name)
            self.assertEqual(e.mtime[0], int(st.st_mtime), e.name)

    def test_v3_intent_to_add(self):
        self.kur()
        self.dosya("niyet.txt", b"sonra eklenecek\n")
        self.git("add", "-N", "niyet.txt")  # intent-to-add: git index'i sürüm 3 yazar
        idx = index_read(self.repo)
        self.assertEqual(idx.version, 3)
        niyet = [e for e in idx.entries if e.name == "niyet.txt"][0]
        self.assertTrue(niyet.intent_to_add)
        _, out, _ = run_gel("ls-files")
        self.assertEqual(out, self.git("ls-files"))

    def test_commit_sonrasi_tree_uzantisi(self):
        self.kur()
        env_args = ["-c", "user.name=A", "-c", "user.email=a@b.c", "-c", "commit.gpgsign=false"]
        self.git(*env_args, "commit", "-q", "-m", "x")
        self.git("write-tree")  # TREE uzantısını (cache-tree) yazdırır
        idx = index_read(self.repo)
        self.assertIn(b"TREE", [sig for sig, _ in idx.extensions])
        _, out, _ = run_gel("ls-files", "-s")
        self.assertEqual(out, self.git("ls-files", "-s"))


if __name__ == "__main__":
    unittest.main()
