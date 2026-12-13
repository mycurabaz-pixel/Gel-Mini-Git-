# Adım 11: Uzak depolar: `remote`, `fetch`, `push`, `pull`, `clone`

Kişi 4'ün işi. Kapsam kararına göre uzak depo bilgisayardaki **başka bir klasör**
(ör. `D:\GelMiniGit\merkez`); ağ yok. Merge kapsam dışı olduğu için push ve pull sadece
**fast-forward** yapıyor: bir dal ancak eski hâli yeni hâlinin geçmişindeyse ilerletiliyor.

Kaynaklar: Git kitabı [2.5 Working with Remotes](https://git-scm.com/book/en/v2/Git-Basics-Working-with-Remotes),
[10.6 Transfer Protocols](https://git-scm.com/book/en/v2/Git-Internals-Transfer-Protocols) (WYAG ve video bu kısmı anlatmıyor).

## Deneme: iki geliştirici, bir merkez

```powershell
cd D:\GelMiniGit\Denemeler
gel init --bare merkez                 # çalışma klasörü olmayan merkez depo

gel init ali; cd ali
Set-Content -NoNewline -Path a.txt -Value "1`n"
gel add a.txt; gel commit -m "ilk"
gel remote add origin ../merkez
gel remote -v
gel push -u origin main                # * [new branch]  main -> main
cd ..

gel clone merkez ayse; cd ayse         # init + remote + fetch + checkout
gel log --oneline
Set-Content -NoNewline -Path b.txt -Value "ayşe`n"
gel add b.txt; gel commit -m "ayşe ekledi"
gel push                               # upstream ayarlı, argüman gerekmiyor
cd ..\ali
gel fetch                              # origin/main ilerledi, main ve dosyalar aynı
gel log --oneline origin/main
gel pull                               # Fast-forward, b.txt geldi

# reddedilen push: ikisi de commit atarsa
Set-Content -NoNewline -Path a.txt -Value "2`n"; gel add a.txt; gel commit -m "ali"
cd ..\ayse; Set-Content -NoNewline -Path b.txt -Value "x`n"; gel add b.txt; gel commit -m "ayşe"
gel push
cd ..\ali; gel push                    # hata: fast-forward değil, önce pull

git --git-dir=..\merkez fsck           # git merkezi sağlam buluyor
git clone ..\merkez gitklon            # gerçek git de gel'in merkezinden clone yapabiliyor
```

## Kod nerede

| Dosya | Ne var |
| --- | --- |
| `gel/remote.py` | **Yeni.** `remote_list/add/remove`, `remote_open`, `upstream_get/set`, `reachable`, `copy_objects`, `fetch`, `push`, `pull`, `clone` |
| `gel/repository.py` | `GelRepository(..., bare=True)`, `repo_create(path, bare=True)`, `repo_open(path)` |
| `gel/cli.py` | `gel init --bare`, `gel remote`, `gel fetch`, `gel push [-u]`, `gel pull`, `gel clone` |
| `tests/test_remote.py` | **Yeni.** 25 test: bare init, remote, push, fetch, pull, clone, git ile kontrol |

## Nasıl çalışıyor

1. **remote add** `.gel/config`'e git ile aynı satırları yazar:
   `[remote "origin"]`, `url = ../merkez`, `fetch = +refs/heads/*:refs/remotes/origin/*`.
   Göreli yol deponun kök klasörüne göre çözülür.
2. **Hangi objeler gidecek?** `reachable(kaynak, sha, hedef)` commit'ten başlar:
   commit → tree + parent'lar, tree → alt tree'ler ve blob'lar, tag → hedefi.
   Hedefte zaten olan bir objeye gelince durur (bir commit oradaysa geçmişi de oradadır).
3. **Kopyalama:** obje dosyaları olduğu gibi kopyalanır. Dosya zaten sıkıştırılmış ve içeriğinin
   SHA'sıyla adlandırılmış olduğu için iki depoda bayt bayt aynıdır.
4. **fetch:** uzaktaki her `refs/heads/<dal>` için eksik objeleri getirir, `refs/remotes/origin/<dal>`'ı
   günceller. Yerel dallara ve dosyalara dokunmaz.
5. **push:** uzaktaki dal yoksa ya da `is_ancestor(uzak, yerel)` doğruysa objeleri kopyalar, **sonra**
   uzaktaki ref'i yazar (yarıda kesilirse dal eksik objeye işaret etmesin). Değilse reddeder.
   `-u`, `[branch "main"] remote = origin, merge = refs/heads/main` yazar.
6. **pull:** fetch + şu anki dal geride ise `checkout_tree` ile dosyaları günceller, sonra dalı ilerletir.
   İki taraf ayrıldıysa (ikisinde de diğerinde olmayan commit var) hata verir.
7. **clone:** `init` + `remote add origin` + `fetch` + kaynağın HEAD dalına checkout + upstream.

## Püf noktalar

- Çalışma klasörü olan bir depoda **açık olan dala** push reddediliyor (git de reddeder); merkez için `--bare` kullanın.
- Sadece "loose" objeler okunuyor. Gerçek git'in `gc`/`clone` ile pack dosyasına sıkıştırdığı bir depo
  uzak depo olarak kullanılamaz; merkezi `gel init --bare` ile kurun.
- Etiketler push/fetch ile taşınmıyor, sadece dallar.
