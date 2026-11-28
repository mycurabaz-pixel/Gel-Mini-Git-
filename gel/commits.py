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

from gel.objects import OBJECT_TYPES, GelObject, object_read
from gel.repository import GelError, GelRepository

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
