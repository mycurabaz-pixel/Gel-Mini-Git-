# Adım 8: `gel status`

`gel status` üç yeri ikişerli karşılaştırır ve git ile aynı biçimde yazar:

1. HEAD'in tree'si ↔ index → **Changes to be committed** (staged)
2. index ↔ çalışma klasörü → **Changes not staged for commit**
3. çalışma klasöründe olup index'te olmayanlar → **Untracked files** (`.gelignore` kurallarına uyarak)

> İş bölümü: **Kişi 2** (Hamza). Repoya 8 Aralık'ta (PR #1) girdi. `.gelignore` desteğini Kişi 3 sonradan ekledi.

Kaynaklar: WYAG [8.5 status](https://wyag.thb.lt/#the-status-command) ·
Video: [04:39:10 status](https://www.youtube.com/watch?v=g2cfjDENSyw&t=16750s)

## Deneme

```powershell
cd D:\GelMiniGit\Denemeler\deneme7          # adım 7'nin deposu
gel status                                  # nothing to commit, working tree clean
Set-Content -NoNewline -Path a.txt -Value "değişti`n"
Set-Content -NoNewline -Path yeni.txt -Value "x`n"
gel status                                  # a.txt modified (unstaged), yeni.txt untracked
gel add a.txt
gel status -s                               # "M  a.txt" ve "?? yeni.txt"
git --git-dir=.gel --work-tree=. status -s  # aynısı
```

## Kod nerede

| Dosya | Ne var |
| --- | --- |
| `gel/status.py` | `RepoStatus` (branch, head_sha, staged, unstaged, untracked, `is_clean`), `repo_status`, `is_working_tree_clean`, `format_status`, `format_status_short` |
| `gel/cli.py` | `gel status [-s]` |
| `tests/test_status.py` | 9 test |

## Püf noktalar

- Dosyanın değişip değişmediğine her seferinde içeriğinin SHA'sı hesaplanarak bakılıyor (diske obje yazmadan).
  Git önce boyut/zamana bakar; büyük depolarda gel daha yavaş ama sonuç aynı.
- Yollar komutun çalıştığı klasöre göre yazılıyor.
- `is_working_tree_clean` / `RepoStatus.is_clean` checkout (adım 10) ve pull (Kişi 4) için temizlik kontrolü.
