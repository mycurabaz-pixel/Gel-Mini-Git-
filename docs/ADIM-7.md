# Adım 7: Index yazma, `gel add` ve `gel commit`

Bu adımla gel kendi başına kayıt alabiliyor: `gel init → gel add → gel commit → gel log` zinciri
gerçek git'e hiç ihtiyaç duymadan çalışıyor. gel'in yazdığı index ve commit'leri git hatasız okuyor.

> İş bölümü: `add` ve index yazma **Kişi 2** (Hamza), `commit` **Kişi 3** (Selim).
> Kod repoya 29 Kasım (commit) ve 8 Aralık (add, PR #1) tarihlerinde girdi.

Kaynaklar: WYAG [8.4 index yazma, 8.6 add, 9 commit](https://wyag.thb.lt/#staging-area) ·
Video: [00:29:53 Staging Area](https://www.youtube.com/watch?v=g2cfjDENSyw&t=1793s),
[01:34:59 Commit, Trees](https://www.youtube.com/watch?v=g2cfjDENSyw&t=5699s)

## Deneme

```powershell
gel init D:\GelMiniGit\Denemeler\deneme7
cd D:\GelMiniGit\Denemeler\deneme7
git config --global user.name    # gel kimliği buradan (ya da .gel\config [user]) okur
Set-Content -NoNewline -Path a.txt -Value "merhaba`n"
mkdir src | Out-Null
Set-Content -NoNewline -Path src\main.py -Value "print(1)`n"
gel add .                         # klasör de olur
gel ls-files -s                   # index'te iki dosya
gel commit -m "ilk kayıt"         # [main (root-commit) 1a2b3c4] ilk kayıt
Set-Content -NoNewline -Path a.txt -Value "merhaba dunya`n"
gel add a.txt
gel commit -m "ikinci"
gel log --oneline
git --git-dir=.gel fsck           # boş çıktı = sağlam
```

## Kod nerede

| Dosya | Ne eklendi |
| --- | --- |
| `gel/index.py` (Kişi 2) | `index_serialize` (git uyumlu ikili format, v2/v3, sağlama toplamı), `index_write` (önce `.gel/index.lock`, sonra yeniden adlandırma), `_entry_from_file` (dosyayı blob yazıp girdi üretir), `index_add` |
| `gel/commits.py` (Kişi 3) | `read_user_identity` (önce `.gel/config [user]`, sonra `~/.gitconfig`), `make_signature`, `commit_create`, `is_ancestor` (adım 9 ve Kişi 4 de kullanıyor) |
| `gel/cli.py` | `gel add <yol>...`, `gel commit -m <mesaj>` (ve ML için `--suggest`) |
| `tests/test_add.py`, `tests/test_commit.py` | 14 + 7 test, sonuçlar gerçek git'e kontrol ettiriliyor |

## Nasıl çalışıyor

1. **add:** her dosya `object_hash(..., b"blob", repo)` ile depoya yazılır; index girdisine SHA, mod,
   boyut, zamanlar konur. Klasör verilirse içindekiler eklenir, o klasörde diskten silinmiş dosyalar
   index'ten çıkarılır. Index yola göre (UTF-8 bayt sırası) sıralı yazılır.
2. **commit:** index → `tree_build` ile iç içe tree'ler → parent = HEAD'in commit'i → `author`,
   `committer`, mesaj → `object_write` → dal (`refs/heads/<dal>`) yeni SHA'ya ilerletilir.
   Index son commit ile aynıysa "Kaydedilecek değişiklik yok" hatası verir.

## Püf noktalar

- Index yazılırken önce `.lock` dosyasına yazılıyor; yarıda kesilirse eski index bozulmuyor.
- Commit'te alan sırası önemli (`tree`, `parent`, `author`, `committer`, boş satır, mesaj); yoksa SHA git ile tutmaz.
- `gel commit`, `GIT_AUTHOR_NAME` gibi ortam değişkenlerini okumuyor; kimlik yalnızca config dosyalarından.
