"""Ref'ler: HEAD ve dallar (şimdilik sadece okuma, en küçük hali).

WYAG bölüm 7.1: https://wyag.thb.lt/#cmd-show-ref

Bu dosya adım 3'te `gel log`'un HEAD'den başlayabilmesi için açıldı.
Adım 5'te (Kişi 3) genişleyecek: ref listeleme (show-ref), ref yazma,
kısa SHA, etiketler ve `gel rev-parse`.

Bir ref dosyası iki şeyden birini içerir:
    e995d8e1c89654fd0a6453c2da61fb6e9da262e6     (doğrudan SHA)
    ref: refs/heads/main                         (sembolik ref, başka bir ref'i gösterir)
"""

from __future__ import annotations

import os

from gel.repository import GelError, GelRepository, repo_path


def ref_resolve(repo: GelRepository, ref: str) -> str | None:
    """Bir ref'i ("HEAD", "refs/heads/main") SHA'ya çevirir.

    Sembolik ref'leri sonuna kadar takip eder. Ref dosyası yoksa None döner;
    bu, henüz hiç commit yapılmamış dal demektir (HEAD -> refs/heads/main
    ama main dosyası yok).
    """
    for _ in range(10):  # ref: zincirinde sonsuz döngüye karşı
        path = repo_path(repo, *ref.split("/"))
        if not os.path.isfile(path):
            return None
        with open(path, encoding="ascii") as f:
            data = f.read().strip()
        if data.startswith("ref: "):
            ref = data[5:]
        else:
            return data
    raise GelError(f"Ref zinciri çok uzun (döngü olabilir): {ref}")


def head_branch(repo: GelRepository) -> str | None:
    """HEAD bir dalı gösteriyorsa dalın adını ("main"), yoksa None döndürür."""
    with open(repo_path(repo, "HEAD"), encoding="ascii") as f:
        data = f.read().strip()
    if data.startswith("ref: refs/heads/"):
        return data[len("ref: refs/heads/") :]
    return None  # "detached HEAD": HEAD doğrudan bir SHA içeriyor
