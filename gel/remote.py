"""Uzak depolar: `gel remote`, `gel fetch`, `gel push`, `gel pull`, `gel clone` (Kişi 4).

Kapsam kararı: uzak depo (remote) bilgisayardaki başka bir klasördür (ör. D:/GelMiniGit/merkez).
Ağ (http/ssh) yok. Merge kapsam dışı olduğu için push ve pull sadece "fast-forward" yapar:
bir dal ancak eski hâli yeni hâlinin geçmişindeyse ilerletilir.

    gel init --bare D:/merkez            merkez depo (çalışma klasörü yok)
    gel remote add origin D:/merkez      .gel/config'e [remote "origin"] yazar
    gel push -u origin main              objeleri kopyalar, merkezdeki main'i ilerletir
    gel fetch                            merkezdeki dalları refs/remotes/origin/* olarak getirir
    gel pull                             fetch + şu anki dalı fast-forward ile ilerletir
    gel clone D:/merkez kopya            init + remote add + fetch + checkout

Nasıl çalışıyor:
1. reachable(): bir commit'ten başlayıp ulaşılabilen bütün objeleri (commit -> parent'lar,
   commit -> tree -> alt tree'ler ve blob'lar) gezer. Karşı depoda zaten olan bir commit'e
   gelince durur: o commit'in geçmişi de orada vardır.
2. Eksik objeler dosya olarak kopyalanır. Obje dosyası zaten sıkıştırılmış ve içeriğinin
   SHA'sıyla adlandırılmış olduğu için iki depoda da bayt bayt aynıdır.
3. Fast-forward kontrolü Kişi 3'ün is_ancestor()'ı ile yapılır.
4. pull, çalışma klasörünü Kişi 3'ün checkout_tree()'si ile günceller, dalı ondan SONRA ilerletir.
"""

from __future__ import annotations

import os
import shutil

from gel.checkout import checkout_tree
from gel.commits import is_ancestor
from gel.objects import object_path, object_read
from gel.refs import head_branch, head_set_branch, ref_create, ref_list, ref_resolve
from gel.repository import (
    GelError,
    GelRepository,
    repo_config_write,
    repo_create,
    repo_open,
    repo_path,
)
from gel.trees import MODE_COMMIT, tree_read

HEADS = "refs/heads/"


# --- Ayarlar (.gel/config) -----------------------------------------------------


def _section(name: str) -> str:
    return f'remote "{name}"'


def remote_list(repo: GelRepository) -> dict[str, str]:
    """{"origin": "D:/merkez"}: tanımlı uzak depolar, ada göre sıralı."""
    found = {}
    for sec in repo.conf.sections():
        if sec.startswith('remote "') and sec.endswith('"'):
            found[sec[len('remote "'):-1]] = repo.conf.get(sec, "url", fallback="")
    return dict(sorted(found.items()))


def remote_add(repo: GelRepository, name: str, url: str) -> None:
    if not name or any(c in name for c in ' "/\\'):
        raise GelError(f"Geçersiz uzak depo adı: '{name}'")
    if repo.conf.has_section(_section(name)):
        raise GelError(f"'{name}' adında bir uzak depo zaten var")
    # fetch satırını git ile aynı yazıyoruz; böylece gerçek git de bu ayarı anlıyor.
    repo.conf[_section(name)] = {"url": url, "fetch": f"+refs/heads/*:refs/remotes/{name}/*"}
    repo_config_write(repo)


def remote_remove(repo: GelRepository, name: str) -> None:
    if not repo.conf.remove_section(_section(name)):
        raise GelError(f"'{name}' adında bir uzak depo yok")
    # Bu uzak depoyu upstream olarak kullanan dalların ayarını da sil (git de böyle yapar)
    for sec in repo.conf.sections():
        if sec.startswith('branch "') and repo.conf.get(sec, "remote", fallback=None) == name:
            repo.conf.remove_section(sec)
    repo_config_write(repo)
    # Takip ref'lerini sil
    base = repo_path(repo, "refs", "remotes", name)
    if os.path.isdir(base):
        shutil.rmtree(base)


def remote_url(repo: GelRepository, name: str) -> str:
    url = repo.conf.get(_section(name), "url", fallback=None)
    if url is None:
        raise GelError(
            f"'{name}' adında bir uzak depo yok. Önce ekleyin: gel remote add {name} <klasör>"
        )
    return url


def remote_open(repo: GelRepository, name: str) -> GelRepository:
    """Uzak depoyu açar. Göreli yol, deponun kök klasörüne göre çözülür."""
    url = remote_url(repo, name)
    base = repo.worktree or repo.gitdir
    path = os.path.normpath(os.path.join(base, url))
    if not os.path.isdir(path):
        raise GelError(f"Uzak depo klasörü bulunamadı: {url}")
    try:
        return repo_open(path)
    except GelError:
        raise GelError(f"'{url}' bir gel deposu değil (gel init --bare ile oluşturun)")


def upstream_get(repo: GelRepository, branch: str) -> tuple[str, str] | None:
    """Dalın takip ettiği (uzak depo, uzak dal) ikilisi; `push -u` ile ayarlanır."""
    sec = f'branch "{branch}"'
    remote = repo.conf.get(sec, "remote", fallback=None)
    merge = repo.conf.get(sec, "merge", fallback=None)
    if remote and merge and merge.startswith(HEADS):
        return remote, merge[len(HEADS):]
    return None


def upstream_set(repo: GelRepository, branch: str, remote: str, remote_branch: str) -> None:
    repo.conf[f'branch "{branch}"'] = {"remote": remote, "merge": HEADS + remote_branch}
    repo_config_write(repo)


# --- Obje kopyalama --------------------------------------------------------------


def _has(repo: GelRepository, sha: str) -> bool:
    return os.path.isfile(object_path(repo, sha))


def reachable(src: GelRepository, start: str, dst: GelRepository | None = None) -> list[str]:
    """`start`tan ulaşılabilen ve `dst`'de olmayan bütün objelerin SHA'ları.

    dst None ise hepsi. Commit -> tree + parent'lar, tree -> girdileri, tag -> hedefi.
    Submodule girdileri (mode 160000) başka depoya ait olduğu için atlanır.
    """
    missing: list[str] = []
    seen: set[str] = set()
    stack = [start]
    while stack:
        sha = stack.pop()
        if sha in seen:
            continue
        seen.add(sha)
        if dst is not None and _has(dst, sha):
            continue  # karşıda var; commit ise geçmişi de orada
        obj = object_read(src, sha)
        missing.append(sha)
        if obj.fmt == b"commit":
            stack.append(obj.tree)
            stack.extend(obj.parents)
        elif obj.fmt == b"tree":
            stack.extend(leaf.sha for leaf in tree_read(src, sha).items if leaf.mode != MODE_COMMIT)
        elif obj.fmt == b"tag":
            stack.append(obj.kvlm[b"object"][0].decode("ascii"))
    return missing


def copy_objects(src: GelRepository, dst: GelRepository, start: str) -> int:
    """`start` ve geçmişinde olup `dst`'de eksik objeleri kopyalar. Kopya sayısını döndürür."""
    shas = reachable(src, start, dst)
    for sha in shas:
        shutil.copyfile(object_path(src, sha), object_path(dst, sha, mkdir=True))
    return len(shas)


# --- fetch --------------------------------------------------------------------


def _update_line(old: str | None, new: str, src: str, dst: str) -> str:
    """git'in fetch/push özet satırı."""
    if old is None:
        return f" * [new branch]      {src:<10} -> {dst}"
    return f"   {old[:7]}..{new[:7]}  {src:<10} -> {dst}"


def fetch(repo: GelRepository, name: str = "origin") -> list[str]:
    """Uzak depodaki bütün dalları getirir: objeleri kopyalar, refs/remotes/<ad>/<dal>'ı günceller.

    Yerel dallara ve çalışma klasörüne dokunmaz. Değişen dallar için özet satırları döndürür.
    """
    remote = remote_open(repo, name)
    lines = []
    for ref, sha in ref_list(remote, "refs/heads").items():
        branch = ref[len(HEADS):]
        local_ref = f"refs/remotes/{name}/{branch}"
        old = ref_resolve(repo, local_ref)
        if old == sha:
            continue
        copy_objects(remote, repo, sha)
        ref_create(repo, local_ref, sha)
        lines.append(_update_line(old, sha, branch, f"{name}/{branch}"))
    return lines


# --- push ---------------------------------------------------------------------


def _remote_current_branch(remote: GelRepository) -> str | None:
    if remote.bare:
        return None
    return head_branch(remote)


def push(repo: GelRepository, name: str | None = None, branch: str | None = None,
         set_upstream: bool = False) -> list[str]:
    """Yerel dalı uzak depoya gönderir (sadece fast-forward). Özet satırlarını döndürür."""
    if branch is None:
        branch = head_branch(repo)
        if branch is None:
            raise GelError("Bir dalda değilsiniz (detached HEAD). Göndermek için dal adı verin.")
    if name is None:
        up = upstream_get(repo, branch)
        name = up[0] if up else "origin"

    remote = remote_open(repo, name)
    url = remote_url(repo, name)

    local_sha = ref_resolve(repo, HEADS + branch)
    if local_sha is None:
        raise GelError(f"'{branch}' dalı yok ya da henüz commit'i yok")
    remote_sha = ref_resolve(remote, HEADS + branch)

    if remote_sha == local_sha:
        if set_upstream:
            upstream_set(repo, branch, name, branch)
        return ["Everything up-to-date"]

    if _remote_current_branch(remote) == branch:
        raise GelError(
            f"Uzak depoda '{branch}' dalı şu an açık (çalışma klasörü olan bir depo).\n"
            "Oranın dosyaları bozulmasın diye gönderilmedi (git de reddeder).\n"
            "Merkez depoyu 'gel init --bare <klasör>' ile oluşturun."
        )

    if remote_sha is not None and not is_ancestor(repo, remote_sha, local_sha):
        raise GelError(
            f"'{branch}' gönderilemedi: uzak depoda sizde olmayan commit'ler var (fast-forward değil).\n"
            "Önce 'gel pull' ile uzaktaki değişiklikleri alın, sonra tekrar gönderin.\n"
            "(gel merge desteklemiyor: iki taraf ayrıldıysa birinin commit'lerini yeniden yapması gerekir.)"
        )

    copy_objects(repo, remote, local_sha)
    # Önce objeler, sonra ref: yarıda kesilirse uzaktaki dal eksik objeye işaret etmez.
    ref_create(remote, HEADS + branch, local_sha)
    ref_create(repo, f"refs/remotes/{name}/{branch}", local_sha)
    if set_upstream:
        upstream_set(repo, branch, name, branch)

    lines = [f"To {url}", _update_line(remote_sha, local_sha, branch, branch)]
    if set_upstream:
        lines.append(f"'{branch}' dalı artık '{name}/{branch}' dalını takip ediyor.")
    return lines


# --- pull ---------------------------------------------------------------------


def pull(repo: GelRepository, name: str | None = None, remote_branch: str | None = None) -> list[str]:
    """fetch + şu anki dalı uzaktaki karşılığına fast-forward ile ilerletir."""
    branch = head_branch(repo)
    if branch is None:
        raise GelError("Bir dalda değilsiniz (detached HEAD). Önce bir dala geçin: gel checkout <dal>")

    up = upstream_get(repo, branch)
    if name is None:
        name = up[0] if up else "origin"
    if remote_branch is None:
        remote_branch = up[1] if up and up[0] == name else branch

    lines = fetch(repo, name)

    target = ref_resolve(repo, f"refs/remotes/{name}/{remote_branch}")
    if target is None:
        raise GelError(f"Uzak depoda '{remote_branch}' dalı yok")

    local_sha = ref_resolve(repo, HEADS + branch)
    if local_sha == target or (local_sha is not None and is_ancestor(repo, target, local_sha)):
        lines.append("Already up to date.")
        return lines

    if local_sha is not None and not is_ancestor(repo, local_sha, target):
        raise GelError(
            f"'{branch}' ile '{name}/{remote_branch}' ayrılmış: iki tarafta da diğerinde olmayan "
            "commit'ler var.\nFast-forward yapılamıyor, gel merge desteklemiyor."
        )

    # checkout_tree temizlik kontrolünü şu anki HEAD'e göre yapar; dalı ondan SONRA ilerlet.
    checkout_tree(repo, target)
    ref_create(repo, HEADS + branch, target)
    old = local_sha[:7] if local_sha else "(boş)"
    lines.append(f"Updating {old}..{target[:7]}")
    lines.append("Fast-forward")
    return lines


# --- clone --------------------------------------------------------------------


def clone(source: str, target: str | None = None) -> tuple[GelRepository, list[str]]:
    """`gel clone <kaynak> [hedef]`: yeni depo + origin + fetch + varsayılan dala checkout."""
    src_path = os.path.abspath(source)
    if not os.path.isdir(src_path):
        raise GelError(f"Kaynak klasör bulunamadı: {source}")
    src = repo_open(src_path)  # gel deposu değilse burada hata verir

    if target is None:
        target = os.path.basename(src_path.rstrip("/\\"))
        if target.endswith(".git") or target.endswith(".gel"):
            target = target[:-4]
    if os.path.exists(target) and os.listdir(target):
        raise GelError(f"Hedef klasör boş değil: {target}")

    repo = repo_create(target)
    remote_add(repo, "origin", src_path.replace(os.sep, "/"))
    lines = [f"Cloning into '{target}'..."]
    fetch(repo, "origin")

    # Kaynağın HEAD'inin gösterdiği dal; yoksa (boş depo) hiçbir şey çıkarma
    branch = head_branch(src)
    if branch is None or ref_resolve(repo, f"refs/remotes/origin/{branch}") is None:
        branches = list(ref_list(repo, "refs/remotes/origin"))
        if not branches:
            lines.append("warning: You appear to have cloned an empty repository.")
            return repo, lines
        branch = branches[0][len("refs/remotes/origin/"):]

    sha = ref_resolve(repo, f"refs/remotes/origin/{branch}")
    checkout_tree(repo, sha)
    ref_create(repo, HEADS + branch, sha)
    head_set_branch(repo, branch)
    upstream_set(repo, branch, "origin", branch)
    return repo, lines
