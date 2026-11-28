"""Adım 5 testleri: ref okuma/yazma, packed-refs, isimden SHA, rev-parse, show-ref.

Çalıştırma (proje kökünden):  py -m unittest -v   (Linux/macOS: python3 -m unittest -v)
"""

import os
import shutil
import subprocess
import unittest

from gel.commits import GelTag
from gel.objects import object_find, object_hash, object_read, object_write
from gel.refs import (
    head_branch,
    head_detach,
    head_set_branch,
    name_resolve,
    ref_create,
    ref_delete,
    ref_list,
    ref_resolve,
)
from gel.repository import GEL_DIR, GelError, repo_path
from tests.test_log import BOS_TREE, commit_yaz
from tests.test_objects import DepoTesti, run_gel


class RefYazmaOkumaTest(DepoTesti):
    def test_ref_create_ve_resolve(self):
        a = commit_yaz(self.repo, "a")
        ref_create(self.repo, "refs/heads/yan/ozellik", a)  # alt klasörlü dal adı
        self.assertEqual(ref_resolve(self.repo, "refs/heads/yan/ozellik"), a)
        with open(repo_path(self.repo, "refs", "heads", "yan", "ozellik"), "rb") as f:
            self.assertEqual(f.read(), a.encode() + b"\n")  # Windows'ta da \r\n değil
        with self.assertRaises(GelError):
            ref_create(self.repo, "refs/heads/x", "kisa")

    def test_ref_delete(self):
        a = commit_yaz(self.repo, "a")
        ref_create(self.repo, "refs/heads/sil", a)
        ref_delete(self.repo, "refs/heads/sil")
        self.assertIsNone(ref_resolve(self.repo, "refs/heads/sil"))

    def test_head_dal_ve_detached(self):
        a = commit_yaz(self.repo, "a")
        ref_create(self.repo, "refs/heads/yan", a)
        head_set_branch(self.repo, "yan")
        self.assertEqual(head_branch(self.repo), "yan")
        self.assertEqual(ref_resolve(self.repo, "HEAD"), a)
        head_detach(self.repo, a)
        self.assertIsNone(head_branch(self.repo))
        self.assertEqual(ref_resolve(self.repo, "HEAD"), a)

    def test_packed_refs(self):
        a = commit_yaz(self.repo, "a")
        b = commit_yaz(self.repo, "b", parents=[a])
        with open(repo_path(self.repo, "packed-refs"), "w") as f:
            f.write(f"# pack-refs with: peeled fully-peeled sorted\n{a} refs/heads/main\n{a} refs/tags/v1\n^{b}\n")
        self.assertEqual(ref_resolve(self.repo, "HEAD"), a)
        self.assertEqual(name_resolve(self.repo, "v1"), a)
        # loose ref packed olanı ezer
        ref_create(self.repo, "refs/heads/main", b)
        self.assertEqual(ref_resolve(self.repo, "refs/heads/main"), b)
        self.assertEqual(ref_list(self.repo), {"refs/heads/main": b, "refs/tags/v1": a})

    def test_ref_list_sirali(self):
        a = commit_yaz(self.repo, "a")
        for r in ["refs/tags/v1", "refs/heads/main", "refs/heads/Z", "refs/heads/a/b"]:
            ref_create(self.repo, r, a)
        self.assertEqual(list(ref_list(self.repo)), ["refs/heads/Z", "refs/heads/a/b", "refs/heads/main", "refs/tags/v1"])
        self.assertEqual(list(ref_list(self.repo, "refs/tags")), ["refs/tags/v1"])


class IsimCozmeTest(DepoTesti):
    def kur(self):
        self.a = commit_yaz(self.repo, "a", ts=1000)
        self.b = commit_yaz(self.repo, "b", parents=[self.a], ts=2000)
        ref_create(self.repo, "refs/heads/main", self.b)
        ref_create(self.repo, "refs/heads/yan", self.a)
        ref_create(self.repo, "refs/tags/v1", self.a)
        ref_create(self.repo, "refs/remotes/origin/main", self.a)

    def test_isimler(self):
        self.kur()
        self.assertEqual(name_resolve(self.repo, "HEAD"), self.b)
        self.assertEqual(name_resolve(self.repo, "main"), self.b)
        self.assertEqual(name_resolve(self.repo, "yan"), self.a)
        self.assertEqual(name_resolve(self.repo, "v1"), self.a)
        self.assertEqual(name_resolve(self.repo, "origin/main"), self.a)
        self.assertEqual(name_resolve(self.repo, "heads/yan"), self.a)
        self.assertEqual(name_resolve(self.repo, "refs/tags/v1"), self.a)

    def test_kisa_sha(self):
        self.kur()
        self.assertEqual(name_resolve(self.repo, self.a[:7]), self.a)
        self.assertEqual(name_resolve(self.repo, self.a[:4].upper()), self.a)
        with self.assertRaises(GelError):
            name_resolve(self.repo, self.a[:3])  # 4 karakterden kısa kabul edilmez

    def test_belirsiz_kisa_sha(self):
        # Aynı 4 harfle başlayan iki obje bulana kadar blob yaz
        seen = {}
        i = 0
        while True:
            sha = object_hash(str(i).encode(), b"blob", self.repo)
            if sha[:4] in seen:
                break
            seen[sha[:4]] = sha
            i += 1
        with self.assertRaisesRegex(GelError, "birden fazla"):
            name_resolve(self.repo, sha[:4])

    def test_bulunamadi(self):
        self.kur()
        with self.assertRaisesRegex(GelError, "bulunamadı"):
            name_resolve(self.repo, "olmayan")

    def test_etiket_objesi_takip(self):
        self.kur()
        t = GelTag()
        t.kvlm[b"object"] = [self.b.encode()]
        t.kvlm[b"type"] = [b"commit"]
        t.kvlm[b"tag"] = [b"v2"]
        t.kvlm[b"tagger"] = [b"A <a@b.c> 1 +0000"]
        t.kvlm[None] = b"surum 2\n"
        tsha = object_write(t, self.repo)
        ref_create(self.repo, "refs/tags/v2", tsha)

        self.assertEqual(object_find(self.repo, "v2"), tsha)
        self.assertEqual(object_find(self.repo, "v2", fmt=b"commit"), self.b)
        self.assertEqual(object_find(self.repo, "v2", fmt=b"tree"), BOS_TREE)
        self.assertIsInstance(object_read(self.repo, tsha), GelTag)


class KomutTest(DepoTesti):
    def kur(self):
        self.a = commit_yaz(self.repo, "a", ts=1000)
        self.b = commit_yaz(self.repo, "b", parents=[self.a], ts=2000)
        ref_create(self.repo, "refs/heads/main", self.b)
        ref_create(self.repo, "refs/tags/v1", self.a)

    def test_rev_parse(self):
        self.kur()
        code, out, _ = run_gel("rev-parse", "HEAD", "v1", self.b[:6])
        self.assertEqual(code, 0)
        self.assertEqual(out, f"{self.b}\n{self.a}\n{self.b}\n")

    def test_rev_parse_tur(self):
        self.kur()
        _, out, _ = run_gel("rev-parse", "--type", "tree", "HEAD")
        self.assertEqual(out.strip(), BOS_TREE)
        _, out, _ = run_gel("rev-parse", "HEAD^{tree}")
        self.assertEqual(out.strip(), BOS_TREE)

    def test_rev_parse_hata(self):
        code, _, err = run_gel("rev-parse", "HEAD")
        self.assertEqual(code, 1)
        self.assertIn("Henüz hiç commit yok", err)

    def test_show_ref(self):
        self.kur()
        code, out, _ = run_gel("show-ref")
        self.assertEqual(out, f"{self.b} refs/heads/main\n{self.a} refs/tags/v1\n")
        _, out, _ = run_gel("show-ref", "--tags")
        self.assertEqual(out, f"{self.a} refs/tags/v1\n")

    def test_kisa_sha_her_komutta(self):
        self.kur()
        _, out, _ = run_gel("log", "--oneline", self.b[:7])
        self.assertEqual(out.splitlines()[0][:7], self.b[:7])
        code, out, _ = run_gel("cat-file", "commit", self.b[:7])
        self.assertEqual(code, 0)


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(DepoTesti):
    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="A", GIT_AUTHOR_EMAIL="a@b.c",
                   GIT_COMMITTER_NAME="A", GIT_COMMITTER_EMAIL="a@b.c")
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", "-c", "core.autocrlf=false", *args],
            capture_output=True, env=env,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8")

    def kur(self):
        self.dosya("a.txt", b"a\n")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "bir")
        self.git("tag", "hafif")                      # hafif etiket (sadece ref)
        self.git("tag", "-a", "v1.0", "-m", "sürüm")  # açıklamalı etiket (tag objesi)
        self.git("branch", "yan")
        self.dosya("a.txt", b"b\n")
        self.git("commit", "-q", "-a", "-m", "iki")

    def test_rev_parse_ayni(self):
        self.kur()
        isimler = ["HEAD", "main", "yan", "hafif", "v1.0", "v1.0^{commit}", "HEAD^{tree}", "v1.0^{tree}"]
        _, out, _ = run_gel("rev-parse", *isimler)
        self.assertEqual(out, self.git("rev-parse", *isimler))

    def test_kisa_sha_ayni(self):
        self.kur()
        kisa = self.git("rev-parse", "--short", "HEAD").strip()
        _, out, _ = run_gel("rev-parse", kisa)
        self.assertEqual(out, self.git("rev-parse", kisa))

    def test_show_ref_ayni(self):
        self.kur()
        _, out, _ = run_gel("show-ref")
        self.assertEqual(out, self.git("show-ref"))

    def test_pack_refs_sonrasi(self):
        # git gc / clone sonrası ref'ler packed-refs'e taşınır; gel yine bulmalı
        self.kur()
        self.git("pack-refs", "--all")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, GEL_DIR, "refs", "heads", "yan")))
        _, out, _ = run_gel("show-ref")
        self.assertEqual(out, self.git("show-ref"))
        _, out, _ = run_gel("rev-parse", "yan", "v1.0^{commit}")
        self.assertEqual(out, self.git("rev-parse", "yan", "v1.0^{commit}"))

    def test_gel_refini_git_okur(self):
        self.kur()
        sha = self.git("rev-parse", "HEAD").strip()
        ref_create(self.repo, "refs/heads/gelden", sha)
        self.assertIn("gelden", self.git("branch", "--list"))
        self.git("fsck", "--strict")


if __name__ == "__main__":
    unittest.main()
