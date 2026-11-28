"""Adım 3 testleri: kvlm, GelCommit, HEAD çözme, gel log.

Çalıştırma (proje kökünden):  py -m unittest -v   (Linux/macOS: python3 -m unittest -v)
"""

import os
import shutil
import subprocess
import unittest
import zlib

from gel.commits import GelCommit, format_git_date, kvlm_parse, kvlm_serialize, log_walk
from gel.objects import object_find, object_path, object_read, object_write
from gel.refs import head_branch, ref_resolve
from gel.repository import GEL_DIR, GelError, repo_file
from tests.test_objects import DepoTesti, run_gel

BOS_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # boş tree, her git deposunda aynı

# İmzalı (gpgsig), çok satırlı bir commit: devam satırları başında boşlukla gelir.
IMZALI = (
    b"tree " + BOS_TREE.encode() + b"\n"
    b"parent 454a19fcd7656c0fc5007b047e7a13cf8bf3f3a8\n"
    b"author Ay\xc5\x9fe <x@y.z> 1767592984 +0300\n"
    b"committer Ay\xc5\x9fe <x@y.z> 1767592984 +0300\n"
    b"gpgsig -----BEGIN SSH SIGNATURE-----\n"
    b" U1NIU0lHAAAAAQAAADMAAAALc3No\n"
    b" \n"
    b" -----END SSH SIGNATURE-----\n"
    b"\n"
    b"ba\xc5\x9fl\xc4\xb1k\n\ng\xc3\xb6vde\n"
)


def commit_yaz(repo, mesaj, parents=(), ts=1767592984, tz="+0300", kim=b"Ali Veli <a@b.c>"):
    """Test için elle commit objesi yazar (adım 7'deki `gel commit` gelene kadar)."""
    # Boş tree'yi de yaz ki git fsck "eksik obje" demesin (GelTree adım 4'te gelecek).
    yol = object_path(repo, BOS_TREE, mkdir=True)
    if not os.path.exists(yol):
        with open(yol, "wb") as f:
            f.write(zlib.compress(b"tree 0\x00"))

    c = GelCommit()
    c.kvlm[b"tree"] = [BOS_TREE.encode()]
    if parents:
        c.kvlm[b"parent"] = [p.encode() for p in parents]
    imza = kim + f" {ts} {tz}".encode()
    c.kvlm[b"author"] = [imza]
    c.kvlm[b"committer"] = [imza]
    c.kvlm[None] = mesaj.encode() + b"\n"
    return object_write(c, repo)


def dal_yaz(repo, dal, sha):
    with open(repo_file(repo, "refs", "heads", dal, mkdir=True), "w") as f:
        f.write(sha + "\n")


class KvlmTest(unittest.TestCase):
    def test_ayristir(self):
        k = kvlm_parse(IMZALI)
        self.assertEqual(k[b"tree"], [BOS_TREE.encode()])
        self.assertEqual(k[b"author"], ["Ayşe <x@y.z> 1767592984 +0300".encode()])
        # Devam satırlarındaki baştaki boşluk atılmış olmalı
        self.assertEqual(
            k[b"gpgsig"], [b"-----BEGIN SSH SIGNATURE-----\nU1NIU0lHAAAAAQAAADMAAAALc3No\n\n-----END SSH SIGNATURE-----"]
        )
        self.assertEqual(k[None], "başlık\n\ngövde\n".encode())

    def test_geri_yazinca_ayni_bayt(self):
        # Aynı bayt = aynı SHA. Bu bozulursa git ile uyum biter.
        self.assertEqual(kvlm_serialize(kvlm_parse(IMZALI)), IMZALI)

    def test_birden_fazla_parent(self):
        raw = b"tree t\nparent a\nparent b\nauthor x 1 +0000\ncommitter x 1 +0000\n\nmerge\n"
        k = kvlm_parse(raw)
        self.assertEqual(k[b"parent"], [b"a", b"b"])
        self.assertEqual(kvlm_serialize(k), raw)

    def test_bozuk(self):
        with self.assertRaises(GelError):
            kvlm_parse(b"tree abc")

    def test_tarih_bicimi(self):
        self.assertEqual(format_git_date(1767592984, "+0300"), "Mon Jan 5 09:03:04 2026 +0300")
        self.assertEqual(format_git_date(1767592984, "-0530"), "Mon Jan 5 00:33:04 2026 -0530")


class CommitVeRefTest(DepoTesti):
    def test_commit_objesi(self):
        sha = commit_yaz(self.repo, "ilk")
        c = object_read(self.repo, sha)
        self.assertIsInstance(c, GelCommit)
        self.assertEqual(c.tree, BOS_TREE)
        self.assertEqual(c.parents, [])
        self.assertEqual(c.message, "ilk\n")

    def test_cat_file_commit(self):
        sha = commit_yaz(self.repo, "ilk")
        code, out, _ = run_gel("cat-file", "commit", sha)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith(f"tree {BOS_TREE}\n"))

    def test_head_cozme(self):
        self.assertEqual(head_branch(self.repo), "main")
        self.assertIsNone(ref_resolve(self.repo, "HEAD"))  # henüz commit yok
        sha = commit_yaz(self.repo, "ilk")
        dal_yaz(self.repo, "main", sha)
        self.assertEqual(ref_resolve(self.repo, "HEAD"), sha)
        self.assertEqual(object_find(self.repo, "HEAD"), sha)
        self.assertEqual(object_find(self.repo, "main"), sha)
        self.assertEqual(object_find(self.repo, "refs/heads/main"), sha)
        with self.assertRaises(GelError):
            object_find(self.repo, "olmayan-dal")


class LogTest(DepoTesti):
    def test_bos_depo(self):
        code, _, err = run_gel("log")
        self.assertEqual(code, 1)
        self.assertIn("Henüz hiç commit yok", err)

    def test_dogrusal_gecmis(self):
        a = commit_yaz(self.repo, "birinci", ts=1000)
        b = commit_yaz(self.repo, "ikinci", parents=[a], ts=2000)
        c = commit_yaz(self.repo, "üçüncü", parents=[b], ts=3000)
        dal_yaz(self.repo, "main", c)

        self.assertEqual([s for s, _ in log_walk(self.repo, c)], [c, b, a])

        code, out, _ = run_gel("log", "--oneline")
        self.assertEqual(code, 0)
        self.assertEqual(out, f"{c[:7]} üçüncü\n{b[:7]} ikinci\n{a[:7]} birinci\n")

    def test_belirli_committen_baslar(self):
        a = commit_yaz(self.repo, "birinci", ts=1000)
        b = commit_yaz(self.repo, "ikinci", parents=[a], ts=2000)
        dal_yaz(self.repo, "main", b)
        code, out, _ = run_gel("log", "--oneline", a)
        self.assertEqual(out, f"{a[:7]} birinci\n")

    def test_merge_her_commit_bir_kez(self):
        kok = commit_yaz(self.repo, "kök", ts=1000)
        x = commit_yaz(self.repo, "x", parents=[kok], ts=2000)
        y = commit_yaz(self.repo, "y", parents=[kok], ts=3000)
        m = commit_yaz(self.repo, "merge", parents=[x, y], ts=4000)
        self.assertEqual([s for s, _ in log_walk(self.repo, m)], [m, y, x, kok])

        dal_yaz(self.repo, "main", m)
        _, out, _ = run_gel("log")
        self.assertIn(f"Merge: {x[:7]} {y[:7]}\n", out)

    def test_commit_olmayan_obje(self):
        from gel.objects import object_hash

        blob = object_hash(b"x", b"blob", self.repo)
        code, _, err = run_gel("log", blob)
        self.assertEqual(code, 1)
        self.assertIn("commit değil", err)


@unittest.skipIf(shutil.which("git") is None, "git kurulu değil")
class GitUyumuTest(DepoTesti):
    """Asıl kontrol: gerçek git ile kurulmuş geçmişi `gel log` aynen listeliyor mu?"""

    def git(self, *args, tarih="2026-01-05T09:03:04+0300"):
        env = dict(
            os.environ,
            GIT_AUTHOR_NAME="Ayşe Yılmaz",
            GIT_AUTHOR_EMAIL="ayse@ornek.com",
            GIT_COMMITTER_NAME="Ayşe Yılmaz",
            GIT_COMMITTER_EMAIL="ayse@ornek.com",
            GIT_AUTHOR_DATE=tarih,
            GIT_COMMITTER_DATE=tarih,
        )
        r = subprocess.run(
            ["git", "--git-dir", os.path.join(self.tmp, GEL_DIR), "--work-tree", self.tmp,
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", "log.showSignature=false",
             "-c", "i18n.logOutputEncoding=utf-8", *args],
            capture_output=True,
            env=env,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout.decode("utf-8")

    def gecmis_kur(self):
        self.dosya("a.txt", b"merhaba\n")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "ilk commit")
        self.dosya("a.txt", b"merhaba d\xc3\xbcnya\n")
        self.git("commit", "-q", "-a", "-m", "başlık\n\ngövde satırı\n\n  girintili", tarih="2026-01-06T10:00:00-0500")
        self.git("checkout", "-q", "-b", "yan")
        self.dosya("b.txt", b"yan dal\n")
        self.git("add", "b.txt")
        self.git("commit", "-q", "-m", "yan daldaki iş", tarih="2026-01-07T10:00:00+0000")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "yan dalı birleştir", "yan", tarih="2026-01-08T10:00:00+0000")

    def test_log_ayni(self):
        self.gecmis_kur()
        _, out, _ = run_gel("log")
        self.assertEqual(out, self.git("log"))

    def test_log_oneline_ayni(self):
        self.gecmis_kur()
        _, out, _ = run_gel("log", "--oneline")
        self.assertEqual(out, self.git("log", "--oneline"))

    def test_dal_adi_ile(self):
        self.gecmis_kur()
        _, out, _ = run_gel("log", "yan")
        self.assertEqual(out, self.git("log", "yan"))

    def test_git_commitini_bayt_bayt_geri_yazar(self):
        self.gecmis_kur()
        for sha in self.git("rev-list", "--all").split():
            c = object_read(self.repo, sha)
            self.assertEqual(object_write(c), sha)

    def test_gel_commitini_git_okur(self):
        a = commit_yaz(self.repo, "gel yazdı")
        dal_yaz(self.repo, "main", a)
        self.assertIn("gel yazdı", self.git("log"))
        self.git("fsck", "--strict")


if __name__ == "__main__":
    unittest.main()
