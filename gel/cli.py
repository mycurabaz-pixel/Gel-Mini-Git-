"""Komut satırı arayüzü (CLI).

WYAG bölüm 2: https://wyag.thb.lt/#getting-started
Video: 00:03:01 "Setting up the framework to support CLI input arguments"

Yeni bir komut eklemek için iki şey yapılır:
1. build_parser() içinde alt komutun argümanları tanımlanır.
2. cmd_<komut>(args) fonksiyonu yazılır ve COMMANDS sözlüğüne eklenir.
"""

from __future__ import annotations

import argparse
import sys

from gel import __version__
from gel.commits import format_commit, format_commit_oneline, log_walk
from gel.trees import MODE_TYPES, tree_walk
from gel.objects import KNOWN_TYPES, object_find, object_hash, object_read
from gel.repository import GelError, repo_create, repo_find


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gel", description="gel: mini git")
    parser.add_argument("--version", action="version", version=f"gel {__version__}")

    sub = parser.add_subparsers(title="Komutlar", dest="command", metavar="<komut>")
    sub.required = True

    # gel init [path]
    p = sub.add_parser("init", help="Yeni, boş bir depo oluşturur")
    p.add_argument(
        "path",
        metavar="klasör",
        nargs="?",
        default=".",
        help="Deponun oluşturulacağı klasör (varsayılan: bulunduğunuz klasör)",
    )

    # gel cat-file <tür> <obje>          (adım 2)
    p = sub.add_parser("cat-file", help="Bir objenin içeriğini yazdırır")
    p.add_argument("type", metavar="tür", choices=[t.decode() for t in KNOWN_TYPES], help="blob, commit, tree veya tag")
    p.add_argument("object", metavar="obje", help="Gösterilecek obje (SHA)")

    # gel hash-object [-w] [-t tür] <dosya>   (adım 2)
    p = sub.add_parser("hash-object", help="Dosyanın SHA'sını hesaplar, -w ile depoya yazar")
    p.add_argument("-t", dest="type", metavar="tür", choices=[t.decode() for t in KNOWN_TYPES], default="blob", help="Obje türü (varsayılan: blob)")
    p.add_argument("-w", dest="write", action="store_true", help="Objeyi depoya gerçekten yaz")
    p.add_argument("path", metavar="dosya", help="Okunacak dosya")

    # gel log [--oneline] [commit]   (adım 3)
    p = sub.add_parser("log", help="Commit geçmişini listeler")
    p.add_argument("commit", nargs="?", default="HEAD", help="Başlangıç commit'i (varsayılan: HEAD)")
    p.add_argument("--oneline", action="store_true", help="Her commit için tek satır")

    # gel ls-tree [-r] <tree-ish>   (adım 4)
    p = sub.add_parser("ls-tree", help="Bir tree'nin içeriğini listeler")
    p.add_argument("-r", dest="recursive", action="store_true", help="Alt klasörlerin içine de gir")
    p.add_argument("tree", help="Tree, commit, HEAD veya dal adı")

    # Sonraki adımlar buraya eklenecek:
    # rev-parse (adım 5), ls-files (adım 6), add, commit (adım 7),
    # status (adım 8), branch (adım 9), checkout (adım 10)

    return parser


# --- Komutlar ----------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    repo = repo_create(args.path)
    print(f"Boş gel deposu oluşturuldu: {repo.gitdir}")
    return 0


def write_bytes(data: bytes) -> None:
    """Ham baytları stdout'a yazar (blob ikili dosya da olabilir).

    Testlerde stdout bir StringIO olduğu için .buffer yoktur; o zaman metne çeviririz.
    """
    out = sys.stdout
    if hasattr(out, "buffer"):
        out.flush()
        out.buffer.write(data)
        out.buffer.flush()
    else:
        out.write(data.decode("utf-8", errors="replace"))


def cmd_cat_file(args: argparse.Namespace) -> int:
    repo = repo_find()
    fmt = args.type.encode()
    obj = object_read(repo, object_find(repo, args.object, fmt=fmt))
    if obj.fmt != fmt:
        raise GelError(f"Obje '{obj.fmt.decode()}' türünde, '{args.type}' değil")
    write_bytes(obj.serialize())
    return 0


def cmd_hash_object(args: argparse.Namespace) -> int:
    # -w yoksa depo gerekmez (git de böyle): sadece hash hesaplanır.
    repo = repo_find() if args.write else None
    try:
        # "rb": Windows'ta satır sonları (CRLF) değiştirilmesin, bayt bayt okunsun.
        with open(args.path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise GelError(f"Dosya okunamadı: {args.path} ({e.strerror})")
    print(object_hash(data, args.type.encode(), repo))
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    repo = repo_find()
    start = object_find(repo, args.commit)
    parts = []
    for sha, c in log_walk(repo, start):
        parts.append(format_commit_oneline(sha, c) if args.oneline else format_commit(sha, c))
    print(("\n" if args.oneline else "\n\n").join(parts))
    return 0


def cmd_ls_tree(args: argparse.Namespace) -> int:
    repo = repo_find()
    sha = object_find(repo, args.tree, fmt=b"tree")
    for path, mode, item_sha in tree_walk(repo, sha, recursive=args.recursive):
        print(f"{mode} {MODE_TYPES.get(mode, 'blob')} {item_sha}\t{path}")
    return 0


COMMANDS = {
    "init": cmd_init,
    "cat-file": cmd_cat_file,
    "hash-object": cmd_hash_object,
    "log": cmd_log,
    "ls-tree": cmd_ls_tree,
}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except GelError as e:
        print(f"gel: hata: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
