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
import stat
import struct
from dataclasses import dataclass, field

from gel.objects import object_hash
from gel.repository import GEL_DIR, GelError, GelRepository, repo_path
from gel.ignore import is_ignored, load_ignore_rules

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


# =============================================================================
# Adım 7: index yazma ve `gel add` (Kişi 2)
# =============================================================================


def _entry_sort_key(entry: GelIndexEntry) -> tuple[bytes, int]:
    """Git'in index sıralama anahtarı: UTF-8 yol baytları, sonra stage."""
    return (entry.name.encode("utf-8", errors="surrogateescape"), entry.stage)


def index_serialize(index: GelIndex) -> bytes:
    """GelIndex nesnesini gerçek git uyumlu ikili `.gel/index` baytlarına çevirir."""
    entries = sorted(index.entries, key=_entry_sort_key)
    needs_v3 = any(e.skip_worktree or e.intent_to_add for e in entries)
    version = 3 if needs_v3 else 2

    parts = [INDEX_SIGNATURE, struct.pack(">II", version, len(entries))]

    for e in entries:
        name_bytes = e.name.encode("utf-8", errors="surrogateescape")
        ext_flags = 0
        if e.skip_worktree:
            ext_flags |= EXT_SKIP_WORKTREE
        if e.intent_to_add:
            ext_flags |= EXT_INTENT_TO_ADD

        flags = min(len(name_bytes), FLAG_NAME_MASK) | ((e.stage & 0x3) << 12)
        if e.assume_valid:
            flags |= FLAG_ASSUME_VALID
        if ext_flags:
            flags |= FLAG_EXTENDED

        head = _ENTRY_HEAD.pack(
            e.ctime[0] & 0xFFFFFFFF,
            e.ctime[1] & 0xFFFFFFFF,
            e.mtime[0] & 0xFFFFFFFF,
            e.mtime[1] & 0xFFFFFFFF,
            e.dev & 0xFFFFFFFF,
            e.ino & 0xFFFFFFFF,
            int(e.mode, 8) & 0xFFFFFFFF,
            e.uid & 0xFFFFFFFF,
            e.gid & 0xFFFFFFFF,
            e.size & 0xFFFFFFFF,
            bytes.fromhex(e.sha),
            flags,
        )
        entry_bytes = head + (struct.pack(">H", ext_flags) if ext_flags else b"") + name_bytes
        # Girdi uzunluğu 8'in katı olana kadar en az 1, en çok 8 adet \0 eklenir.
        pad = 8 - (len(entry_bytes) % 8)
        parts.append(entry_bytes + b"\x00" * pad)

    body = b"".join(parts)
    return body + hashlib.sha1(body).digest()


def index_write(repo: GelRepository, index: GelIndex) -> None:
    """Index'i `.gel/index` dosyasına atomik olarak yazar (sağlama toplamı dahil)."""
    index.entries.sort(key=_entry_sort_key)
    index.version = 3 if any(e.skip_worktree or e.intent_to_add for e in index.entries) else 2
    # Girdiler değiştiğinde eski TREE önbelleği geçersiz olur; git eksik TREE'yi kendi hesaplar.
    index.extensions = []

    raw = index_serialize(index)
    path = index_path(repo)
    tmp_path = path + ".lock"
    try:
        with open(tmp_path, "wb") as f:
            f.write(raw)
        os.replace(tmp_path, path)
    except OSError:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _entry_from_file(
    repo: GelRepository,
    abs_path: str,
    rel_name: str,
    filemode: bool,
    existing_mode: str | None = None,
) -> GelIndexEntry:
    """Diskteki bir dosyayı blob olarak depoya yazar ve GelIndexEntry üretir."""
    st = os.lstat(abs_path)
    if stat.S_ISLNK(st.st_mode):
        data = os.readlink(abs_path).encode("utf-8", errors="surrogateescape")
        mode = "120000"
        size = len(data)
    else:
        try:
            with open(abs_path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise GelError(f"Dosya okunamadı: {rel_name} ({e.strerror})")
        if filemode:
            mode = "100755" if (st.st_mode & 0o111) else "100644"
        else:
            mode = existing_mode if existing_mode in ("100644", "100755") else "100644"
        size = st.st_size

    sha = object_hash(data, b"blob", repo)
    return GelIndexEntry(
        ctime=(st.st_ctime_ns // 1_000_000_000, st.st_ctime_ns % 1_000_000_000),
        mtime=(st.st_mtime_ns // 1_000_000_000, st.st_mtime_ns % 1_000_000_000),
        dev=st.st_dev & 0xFFFFFFFF,
        ino=st.st_ino & 0xFFFFFFFF,
        mode=mode,
        uid=st.st_uid & 0xFFFFFFFF,
        gid=st.st_gid & 0xFFFFFFFF,
        size=size & 0xFFFFFFFF,
        sha=sha,
        name=rel_name,
    )


def index_add(repo: GelRepository, paths: list[str]) -> list[str]:
    """Verilen dosya veya klasörleri blob olarak kaydedip `.gel/index`'i günceller.

    Klasör verildiğinde içindeki tüm dosyalar (`.gel/` hariç) eklenir ve o klasör
    altında önceden takip edilip diskten silinmiş dosyalar index'ten çıkarılır.
    """
    if not paths:
        raise GelError("Eklenecek en az bir dosya veya klasör belirtin")

    worktree = os.path.realpath(repo.worktree)
    cwd = os.path.realpath(".")
    filemode = repo.conf.getboolean("core", "filemode", fallback=False)

    index = index_read(repo)
    # Normal girdileri (stage=0) yol -> girdi sözlüğünde tut, stage!=0 varsa koru
    by_name: dict[str, GelIndexEntry] = {e.name: e for e in index.entries if e.stage == 0}
    other_stages = [e for e in index.entries if e.stage != 0]

    changed: list[str] = []

    def add_single_file(abs_file: str, rel_name: str) -> None:
        # Önceden aynı adda klasör girdileri varsa temizle
        prefix = rel_name + "/"
        for k in [k for k in by_name if k.startswith(prefix)]:
            del by_name[k]
        old = by_name.get(rel_name)
        by_name[rel_name] = _entry_from_file(
            repo, abs_file, rel_name, filemode, existing_mode=old.mode if old else None
        )
        changed.append(rel_name)

    for raw_path in paths:
        raw_abs = os.path.normpath(os.path.join(cwd, raw_path))
        if os.path.islink(raw_abs):
            abs_p = os.path.join(os.path.realpath(os.path.dirname(raw_abs)), os.path.basename(raw_abs))
        else:
            abs_p = os.path.realpath(raw_abs)
        if abs_p != worktree and not abs_p.startswith(worktree + os.sep):
            raise GelError(f"'{raw_path}' depo klasörünün dışında")

        rel = "" if abs_p == worktree else os.path.relpath(abs_p, worktree).replace(os.sep, "/")
        if rel == GEL_DIR or rel.startswith(GEL_DIR + "/"):
            raise GelError(f"'{GEL_DIR}' klasörü index'e eklenemez")

        if os.path.islink(abs_p) or os.path.isfile(abs_p):
            add_single_file(abs_p, rel)
        elif os.path.isdir(abs_p):
            # Önceden aynı adda dosya girdisi varsa temizle
            if rel and rel in by_name:
                del by_name[rel]

            seen_in_dir: set[str] = set()
            ignore_rules = load_ignore_rules(repo)  # .gelignore (Kişi 3)
            for root, dirs, files in os.walk(abs_p):
                dirs[:] = sorted(
                    d for d in dirs if d != GEL_DIR and os.path.join(root, d) != os.path.join(worktree, GEL_DIR)
                )
                for fname in sorted(files):
                    full = os.path.join(root, fname)
                    frel = os.path.relpath(full, worktree).replace(os.sep, "/")
                    if frel not in by_name and is_ignored(ignore_rules, frel):
                        continue  # .gelignore: takip edilmeyen ve görmezden gelinen dosyayı ekleme (Kişi 3)
                    seen_in_dir.add(frel)
                    add_single_file(full, frel)

            # Bu klasör altında önceden index'te olup diskten silinenleri çıkar
            prefix = "" if not rel else rel + "/"
            for k in [k for k in by_name if k.startswith(prefix) and k not in seen_in_dir]:
                del by_name[k]
                changed.append(k)
        else:
            # Diskte yok: index'te varsa silinmeyi stage'le, yoksa hata ver
            if rel in by_name:
                del by_name[rel]
                changed.append(rel)
            else:
                # Klasör silinmiş olabilir (altındaki girdiler index'te duruyorsa)
                prefix = rel + "/"
                removed = [k for k in by_name if k.startswith(prefix)]
                if removed:
                    for k in removed:
                        del by_name[k]
                        changed.append(k)
                else:
                    raise GelError(f"Dosya bulunamadı: '{raw_path}'")

    index.entries = list(by_name.values()) + other_stages
    index_write(repo, index)
    return changed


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
