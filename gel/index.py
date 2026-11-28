"""Index (staging area): `.gel/index` dosyası.

WYAG bölüm 8: https://wyag.thb.lt/#staging-area
- 8.1–8.2 index formatı, GitIndexEntry -> GelIndexEntry, GelIndex
- 8.3 index okuma, ls-files            -> index_read(), cli.cmd_ls_files
Video: 00:29:53 "Staging Area"

Index bir sonraki commit'in DÜZ listesidir: her dosya için tam yol + blob SHA'sı +
`git status`'u hızlandırmak için dosya bilgileri (mtime, boyut...). İkili bir dosyadır;
bütün sayılar big-endian (ağ sırası).

    BAŞLIK (12 bayt)
      "DIRC"            imza
      sürüm             4 bayt (2, 3 veya 4; gel 2 ve 3'ü okur)
      girdi sayısı      4 bayt

    HER GİRDİ (62 bayt + ad + dolgu)
      ctime  sn, nsn    4 + 4    dosyanın metadata değişim zamanı
      mtime  sn, nsn    4 + 4    içerik değişim zamanı
      dev, ino          4 + 4    aygıt ve inode (Windows'ta genelde 0)
      mode              4        0o100644 gibi: üst 4 bit tür (1000 dosya, 1010 link, 1110 gitlink)
      uid, gid          4 + 4
      size              4        dosya boyutu
      sha               20       blob SHA'sı (ham bayt)
      flags             2        1 bit assume-valid, 1 bit extended, 2 bit stage, 12 bit ad uzunluğu
      (sadece v3, extended=1 ise) 2 bayt ek bayrak: skip-worktree, intent-to-add
      ad                UTF-8 tam yol, "/" ile ("src/main.py")
      dolgu             girdinin toplam boyu 8'in katı olana kadar 1–8 adet \\0

    UZANTILAR (opsiyonel): 4 harf imza ("TREE", "REUC", ...) + 4 bayt boy + veri
    SAĞLAMA: son 20 bayt, öncesindeki her şeyin SHA-1'i

Ekip için sözleşme (adım 7 add/commit, adım 8 status, adım 10 checkout buna dayanıyor):
    index = index_read(repo)            # dosya yoksa boş GelIndex
    index.entries                       # yola göre sıralı GelIndexEntry listesi
    index_to_dict(index)                # {"src/main.py": "<blob sha>"}
Index'i YAZMAK adım 7'de (Kişi 2, `gel add`) eklenecek: index_write(repo, index).
"""

from __future__ import annotations

import hashlib
import os
import struct
from dataclasses import dataclass, field

from gel.repository import GelError, GelRepository, repo_path

INDEX_SIGNATURE = b"DIRC"

# flags alanı
FLAG_ASSUME_VALID = 0x8000
FLAG_EXTENDED = 0x4000
FLAG_STAGE_MASK = 0x3000
FLAG_NAME_MASK = 0x0FFF

# v3 ek bayraklar
EXT_SKIP_WORKTREE = 0x4000
EXT_INTENT_TO_ADD = 0x2000

# 4+4+4+4+4+4+4+4+4+4 = 40 bayt sayı, + 20 SHA + 2 flags = 62
_ENTRY_HEAD = struct.Struct(">IIIIIIIIII20sH")


@dataclass
class GelIndexEntry:
    ctime: tuple[int, int]  # (saniye, nanosaniye)
    mtime: tuple[int, int]
    dev: int
    ino: int
    mode: str  # "100644" (tree'lerdeki MODE_* sabitleriyle aynı biçim)
    uid: int
    gid: int
    size: int
    sha: str  # 40 harf hex
    name: str  # "src/main.py"
    stage: int = 0  # 0 normal; 1–3 merge çakışması (gel'de kullanılmaz)
    assume_valid: bool = False
    skip_worktree: bool = False
    intent_to_add: bool = False


@dataclass
class GelIndex:
    version: int = 2
    entries: list[GelIndexEntry] = field(default_factory=list)
    # Okunup anlaşılmayan uzantılar: [(b"TREE", veri), ...]. index_write bunları
    # yazmayabilir; git eksik TREE uzantısını kendisi yeniden hesaplar.
    extensions: list[tuple[bytes, bytes]] = field(default_factory=list)


def index_path(repo: GelRepository) -> str:
    return repo_path(repo, "index")


def index_parse(raw: bytes) -> GelIndex:
    """Index dosyasının baytlarını GelIndex'e çevirir."""
    if len(raw) < 12 + 20:
        raise GelError("Bozuk index: dosya çok kısa")

    body, checksum = raw[:-20], raw[-20:]
    if hashlib.sha1(body).digest() != checksum:
        raise GelError("Bozuk index: sağlama toplamı (SHA-1) tutmuyor")

    signature, version, count = struct.unpack(">4sII", body[:12])
    if signature != INDEX_SIGNATURE:
        raise GelError("Bozuk index: 'DIRC' imzası yok")
    if version not in (2, 3):
        raise GelError(f"Index sürümü {version} desteklenmiyor (gel 2 ve 3'ü okur)")

    index = GelIndex(version=version)
    pos = 12
    for _ in range(count):
        start = pos
        if pos + _ENTRY_HEAD.size > len(body):
            raise GelError("Bozuk index: girdi yarıda kesilmiş")
        (ctime_s, ctime_ns, mtime_s, mtime_ns, dev, ino, mode, uid, gid, size,
         sha, flags) = _ENTRY_HEAD.unpack_from(body, pos)
        pos += _ENTRY_HEAD.size

        ext_flags = 0
        if flags & FLAG_EXTENDED:
            if version < 3:
                raise GelError("Bozuk index: sürüm 2'de extended bayrak olamaz")
            (ext_flags,) = struct.unpack_from(">H", body, pos)
            pos += 2

        name_len = flags & FLAG_NAME_MASK
        if name_len < FLAG_NAME_MASK:
            name_bytes = body[pos : pos + name_len]
            pos += name_len
        else:  # 0xFFF: ad 4095 bayttan uzun, \0'a kadar oku
            end = body.index(b"\x00", pos)
            name_bytes = body[pos:end]
            pos = end

        # Dolgu: girdi boyu 8'in katı olacak şekilde en az bir \0
        pos = start + ((pos - start) // 8 + 1) * 8

        index.entries.append(
            GelIndexEntry(
                ctime=(ctime_s, ctime_ns),
                mtime=(mtime_s, mtime_ns),
                dev=dev,
                ino=ino,
                mode=f"{mode:06o}",
                uid=uid,
                gid=gid,
                size=size,
                sha=sha.hex(),
                name=name_bytes.decode("utf-8", errors="surrogateescape"),
                stage=(flags & FLAG_STAGE_MASK) >> 12,
                assume_valid=bool(flags & FLAG_ASSUME_VALID),
                skip_worktree=bool(ext_flags & EXT_SKIP_WORKTREE),
                intent_to_add=bool(ext_flags & EXT_INTENT_TO_ADD),
            )
        )

    # Uzantılar: sağlamaya kadar kalan kısım
    while pos < len(body):
        if pos + 8 > len(body):
            raise GelError("Bozuk index: uzantı başlığı yarıda")
        sig, length = struct.unpack_from(">4sI", body, pos)
        pos += 8
        index.extensions.append((sig, body[pos : pos + length]))
        pos += length

    return index


def index_read(repo: GelRepository) -> GelIndex:
    """`.gel/index`'i okur. Dosya yoksa (hiç `add` yapılmamışsa) boş index döner."""
    path = index_path(repo)
    if not os.path.isfile(path):
        return GelIndex()
    with open(path, "rb") as f:
        return index_parse(f.read())


def index_to_dict(index: GelIndex) -> dict[str, str]:
    """{"src/main.py": "<blob sha>"}: status'ta HEAD (tree_to_dict) ile karşılaştırmak için."""
    return {e.name: e.sha for e in index.entries if e.stage == 0}


# --- Yol yazımı (git'in "C tarzı" tırnaklaması) ---------------------------------

_ESCAPES = {7: "\\a", 8: "\\b", 9: "\\t", 10: "\\n", 11: "\\v", 12: "\\f", 13: "\\r", 34: '\\"', 92: "\\\\"}


def quote_path(name: str, quotepath: bool = True) -> str:
    """Git'in ls-files/status'ta yolları yazdığı biçim.

    Özel karakter yoksa yol olduğu gibi yazılır. Varsa çift tırnak içine alınır ve
    kaçış kullanılır: \\t, \\n, \\", \\\\, diğer kontrol karakterleri \\ooo (sekizlik).
    quotepath=True (git'in varsayılanı, core.quotepath) ise ASCII olmayan baytlar da
    sekizlik yazılır: "çalışma.md" -> "\\303\\247al\\304\\261\\305\\237ma.md"
    """
    raw = name.encode("utf-8", errors="surrogateescape")
    needs = any(b < 0x20 or b in (34, 92, 0x7F) or (quotepath and b >= 0x80) for b in raw)
    if not needs:
        return name
    out = []
    i = 0
    while i < len(raw):
        b = raw[i]
        if b in _ESCAPES:
            out.append(_ESCAPES[b])
        elif b < 0x20 or b == 0x7F or (quotepath and b >= 0x80):
            out.append(f"\\{b:03o}")
        elif b >= 0x80:
            # quotepath=False: UTF-8 karakteri bütün olarak yaz
            j = i + 1
            while j < len(raw) and 0x80 <= raw[j] < 0xC0:
                j += 1
            out.append(raw[i:j].decode("utf-8", errors="replace"))
            i = j
            continue
        else:
            out.append(chr(b))
        i += 1
    return '"' + "".join(out) + '"'
