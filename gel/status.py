"""Depo durumu (`gel status`) ve çalışma klasörü temizlik kontrolü (adım 8, Kişi 2).

WYAG bölüm 8.5: https://wyag.thb.lt/#the-status-command
Video: 04:39:10 "status"

`gel status` üç bölgeyi ikişerli karşılaştırır:
  1. HEAD (son commit'in tree'si) ↔ Index (staging)     -> staged (Changes to be committed)
  2. Index (staging)              ↔ Çalışma klasörü     -> unstaged (Changes not staged for commit)
  3. Çalışma klasörü − Index                            -> untracked (Untracked files)

Ekip için sözleşme (adım 10 checkout buna dayanıyor):
    from gel.status import is_working_tree_clean, repo_status

    if not is_working_tree_clean(repo):
        raise GelError("Kaydedilmemiş değişiklikler var...")
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field

from gel.index import GelIndexEntry, index_read, quote_path
from gel.objects import object_find, object_hash
from gel.refs import head_branch, ref_resolve
from gel.repository import GEL_DIR, GelRepository
from gel.trees import tree_to_dict
from gel.ignore import is_ignored, load_ignore_rules


@dataclass
class RepoStatus:
    """Bir gel deposunun anlık durum özeti."""

    branch: str | None  # "main" veya detached HEAD ise None
    head_sha: str | None  # Son commit SHA'sı; henüz commit yoksa None
    staged: list[tuple[str, str]] = field(default_factory=list)  # [("new file"|"modified"|"deleted", yol)]
    unstaged: list[tuple[str, str]] = field(default_factory=list)  # [("modified"|"deleted"|"new file", yol)]
    untracked: list[str] = field(default_factory=list)  # ["yeni.txt", ...]

    @property
    def is_clean(self) -> bool:
        """Staged veya unstaged herhangi bir takip edilen değişiklik yoksa True."""
        return not self.staged and not self.unstaged


def _worktree_files(repo: GelRepository) -> set[str]:
    """Çalışma klasöründeki bütün dosya yollarını (`.gel/` hariç) döndürür."""
    worktree = os.path.realpath(repo.worktree)
    gel_root = os.path.join(worktree, GEL_DIR)
    found: set[str] = set()

    for root, dirs, files in os.walk(worktree):
        dirs[:] = sorted(d for d in dirs if d != GEL_DIR and os.path.join(root, d) != gel_root)
        for fname in files:
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, worktree).replace(os.sep, "/")
            found.add(rel)

    return found


def _worktree_entry_changed(abs_path: str, entry: GelIndexEntry, filemode: bool) -> bool:
    """Diskteki dosyanın içeriği (veya modu) index'teki girdiden farklı mı?"""
    st = os.lstat(abs_path)
    if stat.S_ISLNK(st.st_mode):
        data = os.readlink(abs_path).encode("utf-8", errors="surrogateescape")
        cur_mode = "120000"
    else:
        with open(abs_path, "rb") as f:
            data = f.read()
        if filemode:
            cur_mode = "100755" if (st.st_mode & 0o111) else "100644"
        else:
            cur_mode = entry.mode if entry.mode in ("100644", "100755") else "100644"

    if cur_mode != entry.mode:
        return True

    # repo=None: diske obje yazmadan sadece bellekten blob SHA-1 hesapla
    return object_hash(data, b"blob", repo=None) != entry.sha


def repo_status(repo: GelRepository) -> RepoStatus:
    """HEAD, index ve çalışma klasörünü karşılaştırarak RepoStatus döndürür."""
    branch = head_branch(repo)
    head_sha = ref_resolve(repo, "HEAD")

    # 1. HEAD tree'si (ilk commit henüz atılmadıysa boş sözlük)
    if head_sha is not None:
        tree_sha = object_find(repo, head_sha, fmt=b"tree")
        head_files = tree_to_dict(repo, tree_sha)
    else:
        head_files = {}

    # 2. Index girdileri
    index = index_read(repo)
    idx_entries: dict[str, GelIndexEntry] = {
        e.name: e for e in index.entries if e.stage == 0 and not e.intent_to_add
    }
    intent_entries: dict[str, GelIndexEntry] = {
        e.name: e for e in index.entries if e.stage == 0 and e.intent_to_add
    }
    all_indexed = {e.name for e in index.entries}

    # 3. HEAD ↔ Index (Changes to be committed)
    staged: list[tuple[str, str]] = []
    for name in sorted(set(head_files) | set(idx_entries)):
        in_head = name in head_files
        in_idx = name in idx_entries
        if in_idx and not in_head:
            staged.append(("new file", name))
        elif in_head and not in_idx:
            staged.append(("deleted", name))
        elif idx_entries[name].sha != head_files[name]:
            staged.append(("modified", name))

    # 4. Index ↔ Çalışma klasörü (Changes not staged for commit)
    worktree = os.path.realpath(repo.worktree)
    filemode = repo.conf.getboolean("core", "filemode", fallback=False)
    unstaged: list[tuple[str, str]] = []

    for name in sorted(set(idx_entries) | set(intent_entries)):
        abs_path = os.path.join(worktree, *name.split("/"))
        exists = os.path.islink(abs_path) or os.path.isfile(abs_path)
        if name in intent_entries:
            if exists:
                unstaged.append(("new file", name))
            continue
        if not exists:
            unstaged.append(("deleted", name))
        elif _worktree_entry_changed(abs_path, idx_entries[name], filemode):
            unstaged.append(("modified", name))

    # 5. Çalışma klasörü − Index (Untracked files)
    wt_files = _worktree_files(repo)
    untracked = sorted(p for p in wt_files if p not in all_indexed)
    ignore_rules = load_ignore_rules(repo)  # .gelignore: görmezden gelinenleri listeleme (Kişi 3)
    untracked = [p for p in untracked if not is_ignored(ignore_rules, p)]

    return RepoStatus(
        branch=branch,
        head_sha=head_sha,
        staged=staged,
        unstaged=unstaged,
        untracked=untracked,
    )


def is_working_tree_clean(repo: GelRepository, include_untracked: bool = False) -> bool:
    """Çalışma klasörü temiz mi? (Adım 10 `checkout` için arayüz.)

    Varsayılan olarak staged veya unstaged (modified/deleted) değişiklik varsa False döner.
    include_untracked=True verilirse takip edilmeyen (untracked) dosya varsa da False döner.
    """
    st = repo_status(repo)
    if not st.is_clean:
        return False
    if include_untracked and st.untracked:
        return False
    return True


def _display_path(repo: GelRepository, rel_path: str, cwd: str | None, quotepath: bool) -> str:
    """Depo köküne göre yolu, komutun çağrıldığı klasöre göre görelileştirip tırnaklar."""
    if cwd is not None:
        worktree = os.path.realpath(repo.worktree)
        full = os.path.join(worktree, *rel_path.split("/"))
        shown = os.path.relpath(full, os.path.realpath(cwd)).replace(os.sep, "/")
    else:
        shown = rel_path
    return quote_path(shown, quotepath)


def format_status(
    repo: GelRepository,
    st: RepoStatus,
    *,
    quotepath: bool = True,
    cwd: str | None = None,
) -> str:
    """`gel status` komutunun okunabilir çıktısını üretir."""
    lines: list[str] = []

    if st.branch is not None:
        lines.append(f"On branch {st.branch}")
    elif st.head_sha is not None:
        lines.append(f"HEAD detached at {st.head_sha[:7]}")
    else:
        lines.append("HEAD detached")

    if st.head_sha is None:
        lines.append("")
        lines.append("No commits yet")

    if st.staged:
        lines.append("")
        lines.append("Changes to be committed:")
        for kind, path in st.staged:
            shown = _display_path(repo, path, cwd, quotepath)
            lines.append(f"\t{(kind + ':'):<12}{shown}")

    if st.unstaged:
        lines.append("")
        lines.append("Changes not staged for commit:")
        for kind, path in st.unstaged:
            shown = _display_path(repo, path, cwd, quotepath)
            lines.append(f"\t{(kind + ':'):<12}{shown}")

    if st.untracked:
        lines.append("")
        lines.append("Untracked files:")
        for path in st.untracked:
            shown = _display_path(repo, path, cwd, quotepath)
            lines.append(f"\t{shown}")

    if not st.staged and not st.unstaged and not st.untracked:
        if st.head_sha is None:
            lines.append("")
            lines.append('nothing to commit (create/copy files and use "gel add" to track)')
        else:
            lines.append("nothing to commit, working tree clean")
    elif not st.staged and st.unstaged:
        lines.append("")
        lines.append('no changes added to commit (use "gel add" to stage)')
    elif not st.staged and st.untracked:
        lines.append("")
        lines.append('nothing added to commit but untracked files present (use "gel add" to track)')

    return "\n".join(lines)


_SHORT_CODES = {
    "new file": "A",
    "modified": "M",
    "deleted": "D",
}


def format_status_short(
    repo: GelRepository,
    st: RepoStatus,
    *,
    quotepath: bool = True,
    cwd: str | None = None,
) -> str:
    """`gel status -s` / `--short` çıktısı (`git status --short -uall` biçimi)."""
    staged_map = {path: _SHORT_CODES[kind] for kind, path in st.staged}
    unstaged_map = {path: _SHORT_CODES[kind] for kind, path in st.unstaged}

    tracked_paths = sorted(set(staged_map) | set(unstaged_map), key=lambda p: p.encode("utf-8", errors="surrogateescape"))
    untracked_paths = sorted(st.untracked, key=lambda p: p.encode("utf-8", errors="surrogateescape"))

    lines: list[str] = []
    for path in tracked_paths:
        shown = _display_path(repo, path, cwd, quotepath)
        x = staged_map.get(path, " ")
        y = unstaged_map.get(path, " ")
        lines.append(f"{x}{y} {shown}")
    for path in untracked_paths:
        shown = _display_path(repo, path, cwd, quotepath)
        lines.append(f"?? {shown}")
    return "\n".join(lines)
