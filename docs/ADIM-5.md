# Adım 5: Ref'ler, `gel rev-parse` ve `gel show-ref`

Bu adımın sonunda gel her yerde git'in anladığı isimleri anlıyor: `HEAD`, dal adı, etiket,
uzak dal (`origin/main`), kısa SHA (`a1b2c3d`) ve `HEAD^{tree}` yazımı. `gel rev-parse` ve
`gel show-ref` gerçek git ile **aynı çıktıyı** veriyor, `git gc` sonrası `packed-refs`'e
taşınmış ref'ler dahil.

> İş bölümünde bu adım **Kişi 3'ün** (Geçmiş). Kod hazır; Kişi 3 bunun üstüne adım 9
> (`gel branch`) ve adım 7'nin commit kısmını yazabilir. `ref_create`, `head_set_branch`
> gibi yazma fonksiyonları da onlar için eklendi.

Kaynaklar: WYAG [7.1](https://wyag.thb.lt/#cmd-show-ref), [7.5–7.6](https://wyag.thb.lt/#branches) ·
Videoda ayrı bölüm yok (branch bölümünde kullanılıyor: [04:15:13](https://www.youtube.com/watch?v=g2cfjDENSyw&t=15313s))

## Kodları nasıl test edersin (bu ve sonraki bütün adımlar için)

Her adımda üç tür kontrol var. Sırayla yap; üçü de geçiyorsa adım bitmiş demektir.

**1. Otomatik testler (en önemlisi).** Her şey hâlâ çalışıyor mu?

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate          # satırın başında (.venv) görünmeli
py -m unittest                  # kısa: sonda "OK" yazmalı
py -m unittest -v               # uzun: her testin adı ve "ok"
py -m unittest tests.test_refs  # sadece bir dosyanın testleri
py -m unittest tests.test_refs.KomutTest.test_rev_parse   # tek bir test
```

- `OK` yerine `FAILED (failures=1)` görürsen, hemen üstünde hangi testin neden kırıldığı yazar
  (`AssertionError: beklenen != gelen`). O mesajı buraya yapıştırman yeterli.
- `skipped` sayısı git kuruluysa 0 olmalı. Git yoksa git'le karşılaştıran testler atlanır.
- Test dosyaları `tests\test_<konu>.py`. Her adım kendi dosyasını ekliyor, eskiler hep çalışmaya devam ediyor.
  Yani yeni bir adım eski bir şeyi bozarsa hemen görürsün.

**2. Elle deneme (komut gerçekten istediğin şeyi yapıyor mu?).** `Denemeler` altında yeni bir depo kur,
ADIM-N.md'deki "Deneme" bölümündeki komutları sırayla çalıştır.

**3. Gerçek git ile karşılaştırma (format doğru mu?).** Aynı depoda aynı komutu git'e de sor:

```powershell
$g = "--git-dir=.gel", "--work-tree=."
gel rev-parse HEAD
git @g rev-parse HEAD           # ikisi aynı olmalı
git @g fsck                     # gel'in yazdığı objelerde hata var mı (boşsa temiz)
```

İki çıktıyı göz kararı değil, birebir karşılaştırmak için:

```powershell
gel show-ref > gel.txt; git @g show-ref > git.txt; Compare-Object (cat gel.txt) (cat git.txt)
# hiçbir şey yazmazsa aynılar
```

**Kod değiştirdikten sonra** tekrar `pip install -e .` yapmana gerek yok (`-e` sayesinde `gel`
komutu doğrudan `D:\GelMiniGit\gel` klasöründeki kodu çalıştırır). Sadece yeni terminal açtıysan
`.venv\Scripts\activate`'ı tekrar yaz.

## Kurulum

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate
gel --version                    # gel 0.5.0
py -m unittest                   # 78 test, OK (git yoksa 21'i skipped)
```

## Deneme

```powershell
gel init D:\GelMiniGit\Denemeler\deneme5
cd D:\GelMiniGit\Denemeler\deneme5
$g = "--git-dir=.gel", "--work-tree=."

Set-Content -NoNewline -Path a.txt -Value "a`n"
git @g add a.txt
git @g commit -m "bir"
git @g tag v1.0 -a -m "ilk sürüm"     # açıklamalı etiket
git @g branch yan
Set-Content -NoNewline -Path a.txt -Value "b`n"
git @g commit -a -m "iki"

gel show-ref                          # bütün dallar ve etiketler
gel rev-parse HEAD main yan v1.0      # her biri için tam SHA
gel rev-parse "v1.0^{commit}"         # etiketin gösterdiği commit (tırnak şart, PowerShell {} sever)
gel rev-parse "HEAD^{tree}"           # HEAD'in tree'si
gel log --oneline                     # buradaki 7 harflik SHA'yı kopyala:
gel cat-file commit <7 harf>          # artık kısa SHA da çalışıyor
gel ls-tree yan                       # dal adıyla
git @g pack-refs --all                # ref'leri tek dosyaya topla (git gc de bunu yapar)
gel show-ref                          # hâlâ aynı liste
```

## Dosyalar

| Dosya | Ne değişti | WYAG karşılığı |
| --- | --- | --- |
| `gel/refs.py` | Genişledi: `packed_refs`, `ref_list`, `ref_create`, `ref_delete`, `head_set_branch`, `head_detach`, `short_sha_candidates`, `name_resolve` | 7.1, 7.5, 7.6 |
| `gel/objects.py` | `object_find` isim çözmeyi `name_resolve`'a bıraktı; etiketten objeye de geçiyor | 7.6 |
| `gel/commits.py` | `GelTag` (açıklamalı etiket objesi, kvlm) | 7.2–7.3 |
| `gel/cli.py` | `gel rev-parse [--type tür] isim...`, `gel show-ref [--heads] [--tags]`; `log` etiketi commit'ine çeviriyor | 7.1, 7.6 |
| `tests/test_refs.py` | **Yeni.** 20 test: ref yazma/okuma, packed-refs, isimler, kısa SHA, belirsizlik, etiketler, git ile birebir | — |

## Kod nasıl çalışıyor

1. **`name_resolve(repo, "yan")`** isimleri git'in sırasıyla dener: tam SHA → `HEAD` →
   `refs/yan`, `refs/tags/yan`, `refs/heads/yan`, `refs/remotes/yan`, `refs/remotes/yan/HEAD` →
   kısa SHA. İlk bulunan kazanır. Bu yüzden aynı adlı bir etiket ve dal varsa etiket önce gelir
   (git de böyle).
2. **Kısa SHA**: en az 4 karakter. `.gel/objects/a1/` klasöründe `b2c3...` ile başlayan dosyalara bakılır.
   Birden fazla eşleşme varsa hepsini listeleyen bir hata verilir.
3. **`ref_resolve`** önce loose dosyaya (`.gel/refs/heads/yan`) bakar, yoksa `.gel/packed-refs`'e.
   `ref: ...` satırlarını takip eder.
4. **Etiketler**: hafif etiket sadece bir ref'tir (commit SHA'sını gösterir). Açıklamalı etiket ise
   kendi objesidir (`GelTag`): `object`, `type`, `tag`, `tagger` satırları ve mesaj. Format commit'le
   aynı kvlm olduğu için `GelTag`, `GelCommit`'ten türedi.
5. **`object_find(..., fmt=b"commit")`** etiket → commit, `fmt=b"tree"` etiket → commit → tree diye
   ilerler. `gel rev-parse "v1.0^{tree}"` bunu kullanır.

## Ekip için sözleşme

```python
from gel.refs import ref_resolve, ref_list, ref_create, ref_delete, head_branch, head_set_branch, head_detach

# Kişi 3, commit (adım 7): dalı ilerlet
dal = head_branch(repo)                       # "main" ya da None (detached)
ref_create(repo, f"refs/heads/{dal}", yeni_commit_sha) if dal else head_detach(repo, yeni_commit_sha)

# Kişi 3, branch (adım 9)
ref_list(repo, "refs/heads")                  # {"refs/heads/main": sha, ...}  listelemek için
ref_create(repo, "refs/heads/yeni", object_find(repo, "HEAD"))
ref_delete(repo, "refs/heads/eski")           # -d

# Kişi 3, checkout (adım 10)
head_set_branch(repo, "yan")

# Kişi 4, fetch/push
ref_create(repo, "refs/remotes/origin/main", sha)
ref_list(uzak_repo, "refs/heads")             # uzaktaki dallar
```

## WYAG'dan farklarımız

- WYAG `packed-refs` okumuyor; biz okuyoruz (git `clone` ve `gc` sonrası ref'ler orada).
- WYAG `show-ref` sembolik ref'leri farklı basıyor; biz `git show-ref` ile aynı çıktıyı veriyoruz.
- `rev-parse --wyag-type` yerine `--type`, ayrıca git'in `isim^{tür}` yazımı.
- İsim çözme sırası git'inkiyle aynı (WYAG tüm adayları toplayıp birden fazlaysa hata veriyor).
- `HEAD~2`, `HEAD^` gibi yazımlar yok (kapsam dışı).

## Sıradaki adım

Roadmap'te sıradaki **adım 6 (Kişi 2): index okuma (v2 formatı) ve `gel ls-files`**.
