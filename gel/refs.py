"""Ref'ler: HEAD, dallar, etiketler ve isimden SHA bulma.

WYAG bölüm 7: https://wyag.thb.lt/#cmd-show-ref
- 7.1 ref okuma, show-ref      -> ref_resolve(), ref_list(), cli.cmd_show_ref
- 7.5 dal nedir                -> head_branch(), head_set_branch(), head_detach()
- 7.6 isimden obje bulma       -> name_resolve() (objects.object_find bunu çağırır)
- 7.6 rev-parse                -> cli.cmd_rev_parse

Bir ref dosyası iki şeyden birini içerir:
    e995d8e1c89654fd0a6453c2da61fb6e9da262e6     (doğrudan SHA)
    ref: refs/heads/main                         (sembolik ref, başka bir ref'i gösterir)

Ref'ler iki yerde durabilir:
    .gel/refs/heads/main      ("loose" ref: tek dosya)
    .gel/packed-refs          (git gc / git clone sonrası hepsi tek dosyada)
Önce loose dosyaya, yoksa packed-refs'e bakılır (git de böyle yapar).
"""

from __future__ import annotations

import os

from gel.repository import GelError, GelRepository, repo_dir, repo_file, repo_path

HEX = set("0123456789abcdef")


def is_full_sha(s: str) -> bool:
    return len(s) == 40 and set(s) <= HEX


# --- Okuma -------------------------------------------------------------------


def packed_refs(repo: GelRepository) -> dict[str, str]:
    """.gel/packed-refs dosyasını {ref: sha} olarak okur. Dosya yoksa boş sözlük.

    Biçim:
        # pack-refs with: peeled fully-peeled sorted
        e995d8e1... refs/heads/main
        4b825dc6... refs/tags/v1.0
        ^a1b2c3...          <- bir önceki etiketin gösterdiği commit (atlıyoruz)
    """
    path = repo_path(repo, "packed-refs")
    if not os.path.isfile(path):
        return {}
    ret = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("^"):
                continue
            sha, ref = line.split(" ", 1)
            ret[ref] = sha
    return ret


def ref_resolve(repo: GelRepository, ref: str) -> str | None:
    """Bir ref'i ("HEAD", "refs/heads/main") SHA'ya çevirir.

    Sembolik ref'leri sonuna kadar takip eder. Ref yoksa None döner; HEAD için bu,
    henüz hiç commit yapılmamış dal demektir (HEAD -> refs/heads/main ama main yok).
    """
    for _ in range(10):  # ref: zincirinde sonsuz döngüye karşı
        path = repo_path(repo, *ref.split("/"))
        if os.path.isfile(path):
            with open(path, encoding="ascii") as f:
                data = f.read().strip()
        else:
            data = packed_refs(repo).get(ref)
            if data is None:
                return None
        if data.startswith("ref: "):
            ref = data[5:]
        else:
            return data
    raise GelError(f"Ref zinciri çok uzun (döngü olabilir): {ref}")


def ref_list(repo: GelRepository, prefix: str = "refs") -> dict[str, str]:
    """`prefix` altındaki bütün ref'leri {tam_ad: sha} olarak, ada göre sıralı döndürür.

    Loose ref'ler packed-refs'teki aynı adlı kaydı ezer. Sembolik ref'ler
    (ör. refs/remotes/origin/HEAD) gösterdikleri SHA ile listelenir.
    Ör: {"refs/heads/main": "e995...", "refs/tags/v1.0": "4b82..."}
    """
    found = {r: s for r, s in packed_refs(repo).items() if r.startswith(prefix + "/")}

    base = repo_dir(repo, *prefix.split("/"))
    if base:
        for root, _dirs, files in os.walk(base):
            for name in files:
                full = os.path.join(root, name)
                ref = os.path.relpath(full, repo.gitdir).replace(os.sep, "/")
                sha = ref_resolve(repo, ref)
                if sha:
                    found[ref] = sha

    # git bayt sırasıyla sıralar
    return dict(sorted(found.items(), key=lambda kv: kv[0].encode("utf-8")))


def head_branch(repo: GelRepository) -> str | None:
    """HEAD bir dalı gösteriyorsa dalın adını ("main"), yoksa None döndürür."""
    with open(repo_path(repo, "HEAD"), encoding="ascii") as f:
        data = f.read().strip()
    if data.startswith("ref: refs/heads/"):
        return data[len("ref: refs/heads/") :]
    return None  # "detached HEAD": HEAD doğrudan bir SHA içeriyor


# --- Yazma -------------------------------------------------------------------
# commit (adım 7) dalı ilerletmek, branch (adım 9) dal oluşturmak,
# checkout (adım 10) HEAD'i değiştirmek için bunları kullanır.


def ref_create(repo: GelRepository, ref: str, sha: str) -> None:
    """Bir ref'i yazar ya da günceller: ref_create(repo, "refs/heads/main", sha)."""
    if not is_full_sha(sha):
        raise GelError(f"Ref'e tam SHA yazılmalı: {sha}")
    with open(repo_file(repo, *ref.split("/"), mkdir=True), "w", encoding="ascii", newline="\n") as f:
        f.write(sha + "\n")


def ref_delete(repo: GelRepository, ref: str) -> None:
    """Loose ref dosyasını siler (packed-refs'e dokunmaz). branch -d için."""
    path = repo_path(repo, *ref.split("/"))
    if os.path.isfile(path):
        os.remove(path)


def head_set_branch(repo: GelRepository, branch: str) -> None:
    """HEAD'i bir dala bağlar: .gel/HEAD = "ref: refs/heads/<dal>"."""
    with open(repo_path(repo, "HEAD"), "w", encoding="ascii", newline="\n") as f:
        f.write(f"ref: refs/heads/{branch}\n")


def head_detach(repo: GelRepository, sha: str) -> None:
    """HEAD'i doğrudan bir commit'e bağlar (detached HEAD)."""
    if not is_full_sha(sha):
        raise GelError(f"HEAD'e tam SHA yazılmalı: {sha}")
    with open(repo_path(repo, "HEAD"), "w", encoding="ascii", newline="\n") as f:
        f.write(sha + "\n")


# --- İsimden SHA ---------------------------------------------------------------


def short_sha_candidates(repo: GelRepository, prefix: str) -> list[str]:
    """Kısa SHA ile başlayan bütün objeleri bulur (.gel/objects/ab/... klasöründe)."""
    d = repo_dir(repo, "objects", prefix[:2])
    if not d:
        return []
    rest = prefix[2:]
    return sorted(prefix[:2] + f for f in os.listdir(d) if f.startswith(rest))


def name_resolve(repo: GelRepository, name: str) -> str:
    """Bir ismi tek bir tam SHA'ya çevirir. Git'in sırasıyla dener:

      1. tam 40 karakterlik SHA
      2. HEAD
      3. refs/<ad>, refs/tags/<ad>, refs/heads/<ad>, refs/remotes/<ad>, refs/remotes/<ad>/HEAD
      4. kısa SHA (en az 4 karakter); birden fazla obje eşleşirse hata

    Bir ad hem dal hem kısa SHA olabiliyorsa (ör. "cafe"), git gibi ref kazanır.
    """
    name = name.strip()
    if not name:
        raise GelError("Boş isim")

    low = name.lower()
    if is_full_sha(low):
        return low

    if name == "HEAD":
        sha = ref_resolve(repo, "HEAD")
        if sha is None:
            raise GelError("Henüz hiç commit yok (HEAD boş bir dalı gösteriyor)")
        return sha

    candidates = [name] if name.startswith("refs/") else []
    candidates += [f"refs/{name}", f"refs/tags/{name}", f"refs/heads/{name}",
                   f"refs/remotes/{name}", f"refs/remotes/{name}/HEAD"]
    for ref in candidates:
        sha = ref_resolve(repo, ref)
        if sha:
            return sha

    if len(low) >= 4 and set(low) <= HEX:
        found = short_sha_candidates(repo, low)
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise GelError(f"'{name}' birden fazla objeyle eşleşiyor: {', '.join(found)}")

    raise GelError(f"'{name}' bulunamadı: SHA (en az 4 karakter), HEAD, dal ya da etiket adı verin")
