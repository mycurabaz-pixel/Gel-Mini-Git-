"""Adım 7 testleri: index yazma (`index_write`) ve `gel add` (Kişi 2).

Çalıştırma (proje kökünden):  python3 -m unittest tests.test_add -v
"""

import os
import shutil
import subprocess
import unittest

from gel.index import (
    GelIndex,
    GelIndexEntry,
    index_parse,
    index_read,
    index_serialize,
    index_to_dict,
    index_write,
)
from gel.objects import object_read
from gel.repository import GEL_DIR, repo_config_write
from tests.test_objects import DepoTesti, run_gel

SHA_A = "e995d8e1c89654fd0a6453c2da61fb6e9da262e6"  # "merhaba\n"
SHA_BOS = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def ornek_girdi(name, sha=SHA_A, mode="100644", size=8, intent_to_add=False):
    return GelIndexEntry(
        ctime=(1795856400, 7),
        mtime=(1795856400, 5),
        dev=65024,
        ino=42,
        mode=mode,
        uid=1000,
        gid=1000,
        size=size,
        sha=sha,
        name=name,
        intent_to_add=intent_to_add,
    )


class IndexWriteTest(DepoTesti):
    def test_yaz_oku_bos(self):
        index_write(self.repo, GelIndex())
        idx = index_read(self.repo)
        self.assertEqual(idx.version, 2)
        self.assertEqual(idx.entries, [])

    def test_yaz_oku_sirali_ve_dolgu(self):
        # Karışık sırada ver, yola göre sıralanmış olarak yazılmalı
        adlar = ["z.txt", "a.txt", "src/main.py", "çalışma.md"] + ["x" * n for n in range(1, 17)]
        idx = GelIndex(entries=[ornek_girdi(n) for n in adlar])
        raw = index_serialize(idx)
        okunan = index_parse(raw)
        self.assertEqual(okunan.version, 2)
        self.assertEqual(
            [e.name for e in okunan.entries],
            sorted(adlar, key=lambda s: s.encode("utf-8")),
        )

    def test_v3_bayrak_yaz_oku(self):
        idx = GelIndex(entries=[ornek_girdi("niyet.txt", SHA_BOS, size=0, intent_to_add=True)])
        index_write(self.repo, idx)
        okunan = index_read(self.repo)
        self.assertEqual(okunan.version, 3)
        self.assertTrue(okunan.entries[0].intent_to_add)


class AddTest(DepoTesti):
    def test_tek_dosya_ekle(self):
        self.dosya("a.txt", b"merhaba\n")
        code, out, err = run_gel("add", "a.txt")
        self.assertEqual((code, out, err), (0, "", ""))

        idx = index_read(self.repo)
        self.assertEqual(index_to_dict(idx), {"a.txt": SHA_A})
        # Blob gerçekten .gel/objects içine yazılmış olmalı
        self.assertEqual(object_read(self.repo, SHA_A).serialize(), b"merhaba\n")

    def test_klasor_ve_nokta_ekle(self):
        self.dosya("a.txt", b"merhaba\n")
        os.makedirs("src/alt")
        self.dosya("src/main.py", b"print(1)\n")
        self.dosya("src/alt/yardimci.py", b"x = 2\n")

        code, _, err = run_gel("add", ".")
        self.assertEqual(code, 0, err)

        adlar = [e.name for e in index_read(self.repo).entries]
        self.assertEqual(adlar, ["a.txt", "src/alt/yardimci.py", "src/main.py"])
        # .gel klasörü asla index'e girmemeli
        self.assertFalse(any(a.startswith(GEL_DIR) for a in adlar))

    def test_dosya_guncelle_tekrar_ekle(self):
        self.dosya("a.txt", b"birinci\n")
        run_gel("add", "a.txt")
        ilk_sha = index_to_dict(index_read(self.repo))["a.txt"]

        self.dosya("a.txt", b"ikinci\n")
        code, _, err = run_gel("add", "a.txt")
        self.assertEqual(code, 0, err)

        idx = index_read(self.repo)
        self.assertEqual(len(idx.entries), 1)  # çift kayıt olmamalı
        self.assertNotEqual(idx.entries[0].sha, ilk_sha)

    def test_silinen_dosyayi_stage_et(self):
        self.dosya("a.txt", b"merhaba\n")
        self.dosya("b.txt", b"dunya\n")
        run_gel("add", ".")
        os.remove("a.txt")

        code, _, err = run_gel("add", "a.txt")
        self.assertEqual(code, 0, err)
        self.assertEqual([e.name for e in index_read(self.repo).entries], ["b.txt"])

    def test_klasorde_silinen_dosya_nokta_ile_cikar(self):
        os.makedirs("src")
        self.dosya("src/a.py", b"1\n")
        self.dosya("src/b.py", b"2\n")
        run_gel("add", "src")
        os.remove("src/a.py")

        code, _, err = run_gel("add", "src")
        self.assertEqual(code, 0, err)
        self.assertEqual([e.name for e in index_read(self.repo).entries], ["src/b.py"])

    def test_alt_klasorden_add(self):
        os.makedirs("src")
        self.dosya("src/main.py", b"print(1)\n")
        os.chdir("src")

        code, _, err = run_gel("add", "main.py")
        self.assertEqual(code, 0, err)
        self.assertEqual([e.name for e in index_read(self.repo).entries], ["src/main.py"])

    def test_olmayan_dosya_hata(self):
        code, _, err = run_gel("add", "yok.txt")
        self.assertEqual(code, 1)
        self.assertIn("bulunamadı", err)

    def test_depo_disi_hata(self):
        code, _, err = run_gel("add", "..")
        self.assertEqual(code, 1)
        self.assertIn("dışında", err)

    def test_gel_klasoru_eklenemez(self):
        code, _, err = run_gel("add", GEL_DIR)
        self.assertEqual(code, 1)
        self.assertIn("eklenemez", err)


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(DepoTesti):
    """Asıl kontrol: gel add'in yazdığı index'i gerçek git hatasız ve birebir okuyor mu?"""

    def setUp(self):
        super().setUp()
        self.repo.conf["user"] = {"name": "Test Kişi", "email": "test@ornek.com"}
        repo_config_write(self.repo)

    def git(self, *args):
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "core.autocrlf=false", *args],
            capture_output=True, cwd=self.tmp,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8")

    def test_gel_add_git_ls_files_ayni(self):
        for yol in ["a.txt", "a/ic.txt", "a0", "src/main.py", "çalışma.md", "boş dosya.txt"]:
            os.makedirs(os.path.dirname(os.path.join(self.tmp, yol)) or self.tmp, exist_ok=True)
            self.dosya(yol, yol.encode("utf-8") + b"\n")

        code, _, err = run_gel("add", ".")
        self.assertEqual(code, 0, err)

        _, gel_out, _ = run_gel("ls-files", "-s")
        self.assertEqual(gel_out, self.git("ls-files", "-s"))
        # Gerçek git bütün dosyaları temizce staged (A) olarak görmeli, çalışma klasörü farkı olmamalı
        status_out = self.git("status", "--short")
        self.assertTrue(all(line.startswith("A  ") for line in status_out.splitlines()), status_out)
        self.git("fsck", "--strict")

    def test_tam_zincir_init_add_commit_log(self):
        """Gerçek git'e hiç dokunmadan gel init -> add -> commit -> log zinciri."""
        self.dosya("a.txt", b"merhaba\n")
        os.makedirs("src")
        self.dosya("src/app.py", b"print('gel')\n")

        self.assertEqual(run_gel("add", ".")[0], 0)
        code, _, err = run_gel("commit", "-m", "ilk commit")
        self.assertEqual(code, 0, err)

        self.dosya("a.txt", b"merhaba dunya\n")
        self.assertEqual(run_gel("add", "a.txt")[0], 0)
        code, _, err = run_gel("commit", "-m", "ikinci commit")
        self.assertEqual(code, 0, err)

        _, gel_log, _ = run_gel("log", "--oneline")
        self.assertEqual(gel_log, self.git("log", "--oneline"))
        self.assertEqual(self.git("status", "--short"), "")
        self.git("fsck", "--strict")


if __name__ == "__main__":
    unittest.main()
