# gel: Proje Rehberi

> Bu rehber projenin tamamını tek yerde anlatır: neyi yaptık, hangi koda bakmalı, nasıl kullanılır,
> nasıl test edilir. **Her adım bitince güncellenir** (en alttaki "Güncelleme günlüğü"ne bakın).
> Adımların ayrıntılı anlatımı `StepN\ADIM-N.md` dosyalarında; bu rehber onların haritası.

**Son güncelleme:** 13 Aralık 2026 · **Sürüm:** gel 1.0.0 · **Durum:** 10 adımın 10'u + uzak depolar (Kişi 4) + ML bitti · **Test:** 224/224

---

## İçindekiler

1. [gel nedir](#1-gel-nedir)
2. [Durum: 10 adım](#2-durum-10-adım)
3. [Klasör düzeni](#3-klasör-düzeni)
4. [Kurulum (Windows)](#4-kurulum-windows)
5. [Kullanım: bütün komutlar](#5-kullanım-bütün-komutlar)
6. [Baştan sona bir deneme](#6-baştan-sona-bir-deneme)
7. [Kod haritası: hangi dosya ne yapar](#7-kod-haritası-hangi-dosya-ne-yapar)
8. [Adım adım ne yaptık, nereye bakmalı](#8-adım-adım-ne-yaptık-nereye-bakmalı)
9. [Test etme](#9-test-etme)
10. [Sık karşılaşılan sorunlar](#10-sık-karşılaşılan-sorunlar)
11. [Yeni komut ekleme kuralı](#11-yeni-komut-ekleme-kuralı)
12. [Sıradaki adımlar](#12-sıradaki-adımlar)
13. [Güncelleme günlüğü](#13-güncelleme-günlüğü)

---

## 1. gel nedir

gel, Python ile yazılmış küçük bir git. İleri programlama dersi için 4 kişilik ekip projesi.

- **Dosya formatı gerçek git ile birebir aynı.** Sadece klasörün adı `.git` değil `.gel`.
  Bu sayede gel'in yazdığı her şeyi gerçek git'e okutup doğruluğunu kontrol edebiliyoruz:
  `git --git-dir=.gel log`.
- **Sadece Python standart kütüphanesi** (zlib, hashlib, argparse, configparser). Kurulacak paket yok.
- **Kaynaklar:** [WYAG (Write yourself a Git)](https://wyag.thb.lt/) kodun iskeleti,
  [video](https://www.youtube.com/watch?v=g2cfjDENSyw) özellikle branch/checkout için.
- **Kapsam:** yerel komutlar (init, add, commit, log, status, branch, checkout), uzak depo olarak
  başka bir klasör (push/fetch/pull) ve commit mesajı öneren küçük bir ML modeli (`commit --suggest`).
  Ayrıntı: [kapsam dokümanı](https://claude.ai/artifact/LLiDjwVfT8wvtbKm7JEvAx),
  [roadmap](https://claude.ai/artifact/Ck1PmMEgJwVnfz8fqFykb2).
- **GitHub:** `mycurabaz-pixel/Gel-Mini-Git-` (dal `main`). Dokümanlar repoda `docs/` altında.

## 2. Durum: 10 adım

| # | Ne | Komutlar | Sahibi | Durum | Ana dosya | Test dosyası |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | CLI iskeleti, depo | `init` | Kişi 1 | ✅ | `repository.py`, `cli.py` | `test_init.py` (9) |
| 2 | Object deposu | `hash-object`, `cat-file` | Kişi 1 | ✅ | `objects.py` | `test_objects.py` (16) |
| 3 | Commit objesi, geçmiş | `log` | Kişi 3 | ✅ | `commits.py` | `test_log.py` (18) |
| 4 | Tree objesi | `ls-tree` | Kişi 1 | ✅ | `trees.py` | `test_tree.py` (16) |
| 5 | Ref'ler, isim çözme | `rev-parse`, `show-ref` | Kişi 3 | ✅ | `refs.py` | `test_refs.py` (20) |
| 6 | Index okuma | `ls-files` | Kişi 2 | ✅ | `index.py` | `test_index.py` (20) |
| 7 | Index yazma, commit | `add`, `commit -m` | Kişi 2 + 3 | ✅ | `index.py`, `commits.py` | `test_add.py` (14), `test_commit.py` (7) |
| 8 | Durum | `status` | Kişi 2 | ✅ | `status.py` | `test_status.py` (9) |
| 9 | Dallar | `branch` | Kişi 3 | ✅ | `branches.py` | `test_branch.py` (19) |
| 10 | Dal değiştirme | `checkout` | Kişi 3 | ✅ | `checkout.py` | `test_checkout.py` (16) |
| 11 | Uzak depolar | `remote`, `fetch`, `push`, `pull`, `clone`, `init --bare` | Kişi 4 | ✅ | `remote.py` | `test_remote.py` (25) |
| ML | Commit mesajı önerisi | `commit --suggest` | Kişi 2 | ✅ | `diff.py`, `ml/` | `test_ml.py` (9) |
| + | Opsiyonel | `rm`, `tag`, `check-ignore` (`.gelignore`) | Kişi 3 | ✅ | `rm.py`, `tags.py`, `ignore.py` | `test_rm.py` (10), `test_tag.py` (9), `test_ignore.py` (7) |

**Takvim kapıları:** 29 Kas (adım 1–2) ✅ · 3 Ara (`init → add → commit → log` zinciri) ✅ ·
6 Ara (yerel çekirdek) ✅ 10 Ara'da · 9 Ara push/pull ✅ 13 Ara'da · 12 Ara teslim.

Kimin neyi beklediği: `Step2\BAGIMLILIKLAR.md`.

## 3. Klasör düzeni

```
D:\GelMiniGit\
├── REHBER.md         ← bu dosya
├── gel\              ← ASIL PROGRAM. Her adımda burası güncellenir.
│   ├── .venv\        Python sanal ortamı (git'e girmez)
│   ├── gel\          kaynak kod (Python paketi)
│   ├── tests\        otomatik testler
│   └── pyproject.toml  `pip install -e .` ile `gel` komutunu kurar
├── Step1\ ... StepN\ ← her adımın anlatımı (ADIM-N.md) ve o anki kodun zip'i
├── Denemeler\        ← elle deneme depoları (deneme2, deneme3, ...)
└── _repo\            ← GitHub'a push edilen kopya (dokunmayın, push thread'i yönetiyor)
```

Bir gel deposunun içi (`gel init` sonrası):

```
proje\
├── a.txt              çalışma klasörü: sizin dosyalarınız
└── .gel\
    ├── HEAD           "ref: refs/heads/main"   hangi daldayız
    ├── config         [core], [user], [remote "origin"], [branch "main"] ayarları
    ├── description
    ├── info\exclude   ".gel/"  (git kendi klasörümüzü dosya sanmasın)
    ├── objects\       bütün içerik: blob, tree, commit, tag (zlib'li)
    │   └── e9\95d8e1...    SHA'nın ilk 2 harfi klasör, kalanı dosya adı
    ├── refs\
    │   ├── heads\main      dalın gösterdiği commit SHA'sı
    │   └── tags\v1.0
    ├── packed-refs    (varsa) git gc sonrası ref'ler tek dosyada
    ├── refs\remotes\origin\main   fetch'in getirdiği uzak dal (adım 11)
    └── index          staging alanı: gel add yazar (adım 7), gel ls-files / status okur

Bare (merkez) depo (`gel init --bare merkez`): `.gel` klasörü yok, `HEAD`, `config`, `objects\`,
`refs\` doğrudan `merkez\` içinde durur. Çalışma klasörü yoktur; sadece push/fetch için.
```

## 4. Kurulum (Windows)

Gereken: Python 3.10+ (sizde 3.14, komut `py`) ve testler için git.

İlk kez (bir kere):

```powershell
cd D:\GelMiniGit\gel
py -m venv .venv
.venv\Scripts\activate
pip install -e .
```

Her yeni terminalde:

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate        # satır başında (.venv) görünmeli
gel --version                 # gel 1.0.0
```

`gel commit --suggest` (ML) için ek paketler (bir kere): `pip install -e ".[ml]"`
(scikit-learn, joblib). Bunlar olmadan da gel'in bütün diğer komutları çalışır.

`pip install -e .` bir kere yeterli: `-e` ("editable") sayesinde `gel` komutu doğrudan
`D:\GelMiniGit\gel\gel\` içindeki kodu çalıştırır. Kod değişince tekrar kurmaya gerek yok.

## 5. Kullanım: bütün komutlar

Bütün komutlar (init hariç) bir gel deposunun içinde ya da herhangi bir alt klasöründe çalışır;
gel yukarı doğru `.gel` klasörünü arar. `gel --help` ve `gel <komut> --help` yardım verir.

| Komut | Ne yapar | Örnek | Adım |
| --- | --- | --- | --- |
| `gel init [klasör]` | Boş depo kurar | `gel init D:\GelMiniGit\Denemeler\d1` | 1 |
| `gel hash-object [-w] [-t tür] dosya` | Dosyanın SHA'sını hesaplar; `-w` ile depoya yazar | `gel hash-object -w a.txt` | 2 |
| `gel cat-file tür obje` | Objenin içeriğini basar | `gel cat-file blob e995d8e` | 2 |
| `gel log [--oneline] [commit]` | Geçmişi listeler (varsayılan HEAD) | `gel log --oneline yan` | 3 |
| `gel ls-tree [-r] tree-ish` | Bir tree'nin içeriği; `-r` alt klasörler dahil | `gel ls-tree -r HEAD` | 4 |
| `gel rev-parse [--type tür] isim...` | İsmi tam SHA'ya çevirir | `gel rev-parse HEAD "v1.0^{commit}"` | 5 |
| `gel show-ref [--heads] [--tags]` | Bütün dallar ve etiketler | `gel show-ref --tags` | 5 |
| `gel ls-files [-s] [--debug]` | Index'teki (staging) dosyalar; `-s` mod+SHA, `--debug` zaman/boyut | `gel ls-files -s` | 6 |
| `gel add yol...` | Dosyaları (klasör de olur) index'e ekler | `gel add .` | 7 |
| `gel commit -m mesaj` | Index'ten yeni commit | `gel commit -m "ilk"` | 7 |
| `gel commit --suggest` | ML ile mesaj önerir, onay ister | `gel commit --suggest` | ML |
| `gel status [-s]` | Staged / unstaged / untracked | `gel status -s` | 8 |
| `gel branch [-d\|-D] [ad] [başlangıç]` | Dalları listeler, açar, siler | `gel branch yan` | 9 |
| `gel checkout [-b] dal/commit` | Dala ya da commit'e geçer; `-b` yeni dal açıp geçer | `gel checkout -b yan` | 10 |
| `gel rm [--cached] [-r] [-f] yol...` | Takipten çıkarır (ve diskten siler) | `gel rm --cached a.log` | + |
| `gel tag [-a] [-m mesaj] [ad] [commit]`, `gel tag -d ad` | Etiketler | `gel tag -a v1.0 -m "sürüm"` | + |
| `gel check-ignore yol...` | `.gelignore`'a göre görmezden gelinenleri yazar | `gel check-ignore x.log` | + |
| `gel init --bare klasör` | Çalışma klasörü olmayan merkez depo | `gel init --bare D:\GelMiniGit\merkez` | 11 |
| `gel remote [-v]`, `gel remote add ad klasör`, `gel remote remove ad` | Uzak depolar | `gel remote add origin ../merkez` | 11 |
| `gel fetch [uzak]` | Uzaktaki dalları `origin/<dal>` olarak getirir, yerel dala dokunmaz | `gel fetch` | 11 |
| `gel push [-u] [uzak] [dal]` | Dalı gönderir (sadece fast-forward) | `gel push -u origin main` | 11 |
| `gel pull [uzak] [dal]` | fetch + fast-forward | `gel pull` | 11 |
| `gel clone kaynak [hedef]` | Depoyu kopyalar (init + remote + fetch + checkout) | `gel clone ../merkez kopya` | 11 |

**İsim yazabileceğiniz her yerde** (cat-file, log, ls-tree, rev-parse) şunlar geçerli:
tam SHA, en az 4 harflik kısa SHA, `HEAD`, dal adı (`main`), etiket (`v1.0`), uzak dal (`origin/main`),
tam ref (`refs/heads/main`). `rev-parse`'ta ayrıca `isim^{tree}` / `isim^{commit}`.
PowerShell'de `{}` içeren isimleri tırnağa alın: `"HEAD^{tree}"`.

**Kapsam dışı:** `merge`, `rebase`, `diff` komutu, ağ üzerinden (http/ssh) uzak depo, pack dosyaları.
Push ve pull sadece fast-forward; iki taraf ayrıldıysa hata verir.

## 6. Baştan sona bir deneme

Bütün komutları bir arada görmek için (10 dakika). Artık gerçek git sadece **karşılaştırma** için kullanılıyor.

```powershell
cd D:\GelMiniGit\gel; .venv\Scripts\activate
cd D:\GelMiniGit\Denemeler
gel init genel; cd genel
$g = "--git-dir=.gel", "--work-tree=."      # git'i gel deposunda çalıştırmak için kısayol

# Adım 2: dosya içeriği -> blob
Set-Content -NoNewline -Path a.txt -Value "merhaba`n"
gel hash-object -w a.txt                     # e995d8e1c89654fd0a6453c2da61fb6e9da262e6
gel cat-file blob e995d8e                    # merhaba

# Adım 7-8: add, status, commit
mkdir src | Out-Null
Set-Content -NoNewline -Path src\main.py -Value "print(1)`n"
gel status                                   # untracked
gel add .
gel status -s                                # A  a.txt / A  src/main.py
gel commit -m "ilk commit"
gel tag -a v1.0 -m "ilk sürüm"

# Adım 9-10: dallar
gel checkout -b yan
Set-Content -NoNewline -Path yan.txt -Value "yan`n"
gel add yan.txt; gel commit -m "yan dalda"
gel checkout main                            # yan.txt diskten kalkar
Set-Content -NoNewline -Path a.txt -Value "merhaba dunya`n"
gel add a.txt; gel commit -m "ikinci commit" # (ya da: gel commit --suggest)
gel branch

# Adım 3-6: okuma komutları
gel log --oneline
gel ls-tree -r HEAD
gel show-ref
gel rev-parse HEAD yan v1.0 "v1.0^{commit}" "HEAD^{tree}"
gel ls-files -s

# Adım 11: merkez depo, push, clone, pull
gel init --bare ..\merkez
gel remote add origin ../merkez
gel push -u origin main
cd ..; gel clone merkez kopya; cd kopya
Set-Content -NoNewline -Path k.txt -Value "kopyadan`n"
gel add k.txt; gel commit -m "kopyadan"; gel push
cd ..\genel; gel pull                        # Fast-forward, k.txt geldi

# Hepsini git ile karşılaştır: aynı olmalı
git @g log --oneline
git @g status -s
git @g fsck                                  # boş çıktı = depo sağlam
git --git-dir=..\merkez fsck
```

gel ya da git "Please tell me who you are" derse bir kere:
`git config --global user.name "Adınız"` ve `git config --global user.email "siz@ornek.com"`
(gel kimliği `.gel\config [user]`'dan, yoksa buradan okur).

## 7. Kod haritası: hangi dosya ne yapar

Okuma sırası önerisi: `repository.py` → `objects.py` → `commits.py` → `trees.py` → `refs.py` → `index.py` →
`status.py` → `branches.py` → `checkout.py` → `remote.py` → `cli.py`.
Her dosyanın başındaki açıklama, WYAG'ın hangi bölümüne karşılık geldiğini ve disk formatını anlatıyor.

```
cli.py  (komut satırı: argümanları okur, aşağıdakileri çağırır, çıktıyı basar)
  │
  ├── remote.py    remote, fetch, push, pull, clone   (checkout, commits.is_ancestor, refs)
  ├── checkout.py  checkout_tree, dal değiştirme      (status, index, trees, refs)
  ├── branches.py  dal listele/aç/sil                  (refs, commits.is_ancestor)
  ├── rm.py, tags.py, ignore.py   opsiyonel komutlar
  ├── ml/          commit --suggest (scikit-learn)     (diff.py: HEAD ↔ index farkı)
  ├── status.py    HEAD ↔ index ↔ çalışma klasörü     (index, trees, ignore)
  ├── index.py     .gel/index okuma/yazma, add        (objects'i kullanır)
  ├── refs.py      isim -> SHA, dallar, HEAD          (repository'yi kullanır)
  ├── trees.py     tree objesi                         (objects'i kullanır)
  ├── commits.py   commit ve tag objeleri, log         (objects'i kullanır)
  └── objects.py   obje okuma/yazma, isim -> SHA       (repository ve refs'i kullanır)
        │
        └── repository.py   .gel klasörü, yollar, config, hata sınıfı
```

### `gel/repository.py`: depo (adım 1)

| İsim | Ne işe yarar |
| --- | --- |
| `GEL_DIR = ".gel"` | Klasör adı tek yerde. Kodda hiçbir yerde `".gel"` yazmayın. |
| `GelError` | Kullanıcıya gösterilecek hata. CLI yakalar, `gel: hata: ...` basar, 1 ile çıkar. |
| `GelRepository` | `.worktree` (çalışma klasörü), `.gitdir` (`.gel`), `.conf` (config). |
| `repo_path / repo_dir / repo_file` | `.gel` altındaki yolları üretir. `mkdir=True` klasörü oluşturur. |
| `repo_create(path)` | `gel init`: klasör yapısını, HEAD'i, config'i yazar. |
| `repo_find(path=".")` | Yukarı doğru çıkarak `.gel` olan ilk klasörü bulur. |
| `repo_config_write(repo)` | `repo.conf`'u diske geri yazar (remote add için). |
| `repo_create(path, bare=True)`, `GelRepository(path, bare=True)` | Bare (merkez) depo: `.gitdir` doğrudan klasörün kendisi, `.worktree` None. |
| `repo_open(path)` | Klasördeki depoyu açar (normal ya da bare); yukarı çıkmaz. Uzak depo için. |

### `gel/objects.py`: object deposu (adım 2)

| İsim | Ne işe yarar |
| --- | --- |
| `GelObject` | Bütün obje türlerinin atası: `fmt`, `serialize()`, `deserialize()`. |
| `GelBlob` | Dosya içeriği (`.blobdata`). |
| `OBJECT_TYPES` | `{b"blob": GelBlob, b"commit": GelCommit, ...}`. Yeni tür buraya kaydedilir. |
| `object_path(repo, sha)` | `.gel/objects/ab/cdef...` yolu. |
| `object_read(repo, sha)` | Dosyayı aç → zlib çöz → başlığı oku → doğru sınıftan nesne döndür. |
| `object_write(obj, repo=None)` | Başlık ekle → SHA-1 al → zlib ile yaz. `repo=None` sadece SHA hesaplar. |
| `object_hash(data, fmt, repo)` | Ham bayttan obje yap ve yaz (hash-object, add bunu kullanır). |
| `object_find(repo, isim, fmt, follow)` | İsim → SHA; `fmt` verilirse etiket→commit→tree diye ilerler. |

### `gel/commits.py`: commit, etiket, log (adım 3)

| İsim | Ne işe yarar |
| --- | --- |
| `kvlm_parse / kvlm_serialize` | `anahtar değer` satırları + mesaj ↔ sözlük. Okuyup yazınca aynı bayt çıkar. |
| `GelCommit` | `.kvlm` sözlüğü; kolaylık için `.tree`, `.parents`, `.message`. |
| `GelTag` | Açıklamalı etiket objesi (format commit ile aynı). |
| `parse_signature / format_git_date` | `Ad <e@posta> 1767592984 +0300` satırı ve git'in tarih biçimi. |
| `log_walk(repo, sha)` | Commit'ten geriye, en yeni tarih önce, her commit bir kez. |
| `format_commit / format_commit_oneline` | `git log` ve `git log --oneline` ile aynı metin. |

### `gel/trees.py`: tree (adım 4)

| İsim | Ne işe yarar |
| --- | --- |
| `GelTreeLeaf(mode, path, sha)` | Tree'deki tek girdi; `.is_tree`. |
| `MODE_FILE, MODE_TREE, ...` | `100644`, `040000`, `100755`, `120000`, `160000`. |
| `tree_parse / tree_serialize` | İkili tree verisi ↔ girdi listesi. |
| `tree_sort_key` | Git'in sıralama kuralı: klasör adı sonunda `/` varmış gibi. |
| `GelTree`, `tree_read` | Tree objesi (`.items`). |
| `tree_walk(repo, sha)` | `(tam_yol, mod, sha)`; `recursive=True` sadece dosyaları verir. |
| `tree_to_dict(repo, sha)` | `{"src/main.py": sha}`: status ve checkout için. |
| `tree_build(repo, [(yol, mod, sha)])` | Düz listeden iç içe tree'leri yazar, kök SHA'yı döndürür: commit için. |

### `gel/refs.py`: ref'ler (adım 5)

| İsim | Ne işe yarar |
| --- | --- |
| `ref_resolve(repo, ref)` | `HEAD` / `refs/heads/main` → SHA. Loose dosya, yoksa packed-refs. |
| `packed_refs(repo)` | `.gel/packed-refs` dosyasını okur. |
| `ref_list(repo, prefix)` | Bütün ref'ler, sıralı: `{"refs/heads/main": sha}`. |
| `ref_create / ref_delete` | Ref yaz / sil (commit, branch, fetch için). |
| `head_branch / head_set_branch / head_detach` | Hangi daldayız / dala geç / doğrudan commit'e geç. |
| `name_resolve(repo, isim)` | Git'in sırasıyla: SHA → HEAD → etiket/dal/uzak dal → kısa SHA. |

### `gel/index.py`: index / staging alanı (adım 6)

| İsim | Ne işe yarar |
| --- | --- |
| `GelIndexEntry` | Bir dosya: `name` ("src/main.py"), `sha`, `mode` ("100644"), `size`, `mtime`, `ctime`, `dev`, `ino`, `stage`... |
| `GelIndex` | `version` (2/3), `entries` (yola göre sıralı), `extensions` (TREE vb., ham) |
| `index_parse(raw)` | İkili dosya → `GelIndex`. Sağlama toplamı, dolgu, v3 bayrakları. |
| `index_read(repo)` | `.gel/index`'i okur; dosya yoksa boş index. |
| `index_to_dict(index)` | `{"src/main.py": sha}`: status'ta HEAD ile karşılaştırmak için. |
| `quote_path(ad, quotepath)` | Git'in yol yazımı: `"\303\247al...md"` (status de kullanacak). |
| `index_serialize / index_write` | `GelIndex` → ikili dosya; önce `.lock`'a yazar (adım 7, Kişi 2). |
| `index_add(repo, yollar)` | `gel add`: dosyaları blob olarak yazar, index'i günceller. |

### `gel/commits.py`: commit yazma (adım 7, Kişi 3)

| İsim | Ne işe yarar |
| --- | --- |
| `read_user_identity(repo)` | Ad/e-posta: `.gel/config [user]`, yoksa `~/.gitconfig`. |
| `commit_create(repo, mesaj)` | index → `tree_build` → commit objesi → dalı ilerletir. |
| `is_ancestor(repo, ata, torun)` | Ata commit torunun geçmişinde mi? (`branch -d`, push/pull fast-forward) |

### `gel/status.py`: durum (adım 8, Kişi 2)

| İsim | Ne işe yarar |
| --- | --- |
| `repo_status(repo)` | `RepoStatus`: `branch`, `head_sha`, `staged`, `unstaged`, `untracked`, `is_clean`. |
| `format_status / format_status_short` | `git status` ve `git status -s` ile aynı metin. |

### `gel/branches.py`, `gel/checkout.py`: dallar (adım 9–10, Kişi 3)

| İsim | Ne işe yarar |
| --- | --- |
| `branch_list / branch_create / branch_delete` | `gel branch`; `-d` birleştirilmemiş dalı reddeder. |
| `checkout_tree(repo, sha)` | Çalışma klasörü + index'i commit'e eşitler, HEAD'e dokunmaz. Pull da kullanır. |
| `checkout / checkout_new_branch` | `gel checkout <dal/commit>`, `gel checkout -b <ad>`. |

### `gel/remote.py`: uzak depolar (adım 11, Kişi 4)

| İsim | Ne işe yarar |
| --- | --- |
| `remote_list / remote_add / remote_remove / remote_open` | `[remote "ad"]` ayarları; uzak depoyu açma. |
| `upstream_get / upstream_set` | `[branch "main"] remote/merge` (push `-u`). |
| `reachable(kaynak, sha, hedef)` | Commit'ten ulaşılan ve hedefte olmayan objeler. |
| `copy_objects(kaynak, hedef, sha)` | Eksik obje dosyalarını kopyalar. |
| `fetch / push / pull / clone` | Komutların kendisi; push/pull sadece fast-forward. |

### `gel/diff.py`, `gel/ml/`: commit önerisi (ML, Kişi 2)

| İsim | Ne işe yarar |
| --- | --- |
| `staged_diff(repo)` | HEAD ↔ index farkı (dosyalar, eklenen/silinen satırlar). |
| `ml/suggest.py` → `suggest_commit(repo)` | Modeli yükler, tür (feat, fix, docs, ...) ve mesaj taslağı önerir. |
| `ml/collect.py`, `ml/train.py` | Veri toplama (Conventional Commits kullanan 5 açık kaynak depo, 5679 örnek) ve eğitim. |
| `ml/model.joblib`, `ml/metrics.json` | Eğitilmiş lojistik regresyon: doğruluk %75, macro F1 0,71 (en sık sınıf tahmini: %27). |

### `gel/cli.py`: komut satırı

| İsim | Ne işe yarar |
| --- | --- |
| `build_parser()` | Bütün alt komutların argümanları (argparse). |
| `cmd_<komut>(args)` | Her komutun kendisi: `cmd_init`, `cmd_log`, `cmd_rev_parse`, ... |
| `COMMANDS` | Komut adı → fonksiyon sözlüğü. |
| `main(argv)` | Giriş noktası; `GelError`'ı yakalar. |

## 8. Adım adım ne yaptık, nereye bakmalı

Her adımda: **ne yaptık**, **kodu anlamak için nereye bakmalı**, **akılda tutulacak püf nokta**,
**nasıl doğrulanır**. Ayrıntı ve WYAG'dan farklar her adımın `ADIM-N.md` dosyasında.

### Adım 1: CLI iskeleti ve `gel init` (`Step1\ADIM-1.md`)

- **Ne yaptık:** argparse ile alt komut sistemi, `.gel` klasörünü kuran `init`, depoyu bulan `repo_find`.
- **Bakılacak kod:** `cli.py` → `build_parser`, `cmd_init`, `main`; `repository.py` → `repo_create`, `repo_find`.
- **Püf nokta:** Bütün yollar `repo_file`/`repo_dir` ile üretilir; `.gel` adı sadece `GEL_DIR`'de.
  Varsayılan dal `main` (WYAG `master` kullanır).
- **Doğrulama:** `gel init` sonrası `git --git-dir=.gel status` hata vermiyor, "On branch main" diyor.

### Adım 2: Object deposu, `hash-object`, `cat-file` (`Step2\ADIM-2.md`)

- **Ne yaptık:** Dosya içeriklerini (blob) git formatında yazıp okuma.
- **Bakılacak kod:** `objects.py` → `object_write` (hash nasıl alınıyor), `object_read` (başlık nasıl okunuyor),
  `GelObject`/`OBJECT_TYPES` (yeni türler nasıl ekleniyor).
- **Püf nokta:** SHA-1, **sıkıştırmadan önceki** `b"blob <boyut>\0<içerik>"` baytları üzerinden alınır.
  Dosyalar `"rb"` ile okunur (Windows CRLF'ye dokunulmasın).
- **Doğrulama:** `gel hash-object a.txt` = `git hash-object --no-filters a.txt`; git gel'in objesini okuyor.

### Adım 3: Commit objesi ve `gel log` (`Step3\ADIM-3.md`)

- **Ne yaptık:** Commit'i ayrıştırma/yazma (kvlm), geçmişi gezme, `git log` ile aynı çıktı.
- **Bakılacak kod:** `commits.py` → `kvlm_parse` (devam satırları, tekrar eden `parent`), `log_walk`
  (merge'lerde heap ile tarih sırası), `format_commit`.
- **Püf nokta:** kvlm'de değerler hep liste; sözlük sırası korunduğu için okuyup yazınca SHA değişmez.
  Tarih `strftime` ile değil elle yazılıyor (Windows Türkçe "Pzt Oca" yazmasın).
- **Doğrulama:** Git ile kurulmuş geçmişte (merge dahil) `gel log` = `git log`, bayt bayt.

### Adım 4: Tree objesi ve `gel ls-tree` (`Step4\ADIM-4.md`)

- **Ne yaptık:** Klasör anlık görüntüsü (tree) okuma/yazma, ekip için yardımcılar, `repo_config_write`.
- **Bakılacak kod:** `trees.py` → `tree_parse` (20 baytlık ham SHA), `tree_sort_key`, `tree_serialize`
  (mod `40000`), `tree_build` (iç içe tree kurma), `tree_walk`.
- **Püf nokta:** Sıralamada klasör adı sonunda `/` varmış gibi davranılır: `a.txt, a/, a0`.
  Klasör modu diske `40000` yazılır, `040000` değil. İkisi de yanlışsa SHA git ile tutmaz.
- **Doğrulama:** `gel ls-tree -r HEAD` = `git ls-tree -r HEAD`; `tree_build` = `git write-tree`.

### Adım 5: Ref'ler, `rev-parse`, `show-ref` (`Step5\ADIM-5.md`)

- **Ne yaptık:** Bütün git isimlerini anlama (kısa SHA, etiket, uzak dal), packed-refs, ref yazma, etiket objesi.
- **Bakılacak kod:** `refs.py` → `name_resolve` (deneme sırası), `ref_resolve` (loose → packed),
  `ref_list`; `objects.py` → `object_find` (etiket→commit→tree takibi); `cli.py` → `cmd_rev_parse`.
- **Püf nokta:** İsim çözme sırası git ile aynı (etiket daldan önce, ref kısa SHA'dan önce).
  Kısa SHA en az 4 harf; birden fazla eşleşirse hata.
- **Doğrulama:** `gel rev-parse` ve `gel show-ref` = git'inkiler, `git pack-refs --all` sonrası da.

### Adım 6: Index okuma ve `ls-files` (`Step6\ADIM-6.md`)

- **Ne yaptık:** git'in ikili index dosyasını (v2 ve v3) okuma; `gel ls-files`, `-s`, `--debug`;
  git'in yol tırnaklaması (`core.quotepath`). Yan düzeltme: git'in sekmeyle girintili yazdığı config artık doğru okunuyor.
- **Bakılacak kod:** `index.py` → dosyanın başındaki format şeması, `index_parse` (girdi döngüsü ve dolgu satırı),
  `quote_path`; `cli.py` → `cmd_ls_files` (alt klasör öneki).
- **Püf nokta:** Her girdi 62 bayt + ad + **1–8** adet `\0` (asla 0 değil). Son 20 bayt öncesinin SHA-1'i.
  Index düz bir liste: klasör girdisi yok, `src/main.py` tam yol olarak durur.
- **Doğrulama:** `gel ls-files`, `-s`, `--debug` = git'inkiler, `git add -N` (sürüm 3) ve commit sonrası `TREE` uzantısıyla da.

### Adım 7: Index yazma, `add`, `commit` (`ADIM-7.md`)

- **Ne yaptık:** gel kendi index'ini yazıyor ve commit atıyor; artık gerçek git'e ihtiyaç yok. (Kişi 2 + Kişi 3)
- **Bakılacak kod:** `index.py` → `index_serialize`, `index_write`, `index_add`; `commits.py` → `commit_create`.
- **Püf nokta:** index önce `.lock` dosyasına yazılır; commit alanlarının sırası SHA'yı belirler.
- **Doğrulama:** gel'in commit'inin tree'si = `git write-tree`; `git fsck --strict` temiz.

### Adım 8: `status` (`ADIM-8.md`)

- **Ne yaptık:** HEAD ↔ index ↔ çalışma klasörü karşılaştırması, uzun ve kısa çıktı. (Kişi 2)
- **Bakılacak kod:** `status.py` → `repo_status`.
- **Püf nokta:** `RepoStatus.is_clean`, checkout ve pull'un "kaydedilmemiş değişiklik var mı" kontrolü.
- **Doğrulama:** `gel status -s` = `git status -s`.

### Adım 9: `branch` (`ADIM-9.md`)

- **Ne yaptık:** dal listeleme, açma, `-d`/`-D` ile silme. (Kişi 3)
- **Bakılacak kod:** `branches.py`, `commits.py` → `is_ancestor`.
- **Püf nokta:** `-d` dalın commit'i HEAD'in geçmişinde değilse reddeder.
- **Doğrulama:** `gel branch` = `git branch`.

### Adım 10: `checkout` (+ `rm`, `tag`, `.gelignore`) (`ADIM-10.md`)

- **Ne yaptık:** dal/commit değiştirme, `-b`; opsiyonel `rm`, `tag`, `check-ignore`. (Kişi 3)
- **Bakılacak kod:** `checkout.py` → `checkout_tree` (sil → yaz → index'i baştan yaz).
- **Püf nokta:** kaydedilmemiş değişiklik ya da ezilecek untracked dosya varsa reddeder.
- **Doğrulama:** checkout sonrası `git status` temiz, dosyalar o commit'teki gibi.

### Adım 11: Uzak depolar (`ADIM-11.md`)

- **Ne yaptık:** `init --bare`, `remote`, `fetch`, `push [-u]`, `pull`, `clone`. Uzak depo = yerel klasör. (Kişi 4)
- **Bakılacak kod:** `remote.py` → `reachable`, `push` (önce objeler sonra ref), `pull` (önce `checkout_tree` sonra dal).
- **Püf nokta:** sadece fast-forward; ayrılmış dallarda push/pull hata verir (merge kapsam dışı).
- **Doğrulama:** `git --git-dir=merkez fsck` temiz; gerçek `git clone merkez` gel'in merkezini kopyalayabiliyor.

### ML: `commit --suggest`

- **Ne yaptık:** staged diff'ten commit türünü (feat, fix, docs, refactor, test, chore) tahmin edip mesaj taslağı öneren model. (Kişi 2)
- **Bakılacak kod:** `diff.py` → `staged_diff`; `ml/features.py`; `ml/suggest.py`.
- **Püf nokta:** ML paketleri sadece `--suggest`'te yüklenir; çekirdek gel stdlib ile çalışır.

## 9. Test etme

### 9.1 Otomatik testler: her değişiklikten sonra

```powershell
cd D:\GelMiniGit\gel
.venv\Scripts\activate
py -m unittest                                        # hepsi; sonda "OK"
py -m unittest -v                                     # her testin adıyla
py -m unittest tests.test_refs                        # bir dosya
py -m unittest tests.test_refs.KomutTest              # bir sınıf
py -m unittest tests.test_refs.KomutTest.test_rev_parse   # tek test
```

Şu an **224 test**. ML paketleri (scikit-learn) kurulu değilse 4 ML testi `skipped` olur;
git kurulu değilse git ile karşılaştıran testler de atlanır.

| Dosya | Ne test ediyor |
| --- | --- |
| `tests/test_init.py` | init klasör yapısı, iki kez init hatası, girintili config, repo_find, git'in depoyu tanıması |
| `tests/test_objects.py` | blob formatı, okuma/yazma, hash-object/cat-file, git ile aynı SHA |
| `tests/test_log.py` | kvlm, tarih biçimi, HEAD, log sırası, merge, `git log` ile birebir |
| `tests/test_tree.py` | tree formatı, sıralama kuralı, yardımcılar, `git ls-tree`/`write-tree` ile birebir |
| `tests/test_refs.py` | ref yazma/okuma, packed-refs, kısa SHA, etiketler, `git rev-parse`/`show-ref` ile birebir |
| `tests/test_index.py` | index formatı (dolgu, v3, uzantılar, bozuk dosya), yol tırnaklama, `git ls-files` ile birebir |
| `tests/test_add.py`, `tests/test_commit.py` | index yazma, `gel add`, `gel commit`, git'in okuyabilmesi |
| `tests/test_status.py` | staged/unstaged/untracked, kısa çıktı, git ile birebir |
| `tests/test_branch.py`, `tests/test_checkout.py` | dallar, `is_ancestor`, checkout ve reddedilen durumlar |
| `tests/test_rm.py`, `tests/test_tag.py`, `tests/test_ignore.py` | opsiyonel komutlar |
| `tests/test_remote.py` | bare init, remote, push (fast-forward, red), fetch, pull, clone, git ile kontrol |
| `tests/test_ml.py` | öznitelikler, staged diff, model önerisi |

**Test sonucu nasıl okunur:**

- `OK` → hepsi geçti.
- `FAILED (failures=1)` → bir test beklenen sonucu vermedi. Hemen üstünde testin adı ve
  `AssertionError: 'beklenen' != 'gelen'` yazar.
- `FAILED (errors=1)` → test çalışırken Python hatası oldu (traceback'in son satırı sebebi söyler).
- Her test dosyasında `GitUyumuTest` sınıfı gerçek git ile karşılaştırır. Format hatası genelde ilk orada görünür.

**Testler nasıl yazılıyor** (yeni test eklerken kopyalayın): her test `DepoTesti`'den türer; o, geçici bir
klasörde depo kurar ve testi onun içinde çalıştırır, sonunda siler. Komutları `run_gel("log", "--oneline")`
ile çağırırsınız; `(çıkış_kodu, stdout, stderr)` döner. Örnek: `tests/test_refs.py` → `KomutTest`.

### 9.2 Elle deneme

`Denemeler` altında yeni bir depo kurup ADIM-N.md'deki "Deneme" komutlarını ya da yukarıdaki
[6. bölümü](#6-baştan-sona-bir-deneme) çalıştırın.

### 9.3 Gerçek git ile karşılaştırma

```powershell
$g = "--git-dir=.gel", "--work-tree=."
gel show-ref > gel.txt; git @g show-ref > git.txt
Compare-Object (cat gel.txt) (cat git.txt)            # hiçbir şey yazmazsa aynılar
git @g fsck                                           # gel'in yazdığı objeler sağlam mı
```

### 9.4 Bir adım ne zaman "bitti" sayılır

1. `py -m unittest` → OK, `skipped` yok.
2. ADIM-N.md'deki deneme komutları beklenen çıktıyı veriyor.
3. Roadmap'teki "bitti sayılır" ölçütü (her adımda git ile bir karşılaştırma) sağlanıyor.

## 10. Sık karşılaşılan sorunlar

| Belirti | Sebep / çözüm |
| --- | --- |
| `Python was not found ... Microsoft Store` | `python` yerine `py` yazın. Gerekirse Ayarlar > Uygulamalar > Gelişmiş > Uygulama yürütme diğer adları'nda python.exe'yi kapatın. |
| `.venv\Scripts\activate` kırmızı hata | PowerShell izni: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, sonra tekrar. |
| `gel` komutu bulunamadı | `.venv` aktif değil (satır başında `(.venv)` yok). `.venv\Scripts\activate`. |
| `gel --version` eski sürüm | Başka bir klasörün `.venv`'i aktif. `D:\GelMiniGit\gel` içinde `pip install -e .` |
| hash-object SHA'sı git'ten farklı | 1) Dosyayı `echo` ile yazdınız (PowerShell UTF-16 yazar), `Set-Content -NoNewline` kullanın. 2) git'i `--no-filters` ile çağırın (Windows'ta autocrlf). |
| `gel: hata: Bir gel deposunun içinde değilsiniz` | `.gel` olan klasörün içinde (ya da altında) değilsiniz. |
| `gel: hata: Henüz hiç commit yok` | HEAD'in gösterdiği dalda commit yok. Önce `gel add` + `gel commit`. |
| `gönderilemedi: ... fast-forward değil` | Uzakta sizde olmayan commit var. `gel pull`; o da "ayrılmış" derse merge yok, commit'lerden birini yeniden yapın. |
| `Uzak depoda 'main' dalı şu an açık` | Push hedefi çalışma klasörlü bir depo. Merkezi `gel init --bare` ile kurun. |
| `Kaydedilmemiş değişiklikler var` (checkout/pull) | Önce `gel add` + `gel commit` ya da değişikliği geri alın. |
| `commit --suggest`: `No module named sklearn` | `pip install -e ".[ml]"` |
| `'abc' bulunamadı` | Kısa SHA en az 4 harf olmalı ya da öyle bir dal/etiket yok. |
| `gel ls-files` Türkçe adı `"\303\247..."` diye yazıyor | Hata değil, git de öyle yazar. Düz görmek için `git @g config core.quotepath false`. |
| `Bozuk index: sağlama toplamı tutmuyor` | `.gel\index` elle değişmiş ya da yarım yazılmış. `git @g reset` (ya da `git @g read-tree HEAD`) yeniden yazar. |
| `rev-parse HEAD^{tree}` garip davranıyor | PowerShell `{}`'yi yorumluyor: tırnağa alın `"HEAD^{tree}"`. |
| Git `Please tell me who you are` | `git config --global user.name ...` ve `user.email ...` |
| Git `Unable to create ... .lock: File exists` | Yarıda kalmış bir git komutu kilit dosyası bıraktı. Başka git çalışmıyorsa o `.lock` dosyasını silin. |

## 11. Yeni komut ekleme kuralı

Herkes aynı kalıbı kullanır (adım 6'dan itibaren Kişi 2, 3, 4 için):

1. `cli.py` → `build_parser()` içine `p = sub.add_parser("komut", help="...")` ve argümanlar.
2. `cmd_komut(args)` yazın; depo gerekiyorsa ilk satır `repo = repo_find()`. Hatalarda `raise GelError("...")`.
3. `COMMANDS` sözlüğüne `"komut": cmd_komut` ekleyin.
4. Asıl mantığı `cli.py`'ye değil ilgili modüle yazın (ör. index işleri `gel/index.py`).
5. `tests/test_komut.py`: `DepoTesti`'den türeyen sınıflar, mümkünse `GitUyumuTest` ile git'e karşılaştırma.
6. `.gel` altındaki yolları her zaman `repo_file` / `repo_dir` ile üretin; isimden SHA için `object_find`.

## 12. Sıradaki adımlar

Bütün adımlar bitti. Teslimden önce kalanlar:

| Ne | Not |
| --- | --- |
| Herkes kendi bilgisayarında `py -m unittest` | 224 test, OK |
| Bölüm 6'daki denemeyi baştan sona çalıştırma | Sunum için de kullanılabilir |
| ML modelini yeniden eğitmek (isteğe bağlı) | `py -m gel.ml.collect --out veri.jsonl`, sonra `py -m gel.ml.train --data veri.jsonl` |

## 13. Güncelleme günlüğü

| Tarih | Ne değişti |
| --- | --- |
| 28 Kas 2026 | Rehber oluşturuldu (adım 1–5 sonrası, gel 0.5.0, 78 test). |
| 28 Kas 2026 | Adım 6: `index.py`, `gel ls-files [-s] [--debug]`, girintili config düzeltmesi. gel 0.6.0, 99 test. Bölüm 2, 3, 5, 6, 7, 8, 9, 10, 12 güncellendi. |
| 13 Ara 2026 | Selim'in PR #3'ü (adım 10 checkout, rm, tag, .gelignore) main'e alındı. Adım 11 (Kişi 4): `remote.py`, `init --bare`, `remote`, `fetch`, `push`, `pull`, `clone`. ADIM-7…11 rehberleri eklendi. gel 1.0.0, 224 test. Bütün bölümler güncellendi. |
