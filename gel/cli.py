"""Komut satırı arayüzü (CLI).

WYAG bölüm 2: https://wyag.thb.lt/#getting-started
Video: 00:03:01 "Setting up the framework to support CLI input arguments"

Yeni bir komut eklemek için iki şey yapılır:
1. build_parser() içinde alt komutun argümanları tanımlanır.
2. cmd_<komut>(args) fonksiyonu yazılır ve COMMANDS sözlüğüne eklenir.
"""

from __future__ import annotations

import argparse
import os
import sys

from gel import __version__
from gel.commits import format_commit, format_commit_oneline, log_walk
from gel.trees import MODE_TYPES, tree_walk
from gel.objects import KNOWN_TYPES, object_find, object_hash, object_read
from gel.index import index_add, index_read, quote_path
from gel.status import format_status, format_status_short, repo_status
from gel.refs import ref_list
from gel.repository import GelError, repo_create, repo_find
from gel.commits import commit_create
from gel.refs import head_branch, ref_resolve
from gel.branches import branch_create, branch_delete, branch_list
from gel.checkout import checkout, checkout_new_branch
from gel.rm import rm
from gel.tags import tag_create, tag_delete, tag_list
from gel.ignore import is_ignored, load_ignore_rules
from gel.remote import clone, fetch, pull, push, remote_add, remote_list, remote_remove, remote_url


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
    p.add_argument("--bare", action="store_true", help="Çalışma klasörü olmayan merkez depo (push/pull için)")

    # gel cat-file <tür> <obje>          (adım 2)
    p = sub.add_parser("cat-file", help="Bir objenin içeriğini yazdırır")
    p.add_argument("type", metavar="tür", choices=[t.decode() for t in KNOWN_TYPES], help="blob, commit, tree veya tag")
    p.add_argument("object", metavar="obje", help="Gösterilecek obje (SHA, kısa SHA, HEAD, dal, etiket)")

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

    # gel rev-parse [--type tür] <isim>...   (adım 5)
    p = sub.add_parser("rev-parse", help="Bir ismi (HEAD, dal, etiket, kısa SHA) tam SHA'ya çevirir")
    p.add_argument("--type", metavar="tür", choices=[t.decode() for t in KNOWN_TYPES],
                   help="Bu türe kadar takip et (ör. commit'ten tree'ye)")
    p.add_argument("names", metavar="isim", nargs="+", help="Çözülecek isimler; 'HEAD^{tree}' biçimi de olur")

    # gel show-ref [--heads] [--tags]   (adım 5)
    p = sub.add_parser("show-ref", help="Bütün ref'leri SHA'larıyla listeler")
    p.add_argument("--heads", action="store_true", help="Sadece dallar")
    p.add_argument("--tags", action="store_true", help="Sadece etiketler")

    # gel ls-files [-s] [--debug]   (adım 6)
    p = sub.add_parser("ls-files", help="Index'teki (staging) dosyaları listeler")
    p.add_argument("-s", "--stage", action="store_true", help="Mod, SHA ve stage ile birlikte")
    p.add_argument("--debug", action="store_true", help="Her dosyanın zaman, boyut, inode bilgileri")

    # gel add <dosya/klasör>...   (adım 7, Kişi 2)
    p = sub.add_parser("add", help="Dosyaları index'e (staging) ekler")
    p.add_argument("paths", metavar="yol", nargs="+", help="Eklenecek dosya veya klasörler")

    # gel commit (-m <mesaj> | --suggest)   (adım 7 Kişi 3 + ML Kişi 2)
    p = sub.add_parser("commit", help="Index'teki dosyaları yeni bir commit olarak kaydeder")
    g_commit = p.add_mutually_exclusive_group(required=True)
    g_commit.add_argument("-m", dest="message", metavar="mesaj", help="Commit mesajı")
    g_commit.add_argument("--suggest", action="store_true", help="ML modeliyle commit mesajı taslağı öner")

    # gel status [-s]   (adım 8, Kişi 2)
    p = sub.add_parser("status", help="Çalışma klasörü ve index durumunu gösterir")
    p.add_argument("-s", "--short", action="store_true", help="Kısa biçimde listele")

    # gel branch [-d | -D] [ad] [başlangıç]   (adım 9, Kişi 3)
    p = sub.add_parser("branch", help="Dalları listeler, oluşturur veya siler")
    g = p.add_mutually_exclusive_group()
    g.add_argument("-d", dest="delete", action="store_true", help="Dalı sil (birleştirilmişse)")
    g.add_argument("-D", dest="force_delete", action="store_true", help="Dalı her durumda sil")
    p.add_argument("name", metavar="ad", nargs="?", help="Oluşturulacak veya silinecek dal")
    p.add_argument("start", metavar="başlangıç", nargs="?", default="HEAD",
                   help="Yeni dalın başlayacağı commit (varsayılan: HEAD)")

    # gel checkout <dal|commit>  /  gel checkout -b <yeni-dal>   (adım 10, Kişi 3)
    p = sub.add_parser("checkout", help="Başka bir dala (veya commit'e) geçer, çalışma klasörünü günceller")
    p.add_argument("-b", dest="new_branch", action="store_true", help="Bu adla yeni dal aç ve ona geç")
    p.add_argument("target", metavar="dal", help="Geçilecek dal (ya da commit); -b ile yeni dalın adı")

    # gel rm [--cached] [-f] [-r] <yol>...   (opsiyonel, Kişi 3)
    p = sub.add_parser("rm", help="Dosyaları takipten çıkarır (ve diskten siler)")
    p.add_argument("--cached", action="store_true", help="Sadece index'ten çıkar, dosya diskte kalsın")
    p.add_argument("-f", "--force", action="store_true", help="Kaydedilmemiş değişiklik olsa bile sil")
    p.add_argument("-r", dest="recursive", action="store_true", help="Klasörlerin içindekileri de sil")
    p.add_argument("paths", metavar="yol", nargs="+", help="Silinecek dosya veya klasörler")

    # gel tag [-a] [-m mesaj] [ad] [commit]  /  gel tag -d <ad>   (opsiyonel, Kişi 3)
    p = sub.add_parser("tag", help="Etiketleri listeler, oluşturur veya siler")
    p.add_argument("-a", dest="annotated", action="store_true", help="Açıklamalı etiket (-m ile mesaj)")
    p.add_argument("-m", dest="message", metavar="mesaj", help="Etiket mesajı (açıklamalı etiket yapar)")
    p.add_argument("-d", dest="delete", action="store_true", help="Etiketi sil")
    p.add_argument("name", metavar="ad", nargs="?", help="Etiket adı")
    p.add_argument("target", metavar="commit", nargs="?", default="HEAD", help="Etiketlenecek commit (varsayılan: HEAD)")

    # gel check-ignore <yol>...   (opsiyonel .gelignore, Kişi 3)
    p = sub.add_parser("check-ignore", help=".gelignore'a göre görmezden gelinen yolları yazar")
    p.add_argument("paths", metavar="yol", nargs="+", help="Kontrol edilecek yollar")

    # gel remote [-v]  /  gel remote add <ad> <klasör>  /  gel remote remove <ad>   (Kişi 4)
    p = sub.add_parser("remote", help="Uzak depoları listeler, ekler veya siler")
    p.add_argument("-v", "--verbose", action="store_true", help="Adresleriyle birlikte listele")
    rsub = p.add_subparsers(dest="remote_command", metavar="<alt komut>")
    rp = rsub.add_parser("add", help="Yeni uzak depo ekle")
    rp.add_argument("name", metavar="ad", help="Uzak deponun adı (genelde origin)")
    rp.add_argument("url", metavar="klasör", help="Uzak deponun klasörü (ör. D:/GelMiniGit/merkez)")
    rp = rsub.add_parser("remove", aliases=["rm"], help="Uzak depoyu sil")
    rp.add_argument("name", metavar="ad")

    # gel fetch [uzak]   (Kişi 4)
    p = sub.add_parser("fetch", help="Uzak depodaki dalları ve objeleri getirir (yerel dallara dokunmaz)")
    p.add_argument("remote", metavar="uzak", nargs="?", default="origin", help="Varsayılan: origin")

    # gel push [-u] [uzak] [dal]   (Kişi 4)
    p = sub.add_parser("push", help="Dalı uzak depoya gönderir (sadece fast-forward)")
    p.add_argument("-u", "--set-upstream", dest="set_upstream", action="store_true",
                   help="Bu dal bundan sonra o uzak dalı takip etsin")
    p.add_argument("remote", metavar="uzak", nargs="?", help="Varsayılan: takip edilen ya da origin")
    p.add_argument("branch", metavar="dal", nargs="?", help="Varsayılan: şu anki dal")

    # gel pull [uzak] [dal]   (Kişi 4)
    p = sub.add_parser("pull", help="fetch + şu anki dalı fast-forward ile günceller")
    p.add_argument("remote", metavar="uzak", nargs="?", help="Varsayılan: takip edilen ya da origin")
    p.add_argument("branch", metavar="dal", nargs="?", help="Uzaktaki dal (varsayılan: aynı ad)")

    # gel clone <kaynak> [hedef]   (Kişi 4)
    p = sub.add_parser("clone", help="Bir depoyu yeni bir klasöre kopyalar")
    p.add_argument("source", metavar="kaynak", help="Kopyalanacak depo klasörü")
    p.add_argument("target", metavar="hedef", nargs="?", help="Yeni klasör (varsayılan: kaynağın adı)")

    return parser


# --- Komutlar ----------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    repo = repo_create(args.path, bare=args.bare)
    print(f"Boş {'bare ' if args.bare else ''}gel deposu oluşturuldu: {repo.gitdir}")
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
    start = object_find(repo, args.commit, fmt=b"commit")  # etiket verilirse commit'ine geç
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


def cmd_rev_parse(args: argparse.Namespace) -> int:
    repo = repo_find()
    for name in args.names:
        fmt = args.type.encode() if args.type else None
        # git'in "HEAD^{tree}" yazımı: tür ismin içinde
        if name.endswith("}") and "^{" in name:
            name, kind = name[:-1].split("^{", 1)
            fmt = kind.encode()
            if fmt not in KNOWN_TYPES:
                raise GelError(f"Bilinmeyen tür: {kind}")
        print(object_find(repo, name, fmt=fmt))
    return 0


def cmd_show_ref(args: argparse.Namespace) -> int:
    repo = repo_find()
    refs = ref_list(repo)
    if args.heads or args.tags:
        keep = (["refs/heads/"] if args.heads else []) + (["refs/tags/"] if args.tags else [])
        refs = {r: s for r, s in refs.items() if any(r.startswith(k) for k in keep)}
    for ref, sha in refs.items():
        print(f"{sha} {ref}")
    return 0 if refs else 1  # git de ref yoksa 1 ile çıkar


def cmd_ls_files(args: argparse.Namespace) -> int:
    repo = repo_find()
    quotepath = repo.conf.getboolean("core", "quotepath", fallback=True)

    # git gibi: alt klasördeyken sadece o klasörün altındakiler, o klasöre göre yollarla
    here = os.path.relpath(os.path.realpath("."), os.path.realpath(repo.worktree)).replace(os.sep, "/")
    prefix = "" if here == "." else here + "/"

    for e in index_read(repo).entries:
        if not e.name.startswith(prefix):
            continue
        name = quote_path(e.name[len(prefix):], quotepath)
        if args.stage:
            print(f"{e.mode} {e.sha} {e.stage}\t{name}")
        else:
            print(name)
        if args.debug:
            flags = (e.stage << 12) | (0x8000 if e.assume_valid else 0)
            print(f"  ctime: {e.ctime[0]}:{e.ctime[1]}")
            print(f"  mtime: {e.mtime[0]}:{e.mtime[1]}")
            print(f"  dev: {e.dev}\tino: {e.ino}")
            print(f"  uid: {e.uid}\tgid: {e.gid}")
            print(f"  size: {e.size}\tflags: {flags:x}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    repo = repo_find()
    index_add(repo, args.paths)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    repo = repo_find()
    quotepath = repo.conf.getboolean("core", "quotepath", fallback=True)
    st = repo_status(repo)
    cwd = os.getcwd()
    out = (
        format_status_short(repo, st, quotepath=quotepath, cwd=cwd)
        if args.short
        else format_status(repo, st, quotepath=quotepath, cwd=cwd)
    )
    if out:
        print(out)
    return 0


def cmd_commit(args: argparse.Namespace) -> int:
    repo = repo_find()
    message = args.message

    if args.suggest:
        # İzole ML modülü: yalnızca --suggest istendiğinde yüklenir
        from gel.ml.suggest import suggest_commit

        s = suggest_commit(repo)
        alternatives = ", ".join(f"{lbl} %{prob * 100:.0f}" for lbl, prob in s.top_predictions)
        print(f"Önerilen tür: {s.commit_type} ({alternatives})")
        print(f"Önerilen mesaj: {s.message}")
        try:
            answer = input("Onaylamak için Enter, düzenlemek için yeni mesaj yazın (iptal için 'q'): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCommit iptal edildi.")
            return 1
        if answer.lower() in ("q", "iptal"):
            print("Commit iptal edildi.")
            return 1
        message = answer if answer else s.message

    first = ref_resolve(repo, "HEAD") is None  # daha önce hiç commit yoksa bu ilk commit
    sha = commit_create(repo, message)

    # git gibi bir özet satırı: "[main (root-commit) 1a2b3c4] mesajın ilk satırı"
    branch = head_branch(repo) or "detached HEAD"
    root = " (root-commit)" if first else ""
    title = message.strip().split("\n")[0]
    print(f"[{branch}{root} {sha[:7]}] {title}")
    return 0


def cmd_branch(args: argparse.Namespace) -> int:
    repo = repo_find()

    # gel branch -d / -D <ad>
    if args.delete or args.force_delete:
        if not args.name:
            raise GelError("Silinecek dalın adını verin: gel branch -d <ad>")
        sha = branch_delete(repo, args.name, force=args.force_delete)
        print(f"'{args.name}' dalı silindi ({sha[:7]} idi).")
        return 0

    # gel branch <ad> [başlangıç]
    if args.name:
        branch_create(repo, args.name, args.start)
        return 0

    # gel branch: listele (git ile aynı biçim)
    current = head_branch(repo)
    if current is None:  # detached HEAD: git bunu en üstte gösterir
        print(f"* (HEAD detached at {ref_resolve(repo, 'HEAD')[:7]})")
    for name in branch_list(repo):
        print(("* " if name == current else "  ") + name)
    return 0


def cmd_checkout(args: argparse.Namespace) -> int:
    repo = repo_find()
    if args.new_branch:
        print(checkout_new_branch(repo, args.target))
    else:
        print(checkout(repo, args.target))
    return 0


def cmd_rm(args: argparse.Namespace) -> int:
    repo = repo_find()
    for name in rm(repo, args.paths, cached=args.cached, force=args.force, recursive=args.recursive):
        print(f"rm '{name}'")  # git ile aynı çıktı
    return 0


def cmd_tag(args: argparse.Namespace) -> int:
    repo = repo_find()

    if args.delete:
        if not args.name:
            raise GelError("Silinecek etiketin adını verin: gel tag -d <ad>")
        sha = tag_delete(repo, args.name)
        print(f"'{args.name}' etiketi silindi ({sha[:7]} idi).")
        return 0

    if args.name:
        if args.annotated and args.message is None:
            raise GelError("Açıklamalı etiket için mesaj verin: gel tag -a <ad> -m <mesaj>")
        tag_create(repo, args.name, args.target, message=args.message)
        return 0

    if args.annotated or args.message is not None:
        raise GelError("Etiket adı verin: gel tag -a <ad> -m <mesaj>")
    for name in tag_list(repo):
        print(name)
    return 0


def cmd_check_ignore(args: argparse.Namespace) -> int:
    repo = repo_find()
    rules = load_ignore_rules(repo)
    worktree = os.path.realpath(repo.worktree)
    found = False
    for raw in args.paths:
        abs_p = os.path.normpath(os.path.join(os.path.realpath("."), raw))
        if abs_p != worktree and not abs_p.startswith(worktree + os.sep):
            raise GelError(f"'{raw}' depo klasörünün dışında")
        rel = os.path.relpath(abs_p, worktree).replace(os.sep, "/")
        if rel != "." and is_ignored(rules, rel, is_dir=os.path.isdir(abs_p)):
            print(raw)  # git gibi: kullanıcının yazdığı biçimde
            found = True
    return 0 if found else 1  # git de hiçbiri görmezden gelinmiyorsa 1 ile çıkar


def cmd_remote(args: argparse.Namespace) -> int:
    repo = repo_find()
    if args.remote_command == "add":
        remote_add(repo, args.name, args.url)
    elif args.remote_command in ("remove", "rm"):
        remote_remove(repo, args.name)
    else:
        for name, url in remote_list(repo).items():
            if args.verbose:
                print(f"{name}\t{url} (fetch)")
                print(f"{name}\t{url} (push)")
            else:
                print(name)
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    repo = repo_find()
    lines = fetch(repo, args.remote)
    if lines:
        print(f"From {remote_url(repo, args.remote)}")
        print("\n".join(lines))
    return 0


def cmd_push(args: argparse.Namespace) -> int:
    repo = repo_find()
    print("\n".join(push(repo, args.remote, args.branch, set_upstream=args.set_upstream)))
    return 0


def cmd_pull(args: argparse.Namespace) -> int:
    repo = repo_find()
    print("\n".join(pull(repo, args.remote, args.branch)))
    return 0


def cmd_clone(args: argparse.Namespace) -> int:
    _repo, lines = clone(args.source, args.target)
    print("\n".join(lines))
    return 0


COMMANDS = {
    "init": cmd_init,
    "cat-file": cmd_cat_file,
    "hash-object": cmd_hash_object,
    "log": cmd_log,
    "ls-tree": cmd_ls_tree,
    "rev-parse": cmd_rev_parse,
    "show-ref": cmd_show_ref,
    "ls-files": cmd_ls_files,
    "add": cmd_add,
    "status": cmd_status,
    "commit": cmd_commit,
    "branch": cmd_branch,
    "checkout": cmd_checkout,
    "rm": cmd_rm,
    "tag": cmd_tag,
    "check-ignore": cmd_check_ignore,
    "remote": cmd_remote,
    "fetch": cmd_fetch,
    "push": cmd_push,
    "pull": cmd_pull,
    "clone": cmd_clone,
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
