"""Dal değiştirme: `gel checkout` (adım 10, Selim).

    gel checkout <dal>        dala geçer: çalışma klasörünü ve index'i o dalın son commit'ine eşitler
    gel checkout <commit>     bir commit'e geçer (detached HEAD)
    gel checkout -b <yeni>    şu anki commit'te yeni bir dal açar ve ona geçer

Kaydedilmemiş değişiklik varsa (staged ya da unstaged) checkout reddedilir. Takip edilmeyen
(untracked) dosyalara dokunulmaz; ama hedef commit aynı yola farklı bir dosya yazacaksa
o dosya kaybolmasın diye checkout yine reddedilir.

Ekip için sözleşme (Mustafa, pull):
    from gel.checkout import checkout_tree
    checkout_tree(repo, yeni_commit_sha)   # çalışma klasörünü + index'i günceller, HEAD'e dokunmaz
    ref_create(repo, "refs/heads/main", yeni_commit_sha)   # dalı ondan SONRA ilerletin
checkout_tree, temizlik kontrolünü şu anki HEAD'e göre yapar; dalı önce ilerletirseniz
"kaydedilmemiş değişiklik var" hatası alırsınız.
"""

from __future__ import annotations

import os

from gel.branches import branch_create
from gel.index import GelIndex, _entry_from_file, index_read, index_write
from gel.objects import object_find, object_read
from gel.refs import head_branch, head_detach, head_set_branch, ref_resolve
from gel.repository import GelError, GelRepository
from gel.status import repo_status
from gel.trees import MODE_COMMIT, tree_walk

HEADS = "refs/heads/"


# --- Yardımcılar -------------------------------------------------------------


def _abs(repo: GelRepository, rel: str) -> str:
    """Depo içi yolu ("src/a.py") diskteki tam yola çevirir."""
    return os.path.join(os.path.realpath(repo.worktree), *rel.split("/"))


def _read_file(path: str) -> bytes | None:
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _remove_empty_dirs(repo: GelRepository, rel: str) -> None:
    """`rel` silindikten sonra boş kalan üst klasörleri siler (depo köküne kadar)."""
    root = os.path.realpath(repo.worktree)
    parent = os.path.dirname(_abs(repo, rel))
    while parent != root and os.path.isdir(parent) and not os.listdir(parent):
        os.rmdir(parent)
        parent = os.path.dirname(parent)


def _target_files(repo: GelRepository, commit_sha: str) -> dict[str, tuple[str, str]]:
    """Commit'teki bütün dosyalar: {"src/a.py": (mode, blob_sha)}. Submodule'ler atlanır."""
    tree_sha = object_find(repo, commit_sha, fmt=b"tree")
    return {path: (mode, sha) for path, mode, sha in tree_walk(repo, tree_sha) if mode != MODE_COMMIT}


def _check_untracked_conflicts(repo: GelRepository, target: dict[str, tuple[str, str]], untracked: list[str]) -> None:
    """Hedef commit, takip edilmeyen bir dosyanın üzerine yazacaksa hata verir."""
    untracked_set = set(untracked)
    conflicts = []
    for path, (_mode, sha) in target.items():
        # 1. Aynı yolda takip edilmeyen, içeriği farklı bir dosya var
        if path in untracked_set:
            data = _read_file(_abs(repo, path))
            if data is None or object_read(repo, sha).serialize() != data:
                conflicts.append(path)
            continue
        # 2. Hedefte "a/b.txt" var ama diskte "a" adında takip edilmeyen bir DOSYA var
        parts = path.split("/")
        for i in range(1, len(parts)):
            prefix = "/".join(parts[:i])
            if prefix in untracked_set:
                conflicts.append(prefix)
                break
        # 3. Hedefte "a" dosyası var ama diskte "a/" klasöründe takip edilmeyen dosyalar var
        conflicts.extend(u for u in untracked if u.startswith(path + "/"))

    if conflicts:
        liste = "\n".join(f"  {p}" for p in sorted(set(conflicts)))
        raise GelError(
            "Takip edilmeyen şu dosyaların üzerine yazılacaktı:\n"
            f"{liste}\n"
            "Checkout yapmadan önce bu dosyaları taşıyın, silin ya da commit'leyin."
        )


# --- pull için (Mustafa): çalışma klasörünü bir commit'e eşitle ------------------------


def checkout_tree(repo: GelRepository, commit_sha: str) -> None:
    """Çalışma klasörünü ve index'i `commit_sha`'daki hâline getirir. HEAD'e dokunmaz.

    1. Kaydedilmemiş değişiklik varsa ya da takip edilmeyen bir dosya ezilecekse reddeder.
    2. Şu an takip edilen ama hedefte olmayan dosyaları siler.
    3. Hedefteki dosyaları yazar (içeriği zaten aynı olanlara dokunmaz).
    4. Index'i hedef commit'e göre baştan yazar.
    """
    status = repo_status(repo)
    if not status.is_clean:
        degisenler = sorted({p for _, p in status.staged + status.unstaged})
        liste = "\n".join(f"  {p}" for p in degisenler)
        raise GelError(
            "Kaydedilmemiş değişiklikler var:\n"
            f"{liste}\n"
            "Önce commit'leyin (gel add + gel commit) ya da değişiklikleri geri alın."
        )

    target = _target_files(repo, commit_sha)
    _check_untracked_conflicts(repo, target, status.untracked)

    current = {e.name: e for e in index_read(repo).entries if e.stage == 0}

    # 2. Hedefte olmayan, şu an takip edilen dosyaları sil
    for name in sorted(current):
        if name not in target:
            path = _abs(repo, name)
            if os.path.islink(path) or os.path.isfile(path):
                os.remove(path)
            _remove_empty_dirs(repo, name)

    # 3. Hedefteki dosyaları yaz
    for name, (mode, sha) in sorted(target.items()):
        path = _abs(repo, name)
        old = current.get(name)
        if old is not None and old.sha == sha and os.path.isfile(path):
            continue  # temizlik kontrolü geçtiği için diskteki dosya index ile aynı; dokunma
        if os.path.isdir(path):
            # Eski commit'te "a/" klasörüydü, hedefte "a" dosyası. Klasördeki dosyalar 2. adımda
            # silindi; boş klasörleri de kaldır.
            for root, dirs, files in os.walk(path, topdown=False):
                for d in dirs:
                    os.rmdir(os.path.join(root, d))
            os.rmdir(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            # Sembolik link (120000) Windows'ta düz dosya olarak yazılır: içinde hedef yol durur
            # (gerçek git de core.symlinks=false iken böyle yapar).
            f.write(object_read(repo, sha).serialize())
        if mode == "100755":
            os.chmod(path, os.stat(path).st_mode | 0o111)

    # 4. Index'i baştan yaz: her girdi diskteki dosyanın güncel bilgisi + hedefteki mod/SHA
    filemode = repo.conf.getboolean("core", "filemode", fallback=False)
    index = GelIndex()
    for name, (mode, sha) in sorted(target.items()):
        entry = _entry_from_file(repo, _abs(repo, name), name, filemode, existing_mode=mode)
        entry.mode = mode
        entry.sha = sha
        index.entries.append(entry)
    index_write(repo, index)


# --- gel checkout ------------------------------------------------------------


def checkout(repo: GelRepository, name: str) -> str:
    """`name` bir dalsa o dala, değilse o commit'e (detached HEAD) geçer.

    Kullanıcıya gösterilecek mesajı döndürür.
    """
    if name.startswith(HEADS):
        name = name[len(HEADS):]

    branch_sha = ref_resolve(repo, HEADS + name)
    if branch_sha is not None:
        if head_branch(repo) == name:
            return f"Zaten '{name}' dalındasınız."
        checkout_tree(repo, branch_sha)
        head_set_branch(repo, name)
        return f"'{name}' dalına geçildi."

    try:
        sha = object_find(repo, name, fmt=b"commit")
    except GelError:
        raise GelError(f"'{name}' adında bir dal ya da commit yok")
    checkout_tree(repo, sha)
    head_detach(repo, sha)
    return (
        f"HEAD artık {sha[:7]} commit'inde (detached HEAD).\n"
        "Burada yapacağınız commit'ler bir dala bağlı olmaz; saklamak için: gel checkout -b <yeni-dal>"
    )


def checkout_new_branch(repo: GelRepository, name: str) -> str:
    """`gel checkout -b <ad>`: şu anki commit'te yeni dal açar ve ona geçer.

    Çalışma klasörüne dokunmaz (yeni dal şu anki commit'i gösterir), bu yüzden
    kaydedilmemiş değişiklikler olduğu gibi yeni dala taşınır (git de böyle yapar).
    """
    branch_create(repo, name, "HEAD")
    head_set_branch(repo, name)
    return f"'{name}' adında yeni dal açıldı ve geçildi."
