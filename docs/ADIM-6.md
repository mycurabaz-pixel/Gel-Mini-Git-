# Adım 6: Index okuma ve `gel ls-files`

Bu adımın sonunda gel, git'in staging area'sını (`.gel/index`) okuyabiliyor. `gel ls-files`,
`gel ls-files -s` ve `gel ls-files --debug` gerçek git ile **aynı çıktıyı** veriyor; Türkçe
karakterli dosya adları, alt klasörden çalıştırma ve git'in sürüm 3 index'i (`git add -N`) dahil.

> İş bölümünde bu adım **Kişi 2'nin** (Staging). Okuma tarafı hazır; Kişi 2 bunun üstüne
> adım 7'de index'i **yazmayı** (`index_write`, `gel add`) ve adım 8'de `gel status`'u yazabilir.
> Index'in nasıl okunduğunu görmek için `gel/index.py`'nin başındaki format açıklamasına bakması yeter.

Kaynaklar: WYAG [8.1–8.3](https://wyag.thb.lt/#staging-area) ·
Video: [00:29:53 "Staging Area"](https://www.youtube.com/watch?v=g2cfjDENSyw&t=1793s) ·
Git'in resmi formatı: [index-format](https://git-scm.com/docs/index-format)

## Kurulum

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate
pip install -e .                 # sürüm değiştiği için bir kez
gel --version                    # gel 0.6.0
py -m unittest                   # 99 test, OK (git yoksa 28'i skipped)
```

## Deneme

Index'i şimdilik **git yazıyor** (`gel add` adım 7'de gelecek), gel okuyor.

```powershell
gel init D:\GelMiniGit\Denemeler\deneme6
cd D:\GelMiniGit\Denemeler\deneme6
$g = "--git-dir=.gel", "--work-tree=."

mkdir src | Out-Null
Set-Content -NoNewline -Path a.txt -Value "a`n"
Set-Content -NoNewline -Path src\main.py -Value "print(1)`n"
Set-Content -NoNewline -Path çalışma.md -Value "not`n"
git @g add .                          # git index'i yazdı: .gel\index

gel ls-files                          # dosya listesi (Türkçe ad "\303\247al..." diye tırnaklı)
git @g ls-files                       # aynısı
gel ls-files -s                       # mod, blob SHA'sı, stage, yol
gel cat-file -p <a.txt'nin SHA'sı>    # index'teki blob'un içeriği: a
gel ls-files --debug                  # zaman, boyut, inode... (status bunları kullanacak)

git @g config core.quotepath false
gel ls-files                          # artık çalışma.md düz yazılıyor

cd src
gel ls-files                          # sadece main.py (alt klasöre göre yol)
cd ..

Set-Content -NoNewline -Path yeni.txt -Value "x`n"
git @g add -N yeni.txt                # "eklenecek" işareti: git index'i sürüm 3'e çevirir
gel ls-files -s                       # yeni.txt boş blob SHA'sıyla görünür (e69de29...)
```

Karşılaştırmak için kısayol:

```powershell
Compare-Object (gel ls-files -s) (git @g ls-files -s)   # hiçbir şey yazmazsa aynılar
```

## Dosyalar

| Dosya | Ne değişti | WYAG karşılığı |
| --- | --- | --- |
| `gel/index.py` | **Yeni.** `GelIndexEntry`, `GelIndex`, `index_parse`, `index_read`, `index_to_dict`, `quote_path` | 8.1–8.3 |
| `gel/cli.py` | `gel ls-files [-s] [--debug]` | 8.3 |
| `gel/repository.py` | Config okuma düzeltildi: git ayarları sekmeyle girintili yazar (`git config` sonrası), configparser bunu yanlış okuyordu | — |
| `tests/test_index.py` | **Yeni.** 20 test: format (dolgu, v3, uzantılar, bozuk dosya), tırnaklama, ls-files, git ile birebir | — |
| `tests/test_init.py` | +1 test: girintili config | — |

## Kod nasıl çalışıyor

1. **Index nedir?** Bir sonraki commit'in *düz* listesi: her dosya için tam yol (`src/main.py`),
   blob SHA'sı ve dosyanın o anki bilgileri (mtime, boyut, inode). Tree gibi iç içe değil.
   `git add` bu dosyayı günceller, `git commit` bu listeden tree'leri kurar (adım 4'teki `tree_build`).
2. **Format** (ikili, sayılar big-endian): 12 bayt başlık (`DIRC`, sürüm, girdi sayısı); her girdi
   62 bayt sabit kısım + UTF-8 ad + girdi boyu 8'in katı olana kadar **1 ile 8 arası** `\0`; sonra
   opsiyonel uzantılar (`TREE` vb., gel atlıyor ama saklıyor); en sonda öncesinin SHA-1'i.
3. **`index_parse`** önce son 20 baytı kontrol eder (dosya bozuksa "sağlama toplamı tutmuyor"),
   sonra girdileri `struct` ile okur. `flags` alanından ad uzunluğu, stage ve extended bitleri çıkar.
   Sürüm 3'te extended bitli girdilerde 2 bayt daha vardır (`intent-to-add`, `skip-worktree`).
4. **`index_read(repo)`**: dosya yoksa (hiç `add` yapılmamış) hata değil, boş index döner.
5. **`quote_path`**: git, özel karakterli yolları çift tırnak içinde C tarzı yazar (`\t`, `\"`, `\\`).
   `core.quotepath` açıksa (varsayılan) ASCII olmayan baytlar da sekizlik yazılır:
   `çalışma.md` → `"\303\247al\304\261\305\237ma.md"`. Adım 8'de `status` de bunu kullanacak.
6. **Alt klasör**: `gel ls-files` `src\` içindeyken sadece `src/` altındakileri, `src/`'ye göre yazar.

## Ekip için sözleşme

```python
from gel.index import index_read, index_to_dict, GelIndex, GelIndexEntry

index = index_read(repo)                      # dosya yoksa boş GelIndex()
for e in index.entries:                       # yola göre sıralı
    e.name, e.sha, e.mode, e.size, e.mtime    # "src/main.py", "<blob sha>", "100644", 9, (sn, nsn)

# Kişi 2, status (adım 8): HEAD ile index farkı
head = tree_to_dict(repo, object_find(repo, "HEAD", fmt=b"tree"))
idx = index_to_dict(index)                    # {"src/main.py": "<blob sha>"}
# idx'te olup head'te olmayan -> "new file", farklı SHA -> "modified", ...

# Kişi 2, add (adım 7): YAZMA henüz yok. Eklenecek fonksiyon:
#   index_write(repo, index)  -> başlık + sıralı girdiler + dolgu + SHA-1 (index_parse'ın tersi)
# Kişi 3, commit (adım 7): tree_build(repo, [(e.name, e.mode, e.sha) for e in index.entries])
```

## WYAG'dan farklarımız

- WYAG sadece sürüm 2'yi okuyor; biz 3'ü de okuyoruz (`git add -N` ve sparse checkout bunu yazar).
- WYAG sağlama toplamını kontrol etmiyor; biz bozuk index'te açık hata veriyoruz.
- WYAG uzantıları atlıyor; biz `index.extensions` içinde saklıyoruz (yazarken `TREE`'yi atmak sorun değil, git yeniden hesaplar).
- WYAG `ls-files --verbose` diye kendi çıktısını basıyor; biz git'in `-s` ve `--debug` çıktılarını birebir veriyoruz.
- Yol tırnaklama (`core.quotepath`) ve alt klasörden göreli listeleme WYAG'da yok.
- Sürüm 4 (yol sıkıştırmalı) desteklenmiyor; git bunu sadece `index.version=4` ayarıyla yazar.

## Sıradaki adım

Roadmap'te sıradaki **adım 7: `gel add` (Kişi 2, index yazma) ve `gel commit` (Kişi 3)**.
