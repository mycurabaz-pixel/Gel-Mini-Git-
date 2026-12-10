"""`.gelignore`: görmezden gelinecek dosyalar (opsiyonel, Kişi 3).

Deponun kök klasöründeki `.gelignore` dosyası (ve `.gel/info/exclude`), `.gitignore` ile aynı
kuralların sade bir alt kümesini kullanır:

    # yorum satırı
    *.log             her klasördeki .log dosyaları
    build/            "build" adlı klasörler (sondaki / = sadece klasör)
    /notlar.txt       sadece kök klasördeki notlar.txt (başta / ya da ortada / = köke bağlı)
    docs/*.pdf        docs klasöründeki pdf'ler
    **/temp           her seviyedeki "temp"
    !onemli.log       önceki kuralı geri alır (bu dosya görmezden gelinmez)

Sonda eşleşen kural kazanır. Bir klasör görmezden geliniyorsa içindeki her şey de görmezden
gelinir. Görmezden gelme sadece TAKİP EDİLMEYEN dosyaları etkiler: index'te olan bir dosya
`.gelignore`'a yazılsa da takip edilmeye devam eder (git de böyle).

Kullananlar: `gel add <klasör>` (görmezden gelinenleri eklemez), `gel status` (takip edilmeyen
listesinde göstermez), `gel check-ignore`.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from gel.repository import GelRepository, repo_path

IGNORE_FILE = ".gelignore"


@dataclass
class IgnoreRule:
    pattern: str  # kullanıcının yazdığı satır (hata ayıklama için)
    regex: re.Pattern
    negate: bool  # "!" ile başlıyorsa
    dir_only: bool  # "/" ile bitiyorsa
    anchored: bool  # içinde "/" varsa: yol kökten eşleşir; yoksa sadece dosya/klasör adına bakılır


def _glob_to_regex(glob: str) -> str:
    """`*`, `?`, `[...]`, `**` içeren deseni düzenli ifadeye çevirir. `*` "/" ile eşleşmez."""
    out = []
    i = 0
    while i < len(glob):
        c = glob[i]
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")  # sıfır ya da daha çok klasör
            i += 3
        elif glob.startswith("/**", i) and i + 3 == len(glob):
            out.append("/.*")  # klasörün içindeki her şey
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            end = glob.find("]", i + 1)
            if end < 0:
                out.append(re.escape(c))
                i += 1
            else:
                body = glob[i + 1 : end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body + "]")
                i = end + 1
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


def parse_ignore(text: str) -> list[IgnoreRule]:
    rules = []
    for line in text.splitlines():
        line = line.rstrip("\r")
        if not line.strip() or line.startswith("#"):
            continue
        line = line.rstrip(" ")  # sondaki boşluklar sayılmaz
        negate = line.startswith("!")
        if negate:
            line = line[1:]
        if line.startswith("\\"):  # "\#dosya" ya da "\!dosya": kaçış
            line = line[1:]
        dir_only = line.endswith("/")
        line = line.rstrip("/")
        if not line:
            continue
        anchored = "/" in line
        line = line.lstrip("/")
        rules.append(IgnoreRule(line, re.compile(_glob_to_regex(line) + r"\Z"), negate, dir_only, anchored))
    return rules


def load_ignore_rules(repo: GelRepository) -> list[IgnoreRule]:
    """`.gel/info/exclude` + kökteki `.gelignore` kurallarını okur (sonradan gelen kazanır)."""
    rules: list[IgnoreRule] = []
    for path in (repo_path(repo, "info", "exclude"), os.path.join(repo.worktree, IGNORE_FILE)):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                rules.extend(parse_ignore(f.read()))
        except OSError:
            pass
    return rules


def _match(rules: list[IgnoreRule], path: str, is_dir: bool) -> bool | None:
    """Bu tek yol için son eşleşen kuralın kararı: True (görmezden gel), False (!), None (eşleşme yok)."""
    result = None
    name = path.rsplit("/", 1)[-1]
    for rule in rules:
        if rule.dir_only and not is_dir:
            continue
        target = path if rule.anchored else name
        if rule.regex.match(target):
            result = not rule.negate
    return result


def is_ignored(rules: list[IgnoreRule], path: str, is_dir: bool = False) -> bool:
    """Depo içi yol ("src/a.log") görmezden geliniyor mu?

    Üst klasörlerden biri görmezden geliniyorsa yol da görmezden gelinir.
    """
    if not rules:
        return False
    parts = path.split("/")
    for i in range(1, len(parts)):
        if _match(rules, "/".join(parts[:i]), is_dir=True):
            return True
    return bool(_match(rules, path, is_dir))
