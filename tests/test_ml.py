"""Staged diff ve ML modülü (`gel commit --suggest`) testleri (Kişi 2).

Çalıştırma (proje kökünden):  python3 -m unittest tests.test_ml -v
"""

import builtins
import importlib.util
import json
import os
import sys
import unittest
from unittest.mock import patch

from gel.diff import staged_diff
from gel.ml.features import extract_numeric_row, extract_path_tokens, parse_diff_signals
from gel.ml.suggest import DEFAULT_MODEL_PATH, suggest_commit
from gel.ml.train import DEFAULT_METRICS_PATH
from gel.refs import ref_resolve
from gel.repository import repo_config_write
from tests.test_objects import DepoTesti, run_gel

HAS_ML = (
    importlib.util.find_spec("sklearn") is not None
    and importlib.util.find_spec("joblib") is not None
)


class MLDepoTesti(DepoTesti):
    def setUp(self):
        super().setUp()
        self.repo.conf["user"] = {"name": "Test Kişi", "email": "test@ornek.com"}
        repo_config_write(self.repo)


class StagedDiffTest(MLDepoTesti):
    def test_bos_ve_temiz_depo(self):
        self.assertTrue(staged_diff(self.repo).is_empty)
        self.dosya("a.txt", b"merhaba\n")
        run_gel("add", "a.txt")
        run_gel("commit", "-m", "ilk")
        self.assertTrue(staged_diff(self.repo).is_empty)

    def test_ekleme_degistirme_silme(self):
        self.dosya("a.py", b"x = 1\n")
        self.dosya("sil.txt", b"eski\n")
        run_gel("add", ".")
        run_gel("commit", "-m", "ilk")

        self.dosya("a.py", b"x = 1\ny = 2\nz = 3\n")
        os.remove("sil.txt")
        self.dosya("yeni.md", b"# Baslik\n")
        run_gel("add", ".")

        sd = staged_diff(self.repo)
        self.assertEqual([(f.path, f.status) for f in sd.files], [
            ("a.py", "modified"),
            ("sil.txt", "deleted"),
            ("yeni.md", "added"),
        ])
        self.assertEqual(sd.added_lines, 3)
        self.assertEqual(sd.deleted_lines, 1)
        self.assertEqual(sd.most_changed_file, "a.py")
        self.assertIn("diff --git a/a.py b/a.py", sd.diff_text)
        self.assertIn("+y = 2", sd.diff_text)
        self.assertIn("-eski", sd.diff_text)

    def test_ikili_dosya(self):
        self.dosya("resim.bin", b"\x89PNG\r\n\x1a\n\x00\x00\x01")
        run_gel("add", "resim.bin")
        sd = staged_diff(self.repo)
        self.assertEqual(len(sd.files), 1)
        self.assertTrue(sd.files[0].is_binary)
        self.assertIn("Binary files", sd.diff_text)


class FeaturesTest(unittest.TestCase):
    def test_oznitelik_cikarimi(self):
        docs_diff = "diff --git a/docs/guide.md b/docs/guide.md\n+++ b/docs/guide.md\n+# Yeni rehber\n+Detaylar\n"
        sig = parse_diff_signals(docs_diff)
        self.assertEqual(sig["paths"], ["docs/guide.md"])
        self.assertEqual(sig["added"], 2)
        self.assertIn("kind_docs", extract_path_tokens(docs_diff))
        row = extract_numeric_row(docs_diff)
        self.assertEqual(len(row), 10)
        self.assertTrue(all(v >= 0.0 for v in row))
        self.assertEqual(row[7], 1.0)  # docs_file_ratio

        test_diff = "diff --git a/tests/test_add.py b/tests/test_add.py\nnew file mode 100644\n+def test_ok(): pass\n"
        self.assertEqual(extract_numeric_row(test_diff)[6], 1.0)  # test_file_ratio


class DependencySafetyTest(MLDepoTesti):
    """scikit-learn kurulu değilse `--suggest` nazik hata vermeli, çekirdek etkilenmemeli."""

    def test_sklearn_yoksa_nazik_hata_ve_cekirdek_calisir(self):
        self.dosya("a.txt", b"merhaba\n")
        self.assertEqual(run_gel("add", "a.txt")[0], 0)

        with patch.dict(sys.modules, {"sklearn": None, "joblib": None}):
            code, _, err = run_gel("commit", "--suggest")
            self.assertEqual(code, 1)
            self.assertIn("ML paketleri kurulu değil", err)

            # Çekirdek komutlar etkilenmeden çalışmaya devam etmeli
            self.assertEqual(run_gel("status")[0], 0)
            self.assertEqual(run_gel("commit", "-m", "cekirdek commit")[0], 0)
            self.assertEqual(run_gel("log", "--oneline")[0], 0)


@unittest.skipUnless(HAS_ML and os.path.isfile(DEFAULT_MODEL_PATH), "ML paketleri veya model.joblib yok")
class CommitSuggestTest(MLDepoTesti):
    def test_bos_staging_hata(self):
        code, _, err = run_gel("commit", "--suggest")
        self.assertEqual(code, 1)
        self.assertIn("değişiklik yok", err)

    def test_docs_ve_test_tahmini(self):
        os.makedirs("docs", exist_ok=True)
        self.dosya("docs/guide.md", "# Guide\n\nInstallation and usage documentation.\n".encode("utf-8"))
        run_gel("add", "docs/guide.md")
        s_docs = suggest_commit(self.repo)
        self.assertIsInstance(s_docs.commit_type, str)
        self.assertEqual(s_docs.commit_type, "docs")
        self.assertTrue(s_docs.message.startswith("docs: docs/guide.md"))

        run_gel("commit", "-m", "docs: readme")
        os.makedirs("tests", exist_ok=True)
        self.dosya("tests/test_example.py", b"import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self): assert True\n")
        run_gel("add", "tests/test_example.py")
        s_test = suggest_commit(self.repo)
        self.assertEqual(s_test.commit_type, "test")

    def test_suggest_onay_duzenle_iptal(self):
        self.dosya("README.md", b"# Gel\nDokumantasyon eklendi.\n")
        run_gel("add", "README.md")

        # 1) 'q' ile iptal -> commit atılmamalı
        with patch.object(builtins, "input", return_value="q"):
            code, out, _ = run_gel("commit", "--suggest")
        self.assertEqual(code, 1)
        self.assertIn("iptal", out)
        self.assertIsNone(ref_resolve(self.repo, "HEAD"))

        # 2) Boş Enter ile öneriyi onayla -> önerilen mesajla commit atılmalı
        with patch.object(builtins, "input", return_value=""):
            code, out, err = run_gel("commit", "--suggest")
        self.assertEqual(code, 0, err)
        self.assertIn("Önerilen mesaj:", out)
        self.assertIsNotNone(ref_resolve(self.repo, "HEAD"))

        # 3) Özel mesaj yazarak düzenle
        self.dosya("README.md", b"# Gel\nYeni aciklama.\n")
        run_gel("add", "README.md")
        with patch.object(builtins, "input", return_value="docs: özel düzenlenmiş mesaj"):
            code, out, err = run_gel("commit", "--suggest")
        self.assertEqual(code, 0, err)
        self.assertIn("docs: özel düzenlenmiş mesaj", out)

    def test_metrikler_taban_cizgiyi_gecer(self):
        self.assertTrue(os.path.isfile(DEFAULT_METRICS_PATH))
        with open(DEFAULT_METRICS_PATH, encoding="utf-8") as f:
            metrics = json.load(f)
        self.assertGreaterEqual(metrics["dataset"]["total_samples"], 3000)
        base = metrics["models"]["baseline_most_frequent"]
        lr = metrics["models"]["logistic_regression"]
        self.assertGreater(lr["accuracy"], base["accuracy"])
        self.assertGreater(lr["macro_f1"], base["macro_f1"])


if __name__ == "__main__":
    unittest.main()
