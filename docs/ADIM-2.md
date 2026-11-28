# Adım 2: Object deposu, `gel hash-object`, `gel cat-file`

Bu adımın sonunda gel, dosya içeriklerini (blob) gerçek git ile aynı formatta
`.gel/objects/` altına yazıp okuyabiliyor. Git, gel'in yazdığı objeyi okuyor;
gel de git'in yazdığı objeyi okuyor.

Kaynaklar: WYAG [4.1–4.7](https://wyag.thb.lt/#objects) ·
Video [00:29:53 Blobs & GitObject](https://www.youtube.com/watch?v=g2cfjDENSyw&t=1793s)

## Kurulum ve çalıştırma (Windows)

Klasör düzeni:

```
D:\GelMiniGit\
├── gel\          asıl program (her adımda burası güncellenir; .venv de burada)
├── Denemeler\    gel init ile kurulan deneme depoları
├── Step1\        ADIM-1.md
└── Step2\        ADIM-2.md, BAGIMLILIKLAR.md, gel-adim2.zip
```

PowerShell'de:

```powershell
cd D:\GelMiniGit\gel
py -m venv .venv                 # bu klasörde ilk kez: bir kere yeterli
.venv\Scripts\activate
pip install -e .                 # kod bu klasörden çalışsın diye (eski Step1\gel kurulumunun yerine geçer)

gel --version                    # gel 0.2.0 yazmalı

gel init D:\GelMiniGit\Denemeler\deneme2
cd D:\GelMiniGit\Denemeler\deneme2
Set-Content -NoNewline -Path a.txt -Value "merhaba`n"
gel hash-object a.txt            # e995d8e1c89654fd0a6453c2da61fb6e9da262e6
gel hash-object -w a.txt         # aynı SHA, ama artık .gel\objects\e9\95d8... dosyası var
gel cat-file blob e995d8e1c89654fd0a6453c2da61fb6e9da262e6    # merhaba
```

> `echo merhaba > a.txt` kullanmayın: PowerShell 5 dosyayı UTF-16 ve CRLF ile yazar,
> SHA bambaşka çıkar. Yukarıdaki `Set-Content -NoNewline` satırı tam `merhaba\n` yazar.

## Test

`D:\GelMiniGit\gel` klasöründe:

```powershell
py -m unittest -v      # 24 test (8 eski + 16 yeni), sonunda OK
```

Git kurulu değilse 6 git testi "skipped" olur, bu normal.

Elle kontrol (asıl kanıt bu: git ve gel birbirinin objesini okuyor):

```powershell
cd D:\GelMiniGit\Denemeler\deneme2
git --git-dir=.gel cat-file -p e995d8e1c89654fd0a6453c2da61fb6e9da262e6   # merhaba
git --git-dir=.gel hash-object --no-filters a.txt                         # gel ile aynı SHA
git --git-dir=.gel fsck                                                   # hata yok
```

**Windows uyarısı:** `git hash-object`'i her zaman `--no-filters` ile çağırın. Windows'taki
git genelde `core.autocrlf=true` ile kurulur ve CRLF'yi LF'ye çevirip hash'ler; gel ise dosyayı
bayt bayt okur (gerçek git'in `--no-filters` davranışı). Bu fark hata değil, kapsam dışı.

## Dosyalar

| Dosya | Ne değişti | WYAG karşılığı |
| --- | --- | --- |
| `gel/objects.py` | **Yeni.** `GelObject`, `GelBlob`, `OBJECT_TYPES`, `object_path`, `object_read`, `object_write`, `object_hash`, `object_find` | 4.3–4.6 |
| `gel/cli.py` | `cat-file` ve `hash-object` alt komutları, `cmd_cat_file`, `cmd_hash_object`, `write_bytes` | 4.7 |
| `tests/test_objects.py` | **Yeni.** 16 test: format, okuma/yazma, komutlar, git uyumu | — |
| `gel/__init__.py`, `pyproject.toml` | sürüm 0.2.0 | — |

## Kod nasıl çalışıyor

1. **`gel hash-object -w a.txt`** → dosya `"rb"` ile okunur (Windows satır sonlarına dokunmasın
   diye) → `object_hash(veri, b"blob", repo)` → `GelBlob(veri)` oluşturulur → `object_write`.
2. **`object_write`** başlığı ekler: `b"blob 8\0merhaba\n"`. SHA-1 bu baytların üzerinden alınır,
   sonra aynı baytlar zlib ile sıkıştırılıp `.gel/objects/e9/95d8e1...` dosyasına yazılır.
   Dosya zaten varsa yazılmaz (aynı içerik = aynı SHA).
3. **`gel cat-file blob <sha>`** → `object_find` ismi SHA'ya çevirir → `object_read` dosyayı açar,
   zlib'i çözer, başlıktan türü ve boyutu okur, boyutu kontrol eder,
   `OBJECT_TYPES[tür]` sınıfından nesne kurar → `serialize()` çıktısı ham bayt olarak basılır.
4. `-w` olmadan `hash-object` depo aramaz, sadece SHA hesaplar (git de böyle).

## Ekip için sözleşme (bunlara dayanarak kod yazabilirsiniz)

```python
from gel.objects import GelObject, OBJECT_TYPES, object_read, object_write, object_find, object_path

object_read(repo, sha) -> GelObject          # türüne göre GelBlob / (ileride) GelCommit / GelTree
object_write(obj, repo=None) -> sha          # repo=None: sadece hash
object_find(repo, name, fmt=None, follow=True) -> sha
object_path(repo, sha) -> ".gel/objects/ab/cdef..."   # push/fetch obje kopyalarken kullanır
```

**Yeni obje türü eklemek** (adım 3'te Kişi 3, adım 4'te ben):

```python
class GelCommit(GelObject):
    fmt = b"commit"
    def serialize(self) -> bytes: ...
    def deserialize(self, data: bytes) -> None: ...
    def init(self) -> None: ...          # boş nesne için

OBJECT_TYPES[b"commit"] = GelCommit
```

Kaydedilene kadar `cat-file commit ...` "henüz desteklenmiyor" hatası verir; kaydedildiği an
`cat-file` ve `object_read` başka bir değişiklik gerekmeden o türü okur.

**`object_find` şimdilik sadece tam 40 karakterlik SHA kabul ediyor.** Adım 5'te (Kişi 3)
HEAD, dal adı ve kısa SHA eklenecek; imza aynı kalacağı için o gün bütün komutlar otomatik
olarak `gel cat-file blob HEAD` gibi isimleri de anlar.

## WYAG'dan farklarımız

- WYAG `object_read` bilinmeyen tür için genel bir hata verir; biz git'in bildiği ama henüz
  yazmadığımız türler için "henüz desteklenmiyor" diyoruz, ekip neyin eksik olduğunu görsün.
- `object_path(repo, sha)` ayrı bir yardımcı (WYAG bunu iki fonksiyonun içinde tekrar eder);
  push/fetch obje kopyalarken buna ihtiyaç duyacak.
- `hash-object` dosyayı her zaman ikili okur; git'in autocrlf dönüşümünü yapmaz.
- `cat-file` ikili blob'ları da bozmadan basar (`sys.stdout.buffer`).

## Sıradaki adımlar

- **Adım 3 (Kişi 3):** `GelCommit` + kvlm + `gel log`. Artık başlayabilir; tek ihtiyacı bu adımdaki
  `GelObject`, `OBJECT_TYPES`, `object_read`, `object_write`.
- **Adım 4 (ben, Kişi 1):** `GelTree`, tree ayrıştırma/yazma, sıralama kuralı, `gel ls-tree`.
  Kişi 3'ün commit'i (adım 7) ve checkout'u (adım 10), Kişi 2'nin status'u (adım 8) buna bağlı.
