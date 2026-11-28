# Adım 4: Tree objesi ve `gel ls-tree`

Bu adımın sonunda gel klasörlerin anlık görüntüsünü (tree) okuyup yazabiliyor.
`gel ls-tree HEAD` ve `gel ls-tree -r HEAD` gerçek git ile **bayt bayt aynı** çıktıyı veriyor.
Gel'in kurduğu tree'ler, `git write-tree`'nin kurduklarıyla aynı SHA'ya sahip.

Bu adım **kritik yol**: Kişi 3'ün commit (7) ve checkout'u (10), Kişi 2'nin status'u (8)
ve Kişi 4'ün `reachable()`'ı buradaki fonksiyonları kullanacak.

Kaynaklar: WYAG [6.1–6.4](https://wyag.thb.lt/#checkout) ·
Video [01:34:59 Commit, Trees](https://www.youtube.com/watch?v=g2cfjDENSyw&t=5699s)

## Kurulum

`.venv` zaten kurulu, tekrar kurmaya gerek yok:

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate
gel --version                    # gel 0.4.0
py -m unittest -v                # 58 test, sonunda OK (git yoksa 16'sı skipped)
```

## Deneme

```powershell
gel init D:\GelMiniGit\Denemeler\deneme4
cd D:\GelMiniGit\Denemeler\deneme4
$g = "--git-dir=.gel", "--work-tree=."

mkdir src\lib
Set-Content -NoNewline -Path a.txt -Value "a`n"
Set-Content -NoNewline -Path a0 -Value "a0`n"
Set-Content -NoNewline -Path src\main.py -Value "print(1)`n"
Set-Content -NoNewline -Path src\lib\x.py -Value "x = 1`n"
git @g add .
git @g commit -m "ağaç"

gel ls-tree HEAD                 # git @g ls-tree HEAD ile aynı
gel ls-tree -r HEAD              # alt klasörlerin içindeki dosyalar, tam yollarıyla
gel cat-file tree HEAD           # ham tree (ikili SHA'lar yüzünden okunmaz görünür, normal)
```

## Dosyalar

| Dosya | Ne değişti | WYAG karşılığı |
| --- | --- | --- |
| `gel/trees.py` | **Yeni.** `GelTreeLeaf`, `GelTree`, `tree_parse`, `tree_serialize`, `tree_sort_key`, `tree_read`, `tree_walk`, `tree_to_dict`, `tree_build`, mod sabitleri | 6.1–6.3 |
| `gel/objects.py` | `object_find(..., fmt=b"tree")` artık commit'ten tree'ye geçiyor | 7.6'nın `follow` kısmı |
| `gel/repository.py` | **`repo_config_write(repo)`** (Kişi 4 için); `repo_create` artık `repo.conf`'u da dolduruyor | — |
| `gel/cli.py` | `gel ls-tree [-r] <tree/commit/HEAD/dal>` | 6.4 |
| `tests/test_tree.py` | **Yeni.** 16 test: format, sıralama, yardımcılar, git ile birebir karşılaştırma | — |

## Kod nasıl çalışıyor

1. **Tree formatı.** Girdiler art arda dizilir: `<mod> <ad>\0<20 bayt SHA>`. Ayırıcı yok; her
   girdinin sonu, `\0`'dan sonraki 20 bayttır. SHA burada metin değil **ham bayt** (`bytes.fromhex`).
2. **Mod.** Okurken 6 haneye tamamlıyoruz (`40000` → `040000`), yazarken baştaki sıfırı atıyoruz.
   Git diske `40000` yazar; `040000` yazarsak SHA tutmaz. (WYAG burada okuduğu `040000`'ı aynen
   geri yazıyor; biz düzelttik.)
3. **Sıralama kuralı** (`tree_sort_key`): girdiler bayt bayt sıralanır, ama klasör adlarının sonuna
   `/` eklenmiş gibi davranılır. `a.txt`, `a/` ve `a0` örneğinde `.` (0x2E) < `/` (0x2F) < `0` (0x30)
   olduğu için sıra **a.txt, a, a0** olur. Düz ada göre sıralasaydık `a, a.txt, a0` çıkardı ve SHA
   git ile tutmazdı. Büyük harf küçükten önce gelir (`B` < `a`).
4. **`gel ls-tree HEAD`** → `object_find(repo, "HEAD", fmt=b"tree")`: HEAD bir commit'i gösteriyor,
   tree istendiği için commit'in `tree` satırına geçiliyor → `tree_walk` girdileri git sırasıyla verir
   → `<mod> <tür> <sha>\t<yol>` basılır. `-r` ile klasörlerin içine girilir ve sadece dosyalar basılır.
5. **`tree_build`** düz bir dosya listesinden (`src/lib/x.py` gibi yollarla) iç içe tree'leri kurar:
   önce en içteki klasörün tree'sini yazar, onun SHA'sını bir üst tree'ye girdi olarak koyar, en son
   kökün SHA'sını döndürür. Test, sonucun `git write-tree` ile aynı olduğunu doğruluyor.

## Ekip için sözleşme

```python
from gel.trees import GelTree, GelTreeLeaf, tree_read, tree_walk, tree_to_dict, tree_build, MODE_FILE
from gel.repository import repo_config_write

# Kişi 2, status (adım 8): HEAD'deki dosyalar
head_files = tree_to_dict(repo, object_find(repo, "HEAD", fmt=b"tree"))   # {"src/main.py": sha, ...}

# Kişi 3, commit (adım 7): index girdilerinden kök tree
tree_sha = tree_build(repo, [(yol, mod, blob_sha) for ... in index])         # yol "/" ile, mod "100644"

# Kişi 3, checkout (adım 10): hedef dalın dosyaları
for yol, mod, blob_sha in tree_walk(repo, commit.tree):                     # sadece dosyalar, tam yol
    ...

# Kişi 4, reachable(): bir tree'nin altındaki bütün objeler
for leaf in tree_read(repo, sha).items:                                     # leaf.mode, leaf.path, leaf.sha, leaf.is_tree
    ...

# Kişi 4, remote add
repo.conf['remote "origin"'] = {"url": "D:/GelMiniGit/merkez"}
repo_config_write(repo)
```

- Yollar her zaman `/` ile, Windows'ta da. Dosya sistemine yazarken `os.path.join(*yol.split("/"))` kullanın.
- `tree_to_dict` ve `tree_walk(recursive=True)` sadece dosyaları verir, klasörleri değil.

## WYAG'dan farklarımız

- Klasör modu yazılırken `40000` (WYAG `040000` geri yazıyor, bu SHA'yı bozar).
- `GelTreeLeaf` bir dataclass; WYAG'daki `GitTreeLeaf` ile aynı alanlar.
- `ls-tree` ayrıca dal adı ve HEAD kabul ediyor (`object_find` sayesinde).
- WYAG'da olmayan yardımcılar: `tree_walk`, `tree_to_dict`, `tree_build` (diğer adımlar için).

## Sıradaki adımlar

Kişi 1'in roadmap'teki çekirdek adımları (1, 2, 4) bitti. Takvime göre sırada:
kod review, hata mesajları, 2. haftada push/pull'a destek. Roadmap'te sıradaki
adım 5 (Kişi 3: ref'ler, `rev-parse`, kısa SHA).
