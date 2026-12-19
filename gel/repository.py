"""Depo (repository) katmanı.

WYAG bölüm 3: https://wyag.thb.lt/#init
- 3.1 GitRepository sınıfı  -> GelRepository
- 3.2 init komutu           -> repo_create()
- 3.3 repo_find()           -> repo_find()

Gerçek git ile birebir aynı klasör yapısını kuruyoruz, sadece klasörün adı
`.git` yerine `.gel`. Böylece `git --git-dir=.gel ...` ile çıktımızı
kontrol edebiliyoruz.
"""

from __future__ import annotations

import configparser
import os

# Klasör adı tek yerde. Kodun hiçbir yerinde ".gel" yazmayın, bunu kullanın.
GEL_DIR = ".gel"


class GelError(Exception):
    """Kullanıcıya gösterilecek hatalar için. CLI bunu yakalayıp mesajı basar."""


class GelRepository:
    """Bir gel deposu: çalışma klasörü (worktree) + içindeki .gel klasörü."""

    def __init__(self, path: str, force: bool = False, bare: bool = False):
        # bare=True: çalışma klasörü olmayan depo (uzak depo / "merkez" için, Mustafa).
        # Bu durumda `path` doğrudan .gel'in içeriğidir (HEAD, objects/, refs/ orada durur).
        self.bare = bare
        if bare:
            self.worktree = None
            self.gitdir = os.path.abspath(path)
        else:
            self.worktree = os.path.abspath(path)
            self.gitdir = os.path.join(self.worktree, GEL_DIR)

        # force=True sadece repo_create sırasında kullanılır: henüz .gel yokken
        # nesneyi oluşturabilmek için kontrolleri atlarız.
        if not (force or os.path.isdir(self.gitdir)):
            raise GelError(f"Bir gel deposu değil: {self.worktree or self.gitdir}")

        self.conf = configparser.ConfigParser()
        cf = repo_file(self, "config")

        if cf and os.path.exists(cf):
            # Gerçek git ayarları sekmeyle girintili yazar ("\tquotepath = false").
            # configparser girintili satırı bir önceki değerin devamı sanar, o yüzden
            # okumadan önce satır başı boşlukları atıyoruz.
            with open(cf, encoding="utf-8") as f:
                self.conf.read_string("\n".join(line.lstrip() for line in f.read().splitlines()))
        elif not force:
            raise GelError("Yapılandırma dosyası (.gel/config) bulunamadı")

        if not force:
            vers = int(self.conf.get("core", "repositoryformatversion", fallback="-1"))
            if vers != 0:
                raise GelError(f"Desteklenmeyen repositoryformatversion: {vers}")


# --- Yol yardımcıları --------------------------------------------------------
# Sonraki adımlardaki herkes (object deposu, ref'ler, index) dosya yollarını
# bu üç fonksiyonla üretecek. Hiç kimse os.path.join(".gel", ...) yazmasın.


def repo_path(repo: GelRepository, *path: str) -> str:
    """.gel klasörünün altındaki bir yolu döndürür. Hiçbir şey oluşturmaz."""
    return os.path.join(repo.gitdir, *path)


def repo_dir(repo: GelRepository, *path: str, mkdir: bool = False) -> str | None:
    """.gel altındaki bir KLASÖRÜN yolunu döndürür; mkdir=True ise oluşturur.

    Klasör yoksa ve mkdir=False ise None döner.
    """
    p = repo_path(repo, *path)

    if os.path.exists(p):
        if os.path.isdir(p):
            return p
        raise GelError(f"Klasör değil: {p}")

    if mkdir:
        os.makedirs(p)
        return p
    return None


def repo_file(repo: GelRepository, *path: str, mkdir: bool = False) -> str | None:
    """.gel altındaki bir DOSYANIN yolunu döndürür.

    mkdir=True ise dosyanın içinde bulunacağı klasörleri oluşturur
    (dosyanın kendisini oluşturmaz). Örnek:
    repo_file(r, "refs", "remotes", "origin", "HEAD", mkdir=True)
    -> .gel/refs/remotes/origin klasörünü oluşturur.
    """
    if repo_dir(repo, *path[:-1], mkdir=mkdir):
        return repo_path(repo, *path)
    return None


def repo_config_write(repo: GelRepository) -> None:
    """repo.conf'taki ayarları .gel/config dosyasına geri yazar.

    Kullanım (ör. `gel remote add`, Mustafa):
        repo.conf['remote "origin"'] = {"url": "D:/merkez", "fetch": "+refs/heads/*:refs/remotes/origin/*"}
        repo_config_write(repo)
    """
    with open(repo_file(repo, "config"), "w", encoding="utf-8", newline="\n") as f:
        repo.conf.write(f)


# --- init --------------------------------------------------------------------


def repo_default_config(bare: bool = False) -> configparser.ConfigParser:
    """Gerçek git'in `git init` ile yazdığı ayarların sade hali."""
    ret = configparser.ConfigParser()
    ret.add_section("core")
    ret.set("core", "repositoryformatversion", "0")
    ret.set("core", "filemode", "false")
    ret.set("core", "bare", "true" if bare else "false")
    return ret


def repo_create(path: str, bare: bool = False) -> GelRepository:
    """`path` içinde yeni bir depo oluşturur ve döndürür.

    bare=True (`gel init --bare`): çalışma klasörü olmayan, sadece push/fetch için kullanılan
    "merkez" depo. .gel klasörü açılmaz, git'in dosyaları doğrudan `path`'e yazılır.
    """
    repo = GelRepository(path, force=True, bare=bare)

    # Önce hedefin uygun olduğundan emin ol.
    top = repo.gitdir if bare else repo.worktree
    if os.path.exists(top):
        if not os.path.isdir(top):
            raise GelError(f"Klasör değil: {path}")
        if os.path.exists(repo.gitdir) and os.listdir(repo.gitdir):
            raise GelError(f"Zaten bir gel deposu var (ya da klasör boş değil): {repo.gitdir}")
    else:
        os.makedirs(top)

    # Git'in beklediği klasörler.
    repo_dir(repo, "branches", mkdir=True)
    repo_dir(repo, "objects", mkdir=True)
    repo_dir(repo, "refs", "tags", mkdir=True)
    repo_dir(repo, "refs", "heads", mkdir=True)

    # .gel/description
    with open(repo_file(repo, "description"), "w", encoding="utf-8", newline="\n") as f:
        f.write("Unnamed repository; edit this file 'description' to name the repository.\n")

    # .gel/HEAD: henüz commit yok, ama HEAD 'main' dalını gösteriyor.
    # (WYAG 'master' kullanır; biz 'main' kullanıyoruz.)
    with open(repo_file(repo, "HEAD"), "w", encoding="ascii", newline="\n") as f:
        f.write("ref: refs/heads/main\n")

    if bare:
        repo.conf = repo_default_config(bare=True)
        repo_config_write(repo)
        return repo

    # .gel/info/exclude: gerçek git bunu ignore listesi olarak okur.
    # .gel'i yazarız ki `git --git-dir=.gel status` kendi klasörümüzü
    # "takip edilmeyen dosya" diye göstermesin.
    with open(repo_file(repo, "info", "exclude", mkdir=True), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{GEL_DIR}/\n")

    # .gel/config
    # repo.conf'u da doldur: yoksa bu nesneyle repo_config_write çağrılınca
    # [core] bölümü kaybolurdu.
    repo.conf = repo_default_config()
    repo_config_write(repo)

    return repo


def repo_open(path: str) -> GelRepository:
    """`path`teki depoyu açar: içinde .gel varsa normal depo, yoksa bare depo olarak dener.

    Uzak depoyu (remote) açmak için kullanılır (Mustafa). Yukarı klasörlere çıkmaz.
    """
    if os.path.isdir(os.path.join(path, GEL_DIR)):
        return GelRepository(path)
    if all(os.path.exists(os.path.join(path, p)) for p in ("HEAD", "objects", "refs", "config")):
        return GelRepository(path, bare=True)
    raise GelError(f"Bir gel deposu değil: {path}")


# --- Depoyu bulma ------------------------------------------------------------


def repo_find(path: str = ".", required: bool = True) -> GelRepository | None:
    """`path`ten başlayıp yukarı doğru çıkarak .gel klasörü olan ilk klasörü bulur.

    Böylece `gel` komutları deponun alt klasörlerinde de çalışır,
    tıpkı git gibi.
    """
    path = os.path.realpath(path)

    if os.path.isdir(os.path.join(path, GEL_DIR)):
        return GelRepository(path)

    parent = os.path.realpath(os.path.join(path, ".."))

    if parent == path:
        # Kök klasöre (/) geldik, depo yok.
        if required:
            raise GelError("Bir gel deposunun içinde değilsiniz (.gel bulunamadı)")
        return None

    return repo_find(parent, required)
