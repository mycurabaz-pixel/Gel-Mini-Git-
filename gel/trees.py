"""Tree objesi: bir klasörün anlık görüntüsü.

WYAG bölüm 6: https://wyag.thb.lt/#checkout
- 6.1–6.2 tree ayrıştırma   -> tree_parse()
- 6.3 tree yazma + sıralama -> tree_serialize(), tree_sort_key()
- 6.4 ls-tree               -> cli.cmd_ls_tree
Video: 01:34:59 "Commit, Trees"

Bir tree objesinin verisi (başlık hariç) art arda dizilmiş girdilerdir:

    <mod> <ad>\\0<20 baytlık ham SHA>
    100644 a.txt\\0<20 bayt>
    40000 src\\0<20 bayt>           <- klasör: başka bir tree; mod "40000" (başında 0 YOK)

SHA burada 40 karakterlik metin değil, 20 baytlık ikili değerdir.

Modlar:
    100644 normal dosya    100755 çalıştırılabilir dosya    120000 sembolik link
    040000 klasör (tree)   160000 submodule (commit)

Yollar her zaman "/" ile ayrılır, Windows'ta da (git'in kuralı).
"""

from __future__ import annotations

from dataclasses import dataclass

from gel.objects import OBJECT_TYPES, GelObject, object_read, object_write
from gel.repository import GelError, GelRepository

MODE_TREE = "040000"
MODE_FILE = "100644"
MODE_EXEC = "100755"
MODE_LINK = "120000"
MODE_COMMIT = "160000"

# mod -> ls-tree'deki tür adı
MODE_TYPES = {MODE_TREE: "tree", MODE_FILE: "blob", MODE_EXEC: "blob", MODE_LINK: "blob", MODE_COMMIT: "commit"}


@dataclass
class GelTreeLeaf:
    """Tree'deki bir girdi. mode her zaman 6 hane ("040000", "100644")."""

    mode: str
    path: str  # sadece ad, "/" içermez ("src", "a.txt")
    sha: str

    @property
    def is_tree(self) -> bool:
        return self.mode == MODE_TREE


# --- Ayrıştırma --------------------------------------------------------------


def tree_parse(raw: bytes) -> list[GelTreeLeaf]:
    items = []
    pos = 0
    while pos < len(raw):
        spc = raw.find(b" ", pos)
        nul = raw.find(b"\x00", spc)
        if spc < 0 or nul < 0 or nul + 21 > len(raw):
            raise GelError("Bozuk tree objesi")

        mode = raw[pos:spc].decode("ascii").rjust(6, "0")  # "40000" -> "040000"
        path = raw[spc + 1 : nul].decode("utf-8", errors="surrogateescape")
        sha = raw[nul + 1 : nul + 21].hex()

        items.append(GelTreeLeaf(mode, path, sha))
        pos = nul + 21
    return items


# --- Yazma -------------------------------------------------------------------


def tree_sort_key(leaf: GelTreeLeaf) -> bytes:
    """Git'in sıralama kuralı: klasör adları sonunda "/" varmış gibi sıralanır.

    Örnek: "a.txt" ve "a" klasörü. "/" (0x2F) "." (0x2E)'dan büyük olduğu için
    sıra: a.txt, a/   (düz ada göre sıralasaydık a, a.txt olurdu ve SHA tutmazdı).
    Karşılaştırma bayt bayt yapılır (UTF-8), harf büyüklüğüne duyarlı.
    """
    name = leaf.path.encode("utf-8", errors="surrogateescape")
    return name + b"/" if leaf.is_tree else name


def tree_serialize(items: list[GelTreeLeaf]) -> bytes:
    ret = b""
    for leaf in sorted(items, key=tree_sort_key):
        mode = leaf.mode.lstrip("0").encode("ascii")  # git "040000" değil "40000" yazar
        ret += mode + b" " + leaf.path.encode("utf-8", errors="surrogateescape") + b"\x00" + bytes.fromhex(leaf.sha)
    return ret


# --- Tree objesi -------------------------------------------------------------


class GelTree(GelObject):
    fmt = b"tree"

    def init(self) -> None:
        self.items: list[GelTreeLeaf] = []

    def serialize(self) -> bytes:
        return tree_serialize(self.items)

    def deserialize(self, data: bytes) -> None:
        self.items = tree_parse(data)


OBJECT_TYPES[b"tree"] = GelTree


def tree_read(repo: GelRepository, sha: str) -> GelTree:
    obj = object_read(repo, sha)
    if not isinstance(obj, GelTree):
        raise GelError(f"{sha} bir tree değil ({obj.fmt.decode()})")
    return obj


# --- Ekip için yardımcılar ---------------------------------------------------


def tree_walk(repo: GelRepository, sha: str, prefix: str = "", recursive: bool = True):
    """Tree'yi gezer, her girdi için (tam_yol, mode, sha) verir.

    recursive=True ise klasörlerin İÇİNE girer ve sadece dosyaları verir
    (`git ls-tree -r` gibi). False ise sadece bu seviyedeki girdileri verir.
    Sıra git'in sırasıdır.
    """
    for leaf in sorted(tree_read(repo, sha).items, key=tree_sort_key):
        full = f"{prefix}{leaf.path}"
        if recursive and leaf.is_tree:
            yield from tree_walk(repo, leaf.sha, full + "/", recursive=True)
        else:
            yield full, leaf.mode, leaf.sha


def tree_to_dict(repo: GelRepository, sha: str) -> dict[str, str]:
    """Tree'yi düz bir sözlüğe açar: {"src/main.py": "<blob sha>", ...}

    status (Kişi 2, HEAD ile index'i karşılaştırma) ve checkout (Kişi 3) bunu kullanır.
    """
    return {path: blob for path, _, blob in tree_walk(repo, sha)}


def tree_build(repo: GelRepository | None, entries: list[tuple[str, str, str]]) -> str:
    """Düz girdilerden (yol, mode, blob_sha) iç içe tree'leri kurar, yazar, kök SHA'yı döndürür.

    Örnek: [("a.txt", "100644", sha1), ("src/main.py", "100644", sha2)]
      -> src için bir tree, kök için bir tree yazılır.
    commit (adım 7, Kişi 3) index girdilerini bununla tree'ye çevirir.
    repo=None ise sadece SHA hesaplanır, diske yazılmaz.
    """
    files: list[GelTreeLeaf] = []
    subdirs: dict[str, list[tuple[str, str, str]]] = {}

    for path, mode, sha in entries:
        if "/" in path:
            head, rest = path.split("/", 1)
            subdirs.setdefault(head, []).append((rest, mode, sha))
        else:
            files.append(GelTreeLeaf(mode, path, sha))

    tree = GelTree()
    tree.items = files
    for name, sub in subdirs.items():
        tree.items.append(GelTreeLeaf(MODE_TREE, name, tree_build(repo, sub)))
    return object_write(tree, repo)
