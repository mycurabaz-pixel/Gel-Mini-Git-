"""Dosyayı takipten çıkarma: `gel rm` (opsiyonel, Kişi 3).

    gel rm <dosya>...          dosyayı index'ten çıkarır VE diskten siler
    gel rm --cached <dosya>    sadece index'ten çıkarır, dosya diskte kalır (takip edilmeyen olur)
    gel rm -r <klasör>         klasördeki bütün takip edilen dosyalar
    gel rm -f <dosya>          kaydedilmemiş değişiklik olsa bile sil

Değişiklik bir sonraki `gel commit` ile kalıcı olur. Kaydedilmemiş iş kaybolmasın diye
git'in kurallarıyla reddeder:
  - normalde: index'teki hâli son commit'ten farklıysa ya da diskteki hâli index'ten farklıysa
  - --cached ile: ikisi birden farklıysa (o zaman hiçbir yerde kopyası kalmaz)
"""

from __future__ import annotations

import os

from gel.index import index_read, index_write
from gel.objects import object_find, object_hash
from gel.refs import ref_resolve
from gel.repository import GEL_DIR, GelError, GelRepository
from gel.trees import tree_to_dict


def _head_files(repo: GelRepository) -> dict[str, str]:
    head = ref_resolve(repo, "HEAD")
    if head is None:
        return {}
    return tree_to_dict(repo, object_find(repo, head, fmt=b"tree"))


def _disk_differs(path: str, index_sha: str) -> bool:
    """Diskteki dosya index'teki hâlinden farklı mı? (Dosya yoksa farklı sayılmaz: zaten silinmiş.)"""
    if not os.path.isfile(path):
        return False
    with open(path, "rb") as f:
        return object_hash(f.read(), b"blob") != index_sha


def rm(repo: GelRepository, paths: list[str], cached: bool = False, force: bool = False,
       recursive: bool = False) -> list[str]:
    """Dosyaları index'ten (ve --cached değilse diskten) çıkarır. Çıkarılan yolları döndürür."""
    if not paths:
        raise GelError("Silinecek en az bir dosya belirtin")

    worktree = os.path.realpath(repo.worktree)
    cwd = os.path.realpath(".")
    index = index_read(repo)
    tracked = {e.name: e for e in index.entries if e.stage == 0}

    # 1. Verilen yolları takip edilen dosyalara çevir
    targets: set[str] = set()
    for raw in paths:
        abs_p = os.path.normpath(os.path.join(cwd, raw))
        if abs_p != worktree and not abs_p.startswith(worktree + os.sep):
            raise GelError(f"'{raw}' depo klasörünün dışında")
        rel = "" if abs_p == worktree else os.path.relpath(abs_p, worktree).replace(os.sep, "/")
        if rel == GEL_DIR or rel.startswith(GEL_DIR + "/"):
            raise GelError(f"'{GEL_DIR}' klasörü silinemez")

        if rel in tracked:
            targets.add(rel)
            continue
        prefix = "" if rel == "" else rel + "/"
        under = [n for n in tracked if n.startswith(prefix)]
        if not under:
            raise GelError(f"'{raw}' takip edilen hiçbir dosyayla eşleşmedi")
        if not recursive:
            raise GelError(f"'{raw}' bir klasör; içindekileri silmek için: gel rm -r {raw}")
        targets.update(under)

    # 2. Güvenlik kontrolü: kaydedilmemiş iş kaybolmasın
    if not force:
        head = _head_files(repo)
        problems = []
        for name in sorted(targets):
            staged = tracked[name].sha != head.get(name)
            modified = _disk_differs(os.path.join(worktree, *name.split("/")), tracked[name].sha)
            if cached and staged and modified:
                problems.append(f"  {name} (hem index'te hem diskte kaydedilmemiş değişiklik var)")
            elif not cached and staged:
                problems.append(f"  {name} (index'te commit'lenmemiş değişiklik var)")
            elif not cached and modified:
                problems.append(f"  {name} (diskte kaydedilmemiş değişiklik var)")
        if problems:
            raise GelError(
                "Şu dosyalar silinmedi:\n" + "\n".join(problems) + "\n"
                "Yine de silmek için -f kullanın" + ("" if cached else " (ya da dosyayı diskte tutmak için --cached)")
            )

    # 3. Index'ten çıkar
    index.entries = [e for e in index.entries if e.name not in targets]
    index_write(repo, index)

    # 4. Diskten sil (--cached değilse) ve boş kalan klasörleri kaldır
    if not cached:
        for name in sorted(targets):
            path = os.path.join(worktree, *name.split("/"))
            if os.path.islink(path) or os.path.isfile(path):
                os.remove(path)
            parent = os.path.dirname(path)
            while parent != worktree and os.path.isdir(parent) and not os.listdir(parent):
                os.rmdir(parent)
                parent = os.path.dirname(parent)

    return sorted(targets)
