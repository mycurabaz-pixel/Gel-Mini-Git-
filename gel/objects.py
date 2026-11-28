"""Object deposu (blob, ve sonraki adımlarda commit/tree/tag).

WYAG bölüm 4: https://wyag.thb.lt/#objects
- 4.3 GitObject sınıfı      -> GelObject
- 4.4 object_read           -> object_read()
- 4.5 object_write          -> object_write()
- 4.6 blob                  -> GelBlob
- 4.7 cat-file, hash-object -> cli.py içindeki cmd_cat_file / cmd_hash_object
Video: 00:29:53 "Blobs & GitObject"

Disktaki format (gerçek git ile aynı):

    .gel/objects/ab/cdef0123...   (SHA'nın ilk 2 harfi klasör, kalan 38'i dosya adı)
    içerik = zlib( b"<tip> <boyut>\\0<veri>" )

SHA-1, SIKIŞTIRMADAN ÖNCEKİ bu baytlar üzerinden hesaplanır.

Ekip için sözleşme (diğer adımlar bunlara dayanıyor, imzaları değiştirmeyin):
- object_read(repo, sha) -> GelObject
- object_write(obj, repo=None) -> sha   (repo=None ise sadece hash hesaplar)
- object_hash(data, fmt, repo=None) -> sha
- object_find(repo, name, fmt=None, follow=True) -> sha
- Yeni obje türü eklemek: GelObject'ten türet, fmt/serialize/deserialize yaz,
  OBJECT_TYPES sözlüğüne kaydet. (Adım 3: GelCommit, adım 4: GelTree)
"""

from __future__ import annotations

import hashlib
import os
import zlib

from gel.repository import GelError, GelRepository, repo_file, repo_path

# Gerçek git'in tanıdığı bütün türler. Henüz sınıfı yazılmamış olanlar
# OBJECT_TYPES'ta yok; onlar okunurken "henüz desteklenmiyor" hatası alınır.
KNOWN_TYPES = (b"blob", b"commit", b"tree", b"tag")


class GelObject:
    """Bütün obje türlerinin ortak atası.

    Alt sınıflar şunları tanımlar:
      fmt          : b"blob", b"commit", b"tree" veya b"tag"
      serialize()  : nesne -> bayt (diske yazılacak veri, başlık hariç)
      deserialize(): bayt -> nesne
    """

    fmt: bytes = b""

    def __init__(self, data: bytes | None = None):
        if data is not None:
            self.deserialize(data)
        else:
            self.init()

    def serialize(self) -> bytes:
        raise NotImplementedError

    def deserialize(self, data: bytes) -> None:
        raise NotImplementedError

    def init(self) -> None:
        """Boş nesne oluşturulurken çağrılır; gerekirse alt sınıf doldurur."""


class GelBlob(GelObject):
    """Dosya içeriği. Hiçbir yapısı yok: veri olduğu gibi saklanır."""

    fmt = b"blob"

    def init(self) -> None:
        self.blobdata = b""

    def serialize(self) -> bytes:
        return self.blobdata

    def deserialize(self, data: bytes) -> None:
        self.blobdata = data


# tür adı -> sınıf. Adım 3'te b"commit": GelCommit, adım 4'te b"tree": GelTree eklenecek.
OBJECT_TYPES: dict[bytes, type[GelObject]] = {
    b"blob": GelBlob,
}


# --- Yol ---------------------------------------------------------------------


def object_path(repo: GelRepository, sha: str, mkdir: bool = False) -> str:
    """.gel/objects/ab/cdef... yolunu döndürür (dosya olmasa da).

    mkdir=True ise .gel/objects/ab/ klasörünü de oluşturur.
    """
    if mkdir:
        return repo_file(repo, "objects", sha[:2], sha[2:], mkdir=True)
    return repo_path(repo, "objects", sha[:2], sha[2:])


# --- Okuma -------------------------------------------------------------------


def object_read(repo: GelRepository, sha: str) -> GelObject:
    """SHA'sı verilen objeyi diskten okur ve doğru sınıftan bir nesne döndürür."""
    path = object_path(repo, sha)

    if not os.path.isfile(path):
        raise GelError(f"Obje bulunamadı: {sha}")

    with open(path, "rb") as f:
        raw = zlib.decompress(f.read())

    # Başlık: b"<tip> <boyut>\0"
    x = raw.find(b" ")
    y = raw.find(b"\x00", x)
    if x < 0 or y < 0:
        raise GelError(f"Bozuk obje (başlık okunamadı): {sha}")

    fmt = raw[:x]
    size = int(raw[x + 1 : y].decode("ascii"))
    data = raw[y + 1 :]

    if size != len(data):
        raise GelError(f"Bozuk obje {sha}: boyut {size} yazıyor, veri {len(data)} bayt")

    cls = OBJECT_TYPES.get(fmt)
    if cls is None:
        if fmt in KNOWN_TYPES:
            raise GelError(f"'{fmt.decode()}' türü henüz desteklenmiyor: {sha}")
        raise GelError(f"Bilinmeyen obje türü '{fmt.decode(errors='replace')}': {sha}")

    return cls(data)


# --- Yazma -------------------------------------------------------------------


def object_write(obj: GelObject, repo: GelRepository | None = None) -> str:
    """Objenin SHA'sını hesaplar; repo verilmişse diske de yazar. SHA'yı döndürür."""
    data = obj.serialize()
    raw = obj.fmt + b" " + str(len(data)).encode("ascii") + b"\x00" + data
    sha = hashlib.sha1(raw).hexdigest()

    if repo is not None:
        path = object_path(repo, sha, mkdir=True)
        # Aynı içerik = aynı SHA = aynı dosya. Varsa tekrar yazmaya gerek yok.
        # (Git kendi yazdığı objeleri salt-okunur yapar, bu yüzden üstüne yazmak
        # Windows'ta hata da verirdi.)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(zlib.compress(raw))

    return sha


def object_hash(data: bytes, fmt: bytes, repo: GelRepository | None = None) -> str:
    """Ham baytlardan `fmt` türünde obje oluşturur; repo verilmişse yazar."""
    cls = OBJECT_TYPES.get(fmt)
    if cls is None:
        raise GelError(f"'{fmt.decode()}' türü henüz desteklenmiyor")
    return object_write(cls(data), repo)


# --- İsimden SHA bulma -------------------------------------------------------


def object_find(repo: GelRepository, name: str, fmt: bytes | None = None, follow: bool = True) -> str:
    """Bir ismi tam SHA'ya çevirir.

    İsim: tam/kısa SHA, HEAD, dal, etiket, uzak dal (bkz. refs.name_resolve).

    fmt verilirse (ör. b"tree") ve follow=True ise, bulunan obje başka türdeyse
    ona doğru ilerlenir:
        etiket (tag) -> gösterdiği obje
        commit       -> tree
    Böylece `gel ls-tree v1.0` ya da `gel rev-parse --type tree HEAD` çalışır.
    """
    from gel.refs import name_resolve  # refs da repository'ye bağlı; döngü olmasın diye burada

    sha = name_resolve(repo, name)
    if fmt is None:
        return sha

    while True:
        obj = object_read(repo, sha)
        if obj.fmt == fmt:
            return sha
        if not follow:
            raise GelError(f"{sha} bir {fmt.decode()} değil ({obj.fmt.decode()})")
        if obj.fmt == b"tag":
            sha = obj.kvlm[b"object"][0].decode("ascii")
        elif obj.fmt == b"commit" and fmt == b"tree":
            sha = obj.kvlm[b"tree"][0].decode("ascii")
        else:
            raise GelError(f"{name}: {obj.fmt.decode()} türünden {fmt.decode()} türüne geçilemez")
