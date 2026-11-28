# Adım 3: Commit objesi ve `gel log`

Bu adımın sonunda gel, commit objelerini okuyup yazabiliyor ve `gel log`
gerçek `git log` ile **bayt bayt aynı** çıktıyı veriyor (merge commit'ler dahil).

> İş bölümünde bu adım Kişi 3'ün (Geçmiş). Kod hazır; Kişi 3 bunu okuyup üstüne
> adım 5 (ref'ler, `rev-parse`) ve adım 7'nin commit kısmını yazabilir.

Kaynaklar: WYAG [5.1–5.4](https://wyag.thb.lt/#org361c59c) ·
Video [04:27:55 log](https://www.youtube.com/watch?v=g2cfjDENSyw&t=16075s)

## Kurulum

Adım 2'de `D:\GelMiniGit\gel` içinde `.venv` kurduysanız tekrar kurmaya gerek yok
(`pip install -e .` ile kurulduğu için kod değişince komut da güncellenir):

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate
gel --version                    # gel 0.3.0
py -m unittest -v                # 42 test, sonunda OK (git yoksa 11'i skipped)
```

## Deneme

`gel commit` henüz yok (adım 7), bu yüzden commit'leri gerçek git ile atıp
`gel log` ile okuyoruz. Bu zaten roadmap'teki "bitti sayılır" ölçütü:

```powershell
gel init D:\GelMiniGit\Denemeler\deneme3
cd D:\GelMiniGit\Denemeler\deneme3
$g = "--git-dir=.gel", "--work-tree=."

Set-Content -NoNewline -Path a.txt -Value "merhaba`n"
git @g add a.txt
git @g commit -m "ilk commit"
Set-Content -NoNewline -Path a.txt -Value "merhaba dunya`n"
git @g commit -a -m "ikinci commit"

gel log                          # git @g log ile aynı olmalı
gel log --oneline
git @g log                       # karşılaştırın
gel cat-file commit <log'daki bir SHA>   # commit'in ham içeriği
gel log main                     # dal adıyla da çalışır
```

Git "Please tell me who you are" derse bir kere şunu çalıştırın:
`git config --global user.name "Adınız"` ve `git config --global user.email "siz@ornek.com"`.

## Dosyalar

| Dosya | Ne değişti | WYAG karşılığı |
| --- | --- | --- |
| `gel/commits.py` | **Yeni.** `kvlm_parse`, `kvlm_serialize`, `GelCommit` (`.tree`, `.parents`, `.message`), `log_walk`, `format_commit`, `format_git_date` | 5.1–5.4 |
| `gel/refs.py` | **Yeni, küçük.** `ref_resolve` (HEAD'i ve `ref:` zincirini takip eder), `head_branch` | 7.1'in okuma kısmı |
| `gel/objects.py` | `object_find` artık `HEAD` ve dal adını da anlıyor | 7.6'nın bir kısmı |
| `gel/cli.py` | `gel log [--oneline] [commit]` | 5.4 |
| `tests/test_log.py` | **Yeni.** 18 test: kvlm, tarih, HEAD, log, git ile birebir karşılaştırma | — |

## Kod nasıl çalışıyor

1. **Commit = kvlm.** Commit objesinin verisi `anahtar değer` satırları, bir boş satır ve mesaj.
   `kvlm_parse` bunu sözlüğe çevirir: `{b"tree": [..], b"parent": [..], b"author": [..], None: mesaj}`.
   - Değerler **her zaman liste**: merge commit'te birden fazla `parent` var.
   - Başında boşluk olan satır bir önceki değerin devamı (ör. `gpgsig` imzası). Okurken bu boşluk
     atılır, yazarken geri eklenir.
   - Sözlük ekleme sırasını korur, `kvlm_serialize` aynı sırayla yazar. Böylece okuyup geri yazınca
     **aynı bayt, aynı SHA** çıkar (test: `test_git_commitini_bayt_bayt_geri_yazar`).
2. **`GelCommit`** adım 2'deki sözleşmeyle eklendi: `GelObject`'ten türedi ve
   `OBJECT_TYPES[b"commit"] = GelCommit` ile kaydedildi. Bu yüzden `gel cat-file commit <sha>`
   başka hiçbir değişiklik olmadan çalışmaya başladı.
3. **`gel log`** → `object_find(repo, "HEAD")` → `ref_resolve`: `.gel/HEAD` içinde
   `ref: refs/heads/main` var, onu takip edip `.gel/refs/heads/main` dosyasındaki SHA'yı okur.
   Dal dosyası yoksa "Henüz hiç commit yok" der.
4. **`log_walk`** commit'ten parent'lara doğru yürür. Merge'lerde iki kol olduğu için bir öncelik
   kuyruğu (heap) kullanır: her adımda committer tarihi en yeni olanı çıkarır, her commit'i bir kez
   gösterir. Bu, `git log`'un varsayılan sırasıyla aynı.
5. **`format_commit`** `git log`'un çıktısını taklit eder: `commit <sha>`, merge ise `Merge: a b`,
   `Author:`, `Date:` ve 4 boşlukla girintilenmiş mesaj. Tarih `strftime` ile değil elle yazılıyor,
   çünkü Windows Türkçe dil ayarında `strftime` "Pzt Oca" yazardı.

## Ekip için sözleşme

```python
from gel.commits import GelCommit, kvlm_parse, kvlm_serialize, log_walk
from gel.refs import ref_resolve, head_branch

c = object_read(repo, sha)        # GelCommit
c.tree, c.parents, c.message      # adım 7 (commit) ve adım 10 (checkout) bunları kullanacak
ref_resolve(repo, "HEAD")         # SHA ya da None (henüz commit yok)
head_branch(repo)                 # "main" ya da None (detached HEAD)
log_walk(repo, sha)               # (sha, GelCommit) çiftleri, yeniden eskiye
```

Yeni commit yazmak (adım 7'de `gel commit` böyle yapacak):

```python
c = GelCommit()
c.kvlm[b"tree"] = [tree_sha.encode()]
c.kvlm[b"parent"] = [parent_sha.encode()]          # ilk commit'te bu satır hiç olmaz
c.kvlm[b"author"] = [b"Ad Soyad <e@posta> 1767592984 +0300"]
c.kvlm[b"committer"] = [b"Ad Soyad <e@posta> 1767592984 +0300"]
c.kvlm[None] = b"mesaj\n"
sha = object_write(c, repo)
```

## WYAG'dan farklarımız

- `log` Graphviz yerine `git log` ile aynı düz metni basıyor; `--oneline` da var.
- WYAG kvlm'i özyinelemeli (recursive) yazıyor, biz döngüyle; sonuç aynı.
- WYAG'da değer tek ise liste değil düz bayt olabiliyor; bizde her zaman liste (daha az `if`).
- `refs.py` WYAG 7.1'in sadece okuma kısmı; kalanı adım 5'te gelecek.
- `--oneline` mesajın sadece ilk satırını alıyor. Git, başlık birden fazla satırsa (arada boş
  satır yoksa) onları boşlukla birleştirir; bu nadir durumu desteklemiyoruz.

## Sıradaki adım

Roadmap'te sıradaki **adım 4 (sen, Kişi 1): `GelTree` ve `gel ls-tree`**. Kritik yol bu:
Kişi 3'ün commit'i (adım 7) ve checkout'u (adım 10), Kişi 2'nin status'u (adım 8) ve
Kişi 4'ün `reachable()`'ı buna bağlı. Hedef 1 Aralık.
