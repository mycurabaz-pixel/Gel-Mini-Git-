"""Commit objesi ve geçmiş (log).

WYAG bölüm 5: https://wyag.thb.lt/#org361c59c
- 5.1–5.2 kvlm ayrıştırma / yazma -> kvlm_parse(), kvlm_serialize()
- 5.3 GitCommit                    -> GelCommit
- 5.4 log                          -> log_walk() + cli.cmd_log
  (WYAG Graphviz çıktısı veriyor; biz gerçek `git log` ile aynı düz metni basıyoruz)
Video: 04:27:55 "log"

Bir commit objesinin verisi (başlık hariç) şöyle görünür:

    tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904
    parent 454a19fcd7656c0fc5007b047e7a13cf8bf3f3a8
    author Ayşe <x@y.z> 1767592984 +0300
    committer Ayşe <x@y.z> 1767592984 +0300
    gpgsig -----BEGIN SSH SIGNATURE-----
     U1NIU0lHAAAAAQAAADMAAAALc3NoLWVkMjU1MTkAAAAg...     <- devam satırı: başında bir boşluk
     -----END SSH SIGNATURE-----

    başlık

    gövde

"anahtar değer" satırları (key-value list with message = kvlm), boş bir satır, sonra mesaj.
Aynı anahtar birden çok kez gelebilir (merge commit'te birden fazla `parent`).
"""

from __future__ import annotations

import heapq
from datetime import datetime, timedelta, timezone
import configparser
import os
import time

from gel.objects import OBJECT_TYPES, GelObject, object_read
from gel.repository import GelError, GelRepository
from gel.index import index_read
from gel.objects import object_write
from gel.refs import head_branch, head_detach, ref_create, ref_resolve
from gel.trees import tree_build

# --- kvlm --------------------------------------------------------------------
# Sözlükte anahtarlar bayt (b"tree", b"parent"...), değerler HER ZAMAN bayt listesi.
# Mesaj None anahtarında durur. Python sözlükleri ekleme sırasını korur; commit'i
# tekrar yazarken aynı sırayla yazmamız SHA'nın değişmemesi için şart.


def kvlm_parse(raw: bytes) -> dict[bytes | None, list[bytes] | bytes]:
    dct: dict[bytes | None, list[bytes] | bytes] = {}
    pos = 0
    while True:
        spc = raw.find(b" ", pos)
        nl = raw.find(b"\n", pos)

        # Boşluktan önce satır sonu geliyorsa (ya da boşluk yoksa) boş satıra geldik:
        # geri kalan her şey mesaj.
        if spc < 0 or nl < spc:
            if nl != pos:
                raise GelError("Bozuk commit: başlıktan sonra boş satır yok")
            dct[None] = raw[pos + 1 :]
            return dct

        key = raw[pos:spc]

        # Değer, başında boşluk OLMAYAN ilk satır sonuna kadar sürer.
        end = spc
        while True:
            end = raw.find(b"\n", end + 1)
            if end < 0:
                raise GelError("Bozuk commit: satır sonu bulunamadı")
            if raw[end + 1 : end + 2] != b" ":
                break

        value = raw[spc + 1 : end].replace(b"\n ", b"\n")
        dct.setdefault(key, []).append(value)
        pos = end + 1


def kvlm_serialize(kvlm: dict[bytes | None, list[bytes] | bytes]) -> bytes:
    ret = b""
    for key, values in kvlm.items():
        if key is None:
            continue
        for v in values:
            ret += key + b" " + v.replace(b"\n", b"\n ") + b"\n"
    return ret + b"\n" + kvlm.get(None, b"")


# --- Commit objesi -----------------------------------------------------------


class GelCommit(GelObject):
    fmt = b"commit"

    def init(self) -> None:
        self.kvlm: dict[bytes | None, list[bytes] | bytes] = {}

    def serialize(self) -> bytes:
        return kvlm_serialize(self.kvlm)

    def deserialize(self, data: bytes) -> None:
        self.kvlm = kvlm_parse(data)

    # Kolaylık için (adım 7'de commit, adım 10'da checkout bunları kullanacak)

    @property
    def tree(self) -> str:
        return self.kvlm[b"tree"][0].decode("ascii")

    @property
    def parents(self) -> list[str]:
        return [p.decode("ascii") for p in self.kvlm.get(b"parent", [])]

    @property
    def message(self) -> str:
        return self.kvlm.get(None, b"").decode("utf-8", errors="replace")


OBJECT_TYPES[b"commit"] = GelCommit


class GelTag(GelCommit):
    """Açıklamalı etiket (annotated tag, `git tag -a`). Formatı commit ile aynı kvlm:

        object <sha>
        type commit
        tag v1.0
        tagger Ad <e@posta> 1767592984 +0300

        mesaj
    WYAG 7.2–7.3. `gel tag` komutu opsiyonel (Kişi 3); okuma burada.
    """

    fmt = b"tag"


OBJECT_TYPES[b"tag"] = GelTag


# --- Kişi / tarih satırı -----------------------------------------------------

AYLAR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
GUNLER = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def parse_signature(value: bytes) -> tuple[str, int, str]:
    """b"Ayşe <x@y.z> 1767592984 +0300" -> ("Ayşe <x@y.z>", 1767592984, "+0300")"""
    who, ts, tz = value.decode("utf-8", errors="replace").rsplit(" ", 2)
    return who, int(ts), tz


def format_git_date(ts: int, tz: str) -> str:
    """git'in varsayılan tarih biçimi: "Mon Jan 5 09:03:04 2026 +0300".

    strftime kullanmıyoruz: Windows'ta Türkçe dil ayarı "Pzt Oca" yazardı,
    ve gün numarası git'teki gibi başında sıfır olmadan yazılmalı.
    """
    sign = -1 if tz[0] == "-" else 1
    offset = timedelta(hours=int(tz[1:3]), minutes=int(tz[3:5])) * sign
    d = datetime.fromtimestamp(ts, timezone(offset))
    return f"{GUNLER[d.weekday()]} {AYLAR[d.month - 1]} {d.day} {d:%H:%M:%S} {d.year} {tz}"


# --- Geçmişi gezme -----------------------------------------------------------


def log_walk(repo: GelRepository, start: str):
    """`start` commit'inden geriye doğru bütün commit'leri (sha, GelCommit) olarak verir.

    Sıra `git log` ile aynı: en yeni committer tarihi önce. Merge'lerde iki kol
    birbirine karışık ama tarih sırasıyla gelir; her commit bir kez gelir.
    """
    seen = {start}
    heap: list[tuple[int, int, str, GelCommit]] = []
    counter = 0  # aynı saniyedeki commit'ler için: önce eklenen önce çıkar

    def push(sha: str) -> None:
        nonlocal counter
        c = object_read(repo, sha)
        if c.fmt != b"commit":  # GelTag de GelCommit'ten türediği için isinstance yetmez
            raise GelError(f"{sha} bir commit değil ({c.fmt.decode()})")
        _, ts, _ = parse_signature(c.kvlm[b"committer"][0])
        heapq.heappush(heap, (-ts, counter, sha, c))
        counter += 1

    push(start)
    while heap:
        _, _, sha, c = heapq.heappop(heap)
        yield sha, c
        for p in c.parents:
            if p not in seen:
                seen.add(p)
                push(p)


def format_commit(sha: str, c: GelCommit) -> str:
    """Bir commit'i `git log` (varsayılan "medium" biçim) ile aynı şekilde yazar."""
    lines = [f"commit {sha}"]
    if len(c.parents) > 1:
        lines.append("Merge: " + " ".join(p[:7] for p in c.parents))
    who, ts, tz = parse_signature(c.kvlm[b"author"][0])
    lines.append(f"Author: {who}")
    lines.append(f"Date:   {format_git_date(ts, tz)}")
    lines.append("")
    for line in c.message.rstrip("\n").split("\n"):
        lines.append("    " + line)
    return "\n".join(lines)


def format_commit_oneline(sha: str, c: GelCommit) -> str:
    """`git log --oneline` biçimi: kısa SHA + mesajın ilk satırı."""
    return f"{sha[:7]} {c.message.split(chr(10), 1)[0]}"


# =============================================================================
# Adım 7: commit oluşturma (Kişi 3)
# =============================================================================
# `gel commit -m "mesaj"` şunları yapar:
#   1. index'i oku (bir sonraki commit'e girecek dosyaların listesi)
#   2. bu listeden tree'leri kur
#   3. önceki commit'i (parent) bul
#   4. commit objesini oluştur ve diske yaz
#   5. şu anki dalı yeni commit'e ilerlet


def read_global_git_config() -> configparser.ConfigParser:
    """Bilgisayardaki genel git ayarlarını (~/.gitconfig) okur. Dosya yoksa boş döner."""
    conf = configparser.ConfigParser(interpolation=None, strict=False)
    path = os.path.join(os.path.expanduser("~"), ".gitconfig")
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                # git satırları sekmeyle girintili yazar; configparser bunu sevmez (bkz. repository.py)
                conf.read_string("\n".join(line.lstrip() for line in f.read().splitlines()))
        except (OSError, UnicodeDecodeError, configparser.Error):
            pass  # okunamıyorsa yok say; aşağıda "kim olduğunuzu bilmiyorum" hatası çıkar
    return conf


def read_user_identity(repo: GelRepository) -> tuple[str, str]:
    """Commit'i yapan kişinin (ad, e-posta) bilgisini bulur.

    Önce deponun kendi ayarına (.gel/config), yoksa genel git ayarına (~/.gitconfig)
    bakar. Gerçek git de bu sırayla bakar.
    """
    name = repo.conf.get("user", "name", fallback=None)
    email = repo.conf.get("user", "email", fallback=None)

    if not (name and email):
        global_conf = read_global_git_config()
        name = name or global_conf.get("user", "name", fallback=None)
        email = email or global_conf.get("user", "email", fallback=None)

    if not (name and email):
        raise GelError(
            "Kim olduğunuzu bilmiyorum. Şu iki komutla ayarlayın:\n"
            '  git config --global user.name "Adınız"\n'
            '  git config --global user.email "eposta@ornek.com"'
        )
    return name, email


def make_signature(name: str, email: str) -> bytes:
    """Şu anki zamanla imza satırı üretir: b"Ad <e@posta> 1767592984 +0300"."""
    ts = int(time.time())
    offset = datetime.fromtimestamp(ts).astimezone().utcoffset()  # bilgisayarın saat dilimi
    minutes = int(offset.total_seconds()) // 60
    sign = "+" if minutes >= 0 else "-"
    minutes = abs(minutes)
    tz = f"{sign}{minutes // 60:02d}{minutes % 60:02d}"  # 180 dakika -> "+0300"
    return f"{name} <{email}> {ts} {tz}".encode("utf-8")


def commit_create(repo: GelRepository, message: str) -> str:
    """Index'teki dosyalardan yeni bir commit yapar, dalı ilerletir, commit'in SHA'sını döndürür."""
    if not message.strip():
        raise GelError("Commit mesajı boş olamaz")

    # 1. Index: (yol, mod, blob SHA) listesi. Sadece normal girdiler (stage 0);
    #    `git add -N` ile "sonra eklenecek" diye işaretlenenler commit'e girmez.
    index = index_read(repo)
    entries = [(e.name, e.mode, e.sha) for e in index.entries if e.stage == 0 and not e.intent_to_add]
    if not entries:
        raise GelError("Kaydedilecek bir şey yok (index boş). Önce dosya ekleyin: gel add <dosya>")

    # 2. Tree: klasör yapısını kur ve diske yaz
    tree_sha = tree_build(repo, entries)

    # 3. Parent: HEAD'in gösterdiği commit. İlk commit'te yoktur (None).
    parent_sha = ref_resolve(repo, "HEAD")
    if parent_sha is not None:
        parent = object_read(repo, parent_sha)
        if parent.tree == tree_sha:
            raise GelError("Kaydedilecek değişiklik yok: index son commit ile aynı")

    # 4. Commit objesi. Alanların sırası önemli: tree, parent, author, committer, mesaj.
    name, email = read_user_identity(repo)
    signature = make_signature(name, email)

    commit = GelCommit()
    commit.kvlm[b"tree"] = [tree_sha.encode("ascii")]
    if parent_sha is not None:
        commit.kvlm[b"parent"] = [parent_sha.encode("ascii")]
    commit.kvlm[b"author"] = [signature]
    commit.kvlm[b"committer"] = [signature]
    if not message.endswith("\n"):
        message += "\n"  # git mesajı hep satır sonuyla bitirir
    commit.kvlm[None] = message.encode("utf-8")

    sha = object_write(commit, repo)

    # 5. Dalı ilerlet. HEAD bir dala bağlı değilse (detached) HEAD'in kendisini güncelle.
    branch = head_branch(repo)
    if branch is not None:
        ref_create(repo, f"refs/heads/{branch}", sha)
    else:
        head_detach(repo, sha)

    return sha


# =============================================================================
# Ancestor kontrolü (Kişi 3)
# =============================================================================
# Kullananlar: `gel branch -d` (dal birleştirilmiş mi?), Kişi 4'ün push/pull'u
# (fast-forward mu?): is_ancestor(repo, uzak_sha, yerel_sha)


def is_ancestor(repo: GelRepository, ancestor: str, descendant: str) -> bool:
    """`ancestor` commit'i `descendant`'ın geçmişinde var mı? Aynı commit ise de True.

    `descendant`'tan başlayıp parent'ları geriye doğru gezer. Sadece `descendant`
    tarafındaki commit'ler okunur; `ancestor` bu depoda olmasa bile hata vermez, False döner.
    """
    seen: set[str] = set()
    stack = [descendant]
    while stack:
        sha = stack.pop()
        if sha == ancestor:
            return True
        if sha in seen:
            continue
        seen.add(sha)
        stack.extend(object_read(repo, sha).parents)
    return False
