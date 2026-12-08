"""Conventional Commits kullanan açık kaynak depolardan `(diff, etiket)` veri seti toplama.

Kullanım:
    python3 -m gel.ml.collect --out /tmp/gel_ml_data/dataset.jsonl
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess

from gel.ml.features import LABELS

# Conventional Commits standardını sıkı uygulayan, küçük/orta boy açık kaynak depolar
DEFAULT_REPOS = [
    ("commitizen", "https://github.com/commitizen-tools/commitizen.git", 1400),
    ("pinia", "https://github.com/vuejs/pinia.git", 1400),
    ("vue-router", "https://github.com/vuejs/router.git", 1400),
    ("vite", "https://github.com/vitejs/vite.git", 2000),
    ("angular-cli", "https://github.com/angular/angular-cli.git", 1600),
]

_COMMIT_SEP = "===GEL_ML_COMMIT_END==="
_FIELD_SEP = "===GEL_ML_FIELD==="
_CONVENTIONAL_RE = re.compile(r"^(" + "|".join(LABELS) + r")(?:\([^)]+\))?!?:")

# Kilit/üretilmiş çok gürültülü dosyaları diff'ten atla
_SKIP_FILES = (
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "uv.lock",
)


def _ensure_repo(name: str, url: str, depth: int, workdir: str) -> str:
    target = os.path.join(workdir, name)
    if os.path.isdir(os.path.join(target, ".git")):
        return target
    os.makedirs(workdir, exist_ok=True)
    print(f"[collect] Klonlanıyor: {name} (depth={depth})...")
    subprocess.run(
        ["git", "clone", "--no-checkout", "--depth", str(depth), url, target],
        check=True,
    )
    return target


def _filter_diff(raw_diff: str, max_chars: int = 6000) -> str:
    """Kilit dosyalarını atlayıp diff metnini makul boyutta tutar."""
    blocks = re.split(r"(?=^diff --git )", raw_diff, flags=re.M)
    kept: list[str] = []
    for block in blocks:
        if not block.startswith("diff --git "):
            continue
        first_line = block.splitlines()[0]
        if any(f"/{lock}" in first_line or first_line.endswith(f" {lock}") for lock in _SKIP_FILES):
            continue
        kept.append(block)
    merged = "\n".join(kept).strip()
    return merged[:max_chars]


def extract_from_repo(repo_name: str, repo_dir: str, max_commits: int) -> list[dict]:
    """Bir git deposundan `git log -p` ile etiketli Conventional Commit örnekleri çıkarır."""
    fmt = f"%H{_FIELD_SEP}%s{_FIELD_SEP}"
    cmd = [
        "git",
        "-C",
        repo_dir,
        "log",
        "--no-merges",
        f"-n{max_commits}",
        f"--pretty=format:{_COMMIT_SEP}\n{fmt}",
        "-p",
        "--unified=1",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    raw = proc.stdout.decode("utf-8", errors="replace")

    samples: list[dict] = []
    for chunk in raw.split(_COMMIT_SEP):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split(_FIELD_SEP, 2)
        if len(parts) < 3:
            continue
        sha, subject, rest = parts[0].strip(), parts[1].strip(), parts[2]
        m = _CONVENTIONAL_RE.match(subject.lower())
        if not m:
            continue
        label = m.group(1)
        diff = _filter_diff(rest)
        if not diff:
            continue
        samples.append(
            {
                "repo": repo_name,
                "sha": sha,
                "label": label,
                "subject": subject,
                "diff": diff,
            }
        )
    return samples


def collect_dataset(out_path: str, workdir: str = "/tmp/gel_ml_repos") -> dict:
    """Tüm varsayılan depolardan veri toplayıp JSONL dosyasına yazar."""
    all_samples: list[dict] = []
    per_repo: dict[str, int] = {}

    for name, url, depth in DEFAULT_REPOS:
        repo_dir = _ensure_repo(name, url, depth, workdir)
        samples = extract_from_repo(name, repo_dir, max_commits=depth)
        per_repo[name] = len(samples)
        all_samples.extend(samples)
        print(f"[collect] {name}: {len(samples)} etiketli commit çıkarıldı.")

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for row in all_samples:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    dist = dict(collections.Counter(r["label"] for r in all_samples))
    print(f"[collect] Toplam: {len(all_samples)} örnek -> {out_path}")
    print(f"[collect] Sınıf dağılımı: {dist}")
    return {"total": len(all_samples), "per_repo": per_repo, "distribution": dist}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Conventional Commits veri seti toplayıcı")
    parser.add_argument("--out", default="/tmp/gel_ml_data/dataset.jsonl", help="Çıktı JSONL dosyası")
    parser.add_argument("--workdir", default="/tmp/gel_ml_repos", help="Geçici klonlama klasörü")
    args = parser.parse_args(argv)
    collect_dataset(args.out, workdir=args.workdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
