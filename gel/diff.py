"""Staged diff yardımcısı (Kişi 2 — ML modülü ve diğer katmanlar için).

HEAD (son commit) ile Index (staging alanı) arasındaki dosya değişikliklerini ve
birleşik (unified) metin farkını sadece Python standart kütüphanesi (`difflib`)
kullanarak üretir.

Ekip / ML modülü için sözleşme:
    from gel.diff import staged_diff

    sd = staged_diff(repo)
    sd.diff_text          # `git diff --cached` biçiminde birleşik diff metni
    sd.files              # FileDiff listesi (yol, durum, eklenen/silinen satır)
    sd.most_changed_file  # En çok satır değişen dosya yolu
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from gel.index import index_read
from gel.objects import object_find, object_read
from gel.refs import ref_resolve
from gel.repository import GelRepository
from gel.trees import tree_to_dict


def _is_binary(data: bytes) -> bool:
    """Git'in ikili dosya sezgisi: ilk 8 KB içinde NUL baytı varsa ikili kabul et."""
    return b"\x00" in data[:8000]


@dataclass
class FileDiff:
    """Tek bir dosyanın HEAD ↔ Index farkı."""

    path: str
    status: str  # "added" | "modified" | "deleted"
    added: int
    deleted: int
    diff_text: str
    is_binary: bool = False

    @property
    def changes(self) -> int:
        return self.added + self.deleted


@dataclass
class StagedDiff:
    """Hazırlık alanındaki (staged) tüm değişikliklerin özeti."""

    files: list[FileDiff] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.files

    @property
    def added_lines(self) -> int:
        return sum(f.added for f in self.files)

    @property
    def deleted_lines(self) -> int:
        return sum(f.deleted for f in self.files)

    @property
    def file_paths(self) -> list[str]:
        return [f.path for f in self.files]

    @property
    def diff_text(self) -> str:
        return "\n".join(f.diff_text for f in self.files if f.diff_text)

    @property
    def most_changed_file(self) -> str | None:
        if not self.files:
            return None
        best = max(self.files, key=lambda f: (f.changes, -len(f.path), f.path))
        return best.path


def _file_diff(path: str, status: str, old_data: bytes, new_data: bytes) -> FileDiff:
    header = [f"diff --git a/{path} b/{path}"]
    if status == "added":
        header.append("new file mode 100644")
    elif status == "deleted":
        header.append("deleted file mode 100644")

    if _is_binary(old_data) or _is_binary(new_data):
        header.append(f"Binary files a/{path} and b/{path} differ")
        return FileDiff(path=path, status=status, added=0, deleted=0, diff_text="\n".join(header), is_binary=True)

    old_lines = old_data.decode("utf-8", errors="replace").splitlines() if old_data else []
    new_lines = new_data.decode("utf-8", errors="replace").splitlines() if new_data else []

    fromfile = "/dev/null" if status == "added" else f"a/{path}"
    tofile = "/dev/null" if status == "deleted" else f"b/{path}"
    udiff = list(difflib.unified_diff(old_lines, new_lines, fromfile=fromfile, tofile=tofile, lineterm=""))

    added = sum(1 for line in udiff if line.startswith("+") and not line.startswith("+++"))
    deleted = sum(1 for line in udiff if line.startswith("-") and not line.startswith("---"))

    text = "\n".join(header + udiff)
    return FileDiff(path=path, status=status, added=added, deleted=deleted, diff_text=text, is_binary=False)


def staged_diff(repo: GelRepository) -> StagedDiff:
    """HEAD ile Index arasındaki değişiklikler için StagedDiff üretir."""
    head_sha = ref_resolve(repo, "HEAD")
    if head_sha is not None:
        tree_sha = object_find(repo, head_sha, fmt=b"tree")
        head_files = tree_to_dict(repo, tree_sha)
    else:
        head_files = {}

    index = index_read(repo)
    idx_files = {e.name: e.sha for e in index.entries if e.stage == 0 and not e.intent_to_add}

    diffs: list[FileDiff] = []
    for path in sorted(set(head_files) | set(idx_files)):
        old_sha = head_files.get(path)
        new_sha = idx_files.get(path)
        if old_sha == new_sha:
            continue

        if old_sha is None:
            status = "added"
            old_data = b""
            new_data = object_read(repo, new_sha).serialize()
        elif new_sha is None:
            status = "deleted"
            old_data = object_read(repo, old_sha).serialize()
            new_data = b""
        else:
            status = "modified"
            old_data = object_read(repo, old_sha).serialize()
            new_data = object_read(repo, new_sha).serialize()

        diffs.append(_file_diff(path, status, old_data, new_data))

    return StagedDiff(files=diffs)
