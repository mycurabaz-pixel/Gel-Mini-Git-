"""Adım 4 testleri: tree ayrıştırma/yazma, sıralama kuralı, ls-tree, tree yardımcıları.

Çalıştırma (proje kökünden):  py -m unittest -v   (Linux/macOS: python3 -m unittest -v)
"""

import os
import shutil
import subprocess
import unittest

from gel.objects import object_find, object_hash, object_read
from gel.repository import GEL_DIR, GelError, GelRepository, repo_config_write
from gel.trees import (
    MODE_FILE,
    MODE_TREE,
    GelTree,
    GelTreeLeaf,
    tree_build,
    tree_parse,
    tree_serialize,
    tree_to_dict,
    tree_walk,
)
from tests.test_log import commit_yaz, dal_yaz
from tests.test_objects import DepoTesti, run_gel

BOS_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
SHA_A = "e995d8e1c89654fd0a6453c2da61fb6e9da262e6"  # "merhaba\n"


class TreeFormatTest(unittest.TestCase):
    def test_bos_tree_sha(self):
        self.assertEqual(tree_build(None, []), BOS_TREE)

    def test_yaz_ve_oku(self):
        items = [GelTreeLeaf(MODE_FILE, "a.txt", SHA_A), GelTreeLeaf(MODE_TREE, "src", BOS_TREE)]
        raw = tree_serialize(items)
        # klasör modu "40000" yazılmalı, "040000" değil
        self.assertIn(b"40000 src\x00", raw)
        self.assertNotIn(b"040000", raw)
        self.assertEqual(tree_parse(raw), items)

    def test_siralama_kurali(self):
        # "a" klasörü "a/" gibi sıralanır: a.txt (0x2E) < a/ (0x2F) < a0 (0x30)
        items = [
            GelTreeLeaf(MODE_FILE, "a0", SHA_A),
            GelTreeLeaf(MODE_TREE, "a", BOS_TREE),
            GelTreeLeaf(MODE_FILE, "a.txt", SHA_A),
            GelTreeLeaf(MODE_FILE, "B", SHA_A),  # büyük harf küçükten önce
        ]
        names = [i.path for i in tree_parse(tree_serialize(items))]
        self.assertEqual(names, ["B", "a.txt", "a", "a0"])

    def test_bozuk(self):
        with self.assertRaises(GelError):
            tree_parse(b"100644 a.txt\x00kisa")


class TreeDepoTest(DepoTesti):
    def kur(self):
        a = object_hash(b"merhaba\n", b"blob", self.repo)
        b = object_hash(b"ikinci\n", b"blob", self.repo)
        entries = [("a.txt", MODE_FILE, a), ("src/main.py", MODE_FILE, b), ("src/alt/derin.txt", MODE_FILE, a)]
        return tree_build(self.repo, entries), a, b

    def test_tree_build_ve_okuma(self):
        kok, a, b = self.kur()
        t = object_read(self.repo, kok)
        self.assertIsInstance(t, GelTree)
        self.assertEqual([(i.mode, i.path) for i in t.items], [(MODE_FILE, "a.txt"), (MODE_TREE, "src")])

    def test_tree_to_dict(self):
        kok, a, b = self.kur()
        self.assertEqual(tree_to_dict(self.repo, kok), {"a.txt": a, "src/alt/derin.txt": a, "src/main.py": b})

    def test_tree_walk_tek_seviye(self):
        kok, _, _ = self.kur()
        self.assertEqual([p for p, _, _ in tree_walk(self.repo, kok, recursive=False)], ["a.txt", "src"])

    def test_object_find_committen_tree(self):
        kok, _, _ = self.kur()
        c = commit_yaz(self.repo, "ilk")
        dal_yaz(self.repo, "main", c)
        self.assertEqual(object_find(self.repo, "HEAD", fmt=b"commit"), c)
        self.assertEqual(object_find(self.repo, "HEAD", fmt=b"tree"), BOS_TREE)
        self.assertEqual(object_find(self.repo, kok, fmt=b"tree"), kok)
        with self.assertRaises(GelError):
            object_find(self.repo, "HEAD", fmt=b"tree", follow=False)

    def test_ls_tree(self):
        kok, a, b = self.kur()
        code, out, _ = run_gel("ls-tree", kok)
        self.assertEqual(code, 0)
        src = [p for p in object_read(self.repo, kok).items if p.path == "src"][0].sha
        self.assertEqual(out, f"100644 blob {a}\ta.txt\n040000 tree {src}\tsrc\n")

        code, out, _ = run_gel("ls-tree", "-r", kok)
        self.assertEqual(out.splitlines()[-1], f"100644 blob {b}\tsrc/main.py")

    def test_ls_tree_blob_hatasi(self):
        object_hash(b"merhaba\n", b"blob", self.repo)
        code, _, err = run_gel("ls-tree", SHA_A)
        self.assertEqual(code, 1)
        self.assertIn("geçilemez", err)

    def test_config_write(self):
        self.repo.conf['remote "origin"'] = {"url": "D:/merkez"}
        repo_config_write(self.repo)
        yeniden = GelRepository(self.tmp)
        self.assertEqual(yeniden.conf.get('remote "origin"', "url"), "D:/merkez")
        self.assertEqual(yeniden.conf.get("core", "repositoryformatversion"), "0")


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(DepoTesti):
    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="A", GIT_AUTHOR_EMAIL="a@b.c",
                   GIT_COMMITTER_NAME="A", GIT_COMMITTER_EMAIL="a@b.c")
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", "core.quotepath=false", *args],
            capture_output=True, env=env,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8")

    def kur(self):
        # Sıralama kuralını zorlayan isimler: a, a.txt, a0, B, Türkçe karakter
        for yol in ["a.txt", "a/ic.txt", "a0", "B", "src/main.py", "src/lib/x.py", "çalışma.md"]:
            os.makedirs(os.path.dirname(os.path.join(self.tmp, yol)) or self.tmp, exist_ok=True)
            self.dosya(yol, yol.encode("utf-8") + b"\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "ağaç")

    def test_ls_tree_ayni(self):
        self.kur()
        _, out, _ = run_gel("ls-tree", "HEAD")
        self.assertEqual(out, self.git("ls-tree", "HEAD"))

    def test_ls_tree_r_ayni(self):
        self.kur()
        _, out, _ = run_gel("ls-tree", "-r", "HEAD")
        self.assertEqual(out, self.git("ls-tree", "-r", "HEAD"))

    def test_git_tree_bayt_bayt_geri_yazilir(self):
        self.kur()
        for line in self.git("ls-tree", "-r", "-t", "HEAD").splitlines():
            mode, typ, sha = line.split("\t")[0].split()
            if typ == "tree":
                t = object_read(self.repo, sha)
                self.assertEqual(object_hash(t.serialize(), b"tree"), sha)

    def test_tree_build_git_write_tree_ile_ayni(self):
        self.kur()
        # git'in index'inden aldığımız girdilerle gel'in kurduğu tree, git write-tree ile aynı olmalı
        entries = []
        for line in self.git("ls-files", "-s").splitlines():
            meta, path = line.split("\t")
            mode, sha, _ = meta.split()
            entries.append((path, mode, sha))
        self.assertEqual(tree_build(self.repo, entries), self.git("write-tree").strip())

    def test_gel_treesini_git_okur(self):
        a = object_hash(b"merhaba\n", b"blob", self.repo)
        kok = tree_build(self.repo, [("x/y/z.txt", MODE_FILE, a), ("ana.txt", MODE_FILE, a)])
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", kok), "ana.txt\nx/y/z.txt\n")
        self.git("fsck", "--strict")


if __name__ == "__main__":
    unittest.main()
