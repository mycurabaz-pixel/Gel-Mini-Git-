"""Dallar: `gel branch` (adım 9, Kişi 3).

Bir dal, .gel/refs/heads/ altındaki küçük bir dosyadır; içinde bir commit SHA'sı yazar:
    .gel/refs/heads/main     -> e995d8e1...
    .gel/refs/heads/deneme   -> 4b825dc6...
Dal oluşturmak = bu dosyayı yazmak, silmek = dosyayı silmek.

    gel branch                     dalları listeler, şu anki dalın başında "*"
    gel branch <ad> [başlangıç]    yeni dal (varsayılan: HEAD'in commit'i)
    gel branch -d <ad>             dalı siler (şu anki dala birleştirilmemişse reddeder)
    gel branch -D <ad>             dalı her durumda siler
"""

from __future__ import annotations

import os

from gel.commits import is_ancestor
from gel.objects import object_find
from gel.refs import head_branch, ref_create, ref_delete, ref_list, ref_resolve
from gel.repository import GelError, GelRepository, repo_path

HEADS = "refs/heads/"

# Dal adında olamayacak karakterler (git check-ref-format kurallarının sadesi)
_YASAK = set(" ~^:?*[\\")


def branch_check_name(name: str) -> None:
    """Dal adı geçersizse GelError fırlatır."""
    gecersiz = (
        not name
        or name == "HEAD"
        or name.startswith("-")
        or name.startswith("/")
        or name.endswith("/")
        or name.endswith(".")
        or name.endswith(".lock")
        or ".." in name
        or "//" in name
        or "@{" in name
        or any(c in _YASAK or ord(c) < 32 or ord(c) == 127 for c in name)
        or any(part.startswith(".") for part in name.split("/"))
    )
    if gecersiz:
        raise GelError(f"Geçersiz dal adı: '{name}'")


def branch_list(repo: GelRepository) -> list[str]:
    """Bütün dalların adları, git'in sırasıyla: ["deneme", "main"]."""
    return [ref[len(HEADS):] for ref in ref_list(repo, "refs/heads")]


def branch_create(repo: GelRepository, name: str, start: str = "HEAD") -> str:
    """`start`'ın gösterdiği commit'te yeni bir dal açar ve o commit'in SHA'sını döndürür."""
    branch_check_name(name)
    if ref_resolve(repo, HEADS + name) is not None:
        raise GelError(f"'{name}' adında bir dal zaten var")
    sha = object_find(repo, start, fmt=b"commit")  # "Henüz hiç commit yok" hatası buradan gelir
    ref_create(repo, HEADS + name, sha)
    return sha


def branch_delete(repo: GelRepository, name: str, force: bool = False) -> str:
    """Dalı siler, silinen dalın gösterdiği SHA'yı döndürür.

    force=False iken dal şu anki dala (HEAD) birleştirilmemişse reddeder:
    o dalda başka hiçbir yerde olmayan commit'ler kaybolmasın.
    """
    sha = ref_resolve(repo, HEADS + name)
    if sha is None:
        raise GelError(f"'{name}' adında bir dal yok")
    if name == head_branch(repo):
        raise GelError(f"Şu an üzerinde bulunduğunuz dal silinemez: '{name}'")

    if not force:
        head = ref_resolve(repo, "HEAD")
        if head is None or not is_ancestor(repo, sha, head):
            raise GelError(
                f"'{name}' dalında şu anki dalda olmayan commit'ler var.\n"
                f"Yine de silmek için: gel branch -D {name}"
            )

    path = repo_path(repo, *(HEADS + name).split("/"))
    if not os.path.isfile(path):
        # Dal sadece packed-refs dosyasında (gerçek git'in `gc`/`clone` sonrası). gel bunu düzenlemiyor.
        raise GelError(f"'{name}' dalı packed-refs içinde; gel bu dalı silemiyor")
    ref_delete(repo, HEADS + name)

    # "ozellik/ziplama" silinince boş kalan "ozellik" klasörünü de sil; yoksa ileride
    # "ozellik" adında dal açılamaz (aynı adda klasör var).
    heads_dir = repo_path(repo, "refs", "heads")
    parent = os.path.dirname(path)
    while parent != heads_dir and not os.listdir(parent):
        os.rmdir(parent)
        parent = os.path.dirname(parent)

    return sha
