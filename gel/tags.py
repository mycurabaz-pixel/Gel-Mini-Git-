"""Etiketler: `gel tag` (opsiyonel, Kişi 3).

Etiket, bir commit'e verilen kalıcı isimdir (ör. "v1.0"). Dalın aksine ilerlemez.

    gel tag                              etiketleri listeler
    gel tag <ad> [commit]                hafif etiket: .gel/refs/tags/<ad> dosyasına commit SHA'sı yazılır
    gel tag -a <ad> -m <mesaj> [commit]  açıklamalı etiket: ayrıca bir tag objesi (kim, ne zaman, mesaj)
    gel tag -d <ad>                      etiketi siler

Açıklamalı etiket objesi (GelTag, commits.py) commit ile aynı biçimdedir:
    object <commit sha>
    type commit
    tag v1.0
    tagger Ad <e@posta> 1767592984 +0300

    mesaj
"""

from __future__ import annotations

import os

from gel.branches import branch_check_name
from gel.commits import GelTag, make_signature, read_user_identity
from gel.objects import object_find, object_write
from gel.refs import ref_create, ref_delete, ref_list, ref_resolve
from gel.repository import GelError, GelRepository, repo_path

TAGS = "refs/tags/"


def tag_list(repo: GelRepository) -> list[str]:
    """Etiket adları, git'in sırasıyla."""
    return [ref[len(TAGS):] for ref in ref_list(repo, "refs/tags")]


def tag_create(repo: GelRepository, name: str, target: str = "HEAD", message: str | None = None) -> str:
    """Etiket oluşturur. message verilirse açıklamalı etiket (tag objesi) yazılır.

    Ref'e yazılan SHA'yı döndürür (hafif etikette commit'in, açıklamalıda tag objesinin).
    """
    try:
        branch_check_name(name)  # etiket adı kuralları dal adıyla aynı
    except GelError:
        raise GelError(f"Geçersiz etiket adı: '{name}'")
    if ref_resolve(repo, TAGS + name) is not None:
        raise GelError(f"'{name}' adında bir etiket zaten var")

    commit_sha = object_find(repo, target, fmt=b"commit")

    if message is None:
        sha = commit_sha
    else:
        if not message.strip():
            raise GelError("Etiket mesajı boş olamaz")
        if not message.endswith("\n"):
            message += "\n"
        name_, email = read_user_identity(repo)
        tag = GelTag()
        tag.kvlm[b"object"] = [commit_sha.encode("ascii")]
        tag.kvlm[b"type"] = [b"commit"]
        tag.kvlm[b"tag"] = [name.encode("utf-8")]
        tag.kvlm[b"tagger"] = [make_signature(name_, email)]
        tag.kvlm[None] = message.encode("utf-8")
        sha = object_write(tag, repo)

    ref_create(repo, TAGS + name, sha)
    return sha


def tag_delete(repo: GelRepository, name: str) -> str:
    """Etiketi siler, gösterdiği SHA'yı döndürür. Tag objesi depoda kalır (git de silmez)."""
    sha = ref_resolve(repo, TAGS + name)
    if sha is None:
        raise GelError(f"'{name}' adında bir etiket yok")
    path = repo_path(repo, *(TAGS + name).split("/"))
    if not os.path.isfile(path):
        raise GelError(f"'{name}' etiketi packed-refs içinde; gel bu etiketi silemiyor")
    ref_delete(repo, TAGS + name)

    # "surum/v1" silinince boş kalan "surum" klasörünü de kaldır
    tags_dir = repo_path(repo, "refs", "tags")
    parent = os.path.dirname(path)
    while parent != tags_dir and not os.listdir(parent):
        os.rmdir(parent)
        parent = os.path.dirname(parent)
    return sha
