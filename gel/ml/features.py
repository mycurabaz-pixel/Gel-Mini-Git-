"""Diff metninden öznitelik (feature) çıkarma yardımcıları.

Sadece Python standart kütüphanesi kullanır; bu sayede `gel/ml` paketi dış
bağımlılık olmadan da güvenle yüklenebilir ve eğitim/tahmin birebir aynı
öznitelik fonksiyonlarını paylaşır.
"""

from __future__ import annotations

import math
import os
import re

LABELS = ("feat", "fix", "docs", "test", "refactor", "chore")

_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_TEST_PART_RE = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e)(/|$)|(\.|_)(test|spec)\.|^test_|\btest_", re.I)
_DOCS_EXTS = {".md", ".rst", ".adoc", ".txt"}
_DOCS_PART_RE = re.compile(r"(^|/)(docs?|documentation|guides?|readme|changelog|license|contributing)", re.I)
_CHORE_EXTS = {".json", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".lock", ".editorconfig", ".npmrc", ".nvmrc"}
_CHORE_FILES = {
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "makefile",
    "dockerfile",
    ".gitignore",
    ".gitattributes",
    ".eslintrc",
    ".prettierrc",
    "tsconfig.json",
    "cargo.toml",
}
_CHORE_DIR_RE = re.compile(r"(^|/)(\.github|\.gitlab|\.circleci|scripts|ci|build|config|tools)(/|$)", re.I)


def parse_diff_signals(diff_text: str) -> dict:
    """Birleşik git diff metninden dosya yolları, satır sayıları ve yapısal sinyalleri çıkarır."""
    paths: list[str] = []
    new_files = 0
    deleted_files = 0
    added = 0
    deleted = 0
    code_lines: list[str] = []

    for line in diff_text.splitlines():
        m = _DIFF_HEADER_RE.match(line)
        if m:
            paths.append(m.group(2))
            continue
        if line.startswith("new file mode"):
            new_files += 1
            continue
        if line.startswith("deleted file mode"):
            deleted_files += 1
            continue
        if line.startswith("+++ ") or line.startswith("--- ") or line.startswith("@@"):
            continue
        if line.startswith("+"):
            added += 1
            if len(code_lines) < 300:
                code_lines.append("ADD " + line[1:200])
        elif line.startswith("-"):
            deleted += 1
            if len(code_lines) < 300:
                code_lines.append("DEL " + line[1:200])

    return {
        "paths": paths,
        "new_files": new_files,
        "deleted_files": deleted_files,
        "added": added,
        "deleted": deleted,
        "code_lines": code_lines,
    }


def _is_test_path(path: str) -> bool:
    return bool(_TEST_PART_RE.search(path))


def _is_docs_path(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext in _DOCS_EXTS or bool(_DOCS_PART_RE.search(path))


def _is_chore_path(path: str) -> bool:
    base = os.path.basename(path).lower()
    ext = os.path.splitext(path)[1].lower()
    return base in _CHORE_FILES or ext in _CHORE_EXTS or bool(_CHORE_DIR_RE.search(path))


def extract_path_tokens(diff_text: str) -> str:
    """Dosya yolları, klasör adları ve uzantılardan TF-IDF için zengin metin üretir."""
    sig = parse_diff_signals(diff_text)
    tokens: list[str] = []
    for p in sig["paths"]:
        low = p.lower()
        parts = [part for part in re.split(r"[/._\-]+", low) if part]
        tokens.extend(parts)
        ext = os.path.splitext(low)[1].lstrip(".")
        if ext:
            tokens.append(f"ext_{ext}")
        if _is_test_path(p):
            tokens.append("kind_test")
        if _is_docs_path(p):
            tokens.append("kind_docs")
        if _is_chore_path(p):
            tokens.append("kind_chore")
    if sig["new_files"] > 0:
        tokens.append("has_new_file")
    if sig["deleted_files"] > 0:
        tokens.append("has_deleted_file")
    return " ".join(tokens)


def extract_diff_body(diff_text: str) -> str:
    """Eklenen ve silinen satırlardan TF-IDF için metin çıkarır."""
    sig = parse_diff_signals(diff_text)
    return "\n".join(sig["code_lines"])


def extract_numeric_row(diff_text: str) -> list[float]:
    """Bir diff için 10 adet negatif olmayan sayısal öznitelik üretir.

    Negatif olmaması hem Logistic Regression/LinearSVC hem de Naive Bayes'in
    aynı öznitelik birleşimini kullanabilmesini sağlar.
    """
    sig = parse_diff_signals(diff_text)
    paths = sig["paths"]
    n_files = len(paths)
    denom = max(n_files, 1)

    added = sig["added"]
    deleted = sig["deleted"]
    total_lines = added + deleted

    test_count = sum(1 for p in paths if _is_test_path(p))
    docs_count = sum(1 for p in paths if _is_docs_path(p))
    chore_count = sum(1 for p in paths if _is_chore_path(p))

    return [
        math.log1p(added),
        math.log1p(deleted),
        added / (total_lines + 1.0),
        math.log1p(n_files),
        sig["new_files"] / denom,
        sig["deleted_files"] / denom,
        test_count / denom,
        docs_count / denom,
        chore_count / denom,
        1.0 if (1 <= total_lines <= 20 and n_files <= 2) else 0.0,
    ]


# sklearn FunctionTransformer için üst düzey (pickle edilebilir) toplu fonksiyonlar


def batch_path_tokens(diffs: list[str]) -> list[str]:
    return [extract_path_tokens(d) for d in diffs]


def batch_diff_body(diffs: list[str]) -> list[str]:
    return [extract_diff_body(d) for d in diffs]


def batch_numeric_features(diffs: list[str]) -> list[list[float]]:
    return [extract_numeric_row(d) for d in diffs]
