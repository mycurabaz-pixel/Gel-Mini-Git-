# gel: Python ile yazılmış mini git

gel, git'in temel işleyişini sıfırdan yeniden yazan küçük bir sürüm kontrol sistemidir.
İleri Programlama dersi için hazırlandı. Sadece Python standart kütüphanesiyle yazıldı
(ML özelliği hariç) ve git ile **aynı formatları** kullanır: objeler (blob, tree, commit, tag)
zlib ile sıkıştırılıp SHA-1 ile adlandırılır, index dosyası git'in ikili index formatındadır.
Depo bilgileri `.git` yerine `.gel` klasöründe tutulur.

## Özellikler

- Depo oluşturma, obje deposu (blob/tree/commit/tag), staging alanı (index)
- Commit, geçmiş, dallar, dal değiştirme, etiketler, `.gelignore`
- Uzak depolar: `remote`, `fetch`, `push`, `pull`, `clone` (uzak depo = bilgisayardaki başka bir klasör, sadece fast-forward)
- Makine öğrenmesi: `gel commit --suggest`, staged değişikliklere bakıp commit türünü
  (feat, fix, docs, test, refactor, chore) tahmin eder ve mesaj taslağı önerir

## Kurulum

Gereken: Python 3.10 veya üstü. Testlerin bir kısmı sonucu gerçek git ile karşılaştırdığı için git de kurulu olmalı.

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      Linux/macOS:  source .venv/bin/activate
pip install -e .            # temel kurulum
pip install -e ".[ml]"      # gel commit --suggest için (scikit-learn, joblib)
gel --version
```

Windows'ta `python` yerine `py` kullanılabilir. Kurulum yapmadan `python -m gel <komut>` ile de çalışır.

## Komutlar

`init` ve `clone` dışındaki komutlar bir gel deposunun içinde (ya da alt klasöründe) çalışır.
`gel --help` ve `gel <komut> --help` ayrıntılı yardım verir.

| Komut | Ne yapar |
| --- | --- |
| `gel init [klasör]`, `gel init --bare klasör` | Boş depo kurar; `--bare` çalışma klasörü olmayan merkez depo |
| `gel hash-object [-w] [-t tür] dosya` | Dosyanın SHA'sını hesaplar, `-w` ile depoya yazar |
| `gel cat-file tür obje` | Objenin içeriğini yazdırır |
| `gel ls-tree [-r] tree-ish` | Bir tree'nin içeriğini listeler |
| `gel ls-files [-s]` | Index'teki dosyaları listeler |
| `gel add yol...` | Dosyaları index'e ekler |
| `gel rm [--cached] [-r] [-f] yol...` | Dosyaları takipten çıkarır |
| `gel check-ignore yol...` | `.gelignore`'a göre görmezden gelinen yolları yazar |
| `gel commit -m mesaj`, `gel commit --suggest` | Yeni commit; `--suggest` ML ile mesaj önerir |
| `gel log [--oneline] [commit]` | Commit geçmişi |
| `gel rev-parse [--type tür] isim...` | İsmi (HEAD, dal, etiket, kısa SHA) tam SHA'ya çevirir |
| `gel show-ref [--heads] [--tags]` | Bütün ref'leri listeler |
| `gel status [-s]` | Staged / unstaged / untracked dosyalar |
| `gel branch [-d\|-D] [ad] [başlangıç]` | Dalları listeler, oluşturur, siler |
| `gel checkout [-b] dal/commit` | Dala ya da commit'e geçer |
| `gel tag [-a] [-m mesaj] [ad] [commit]`, `gel tag -d ad` | Etiketler |
| `gel remote [-v]`, `gel remote add ad klasör`, `gel remote remove ad` | Uzak depolar |
| `gel fetch [uzak]` | Uzaktaki dalları `origin/<dal>` olarak getirir |
| `gel push [-u] [uzak] [dal]` | Dalı uzak depoya gönderir |
| `gel pull [uzak] [dal]` | fetch + fast-forward |
| `gel clone kaynak [hedef]` | Depoyu yeni bir klasöre kopyalar |

Kapsam dışı: `merge`, `rebase`, ağ üzerinden (http/ssh) uzak depo, pack dosyaları.

## Örnek kullanım

```bash
gel init proje && cd proje
# Commit kimliği .gel/config içindeki [user] bölümünden, yoksa ~/.gitconfig'ten okunur
echo "merhaba" > a.txt
gel add a.txt
gel commit -m "ilk commit"
gel log --oneline
gel branch yan && gel checkout yan

cd ..
gel init --bare merkez
cd proje
gel remote add origin ../merkez
gel push -u origin main
cd .. && gel clone merkez kopya
```

## Testler

Proje kökünden:

```bash
python -m unittest            # bütün testler (224)
python -m unittest -v tests.test_remote
```

ML paketleri kurulu değilse `test_ml` içindeki 4 test atlanır (skipped); diğerleri çalışır.

## Kod haritası

| Dosya | İçerik |
| --- | --- |
| `gel/cli.py` | Komut satırı ayrıştırma ve komutlar |
| `gel/repository.py` | Depo bulma/oluşturma, config |
| `gel/objects.py` | Obje deposu: okuma, yazma, SHA, isim çözme |
| `gel/trees.py` | Tree objesi, tree okuma/yazma |
| `gel/index.py` | Index okuma/yazma, `add` |
| `gel/rm.py`, `gel/ignore.py` | `rm`, `.gelignore` |
| `gel/diff.py`, `gel/ml/` | Staged diff ve ML (`commit --suggest`; model `ml/model.joblib`, eğitim `ml/train.py`) |
| `gel/commits.py` | Commit/tag objesi, commit oluşturma, log |
| `gel/refs.py` | Ref'ler, packed-refs, HEAD |
| `gel/branches.py`, `gel/checkout.py`, `gel/tags.py`, `gel/status.py` | `branch`, `checkout`, `tag`, `status` |
| `gel/remote.py` | `remote`, `fetch`, `push`, `pull`, `clone` |
| `tests/` | unittest testleri |

## Ekip ve iş bölümü

| Kişi | Sorumlu olduğu kısımlar | Komutlar |
| --- | --- | --- |
| Mustafa Yusuf Curabaz | Depo oluşturma, obje deposu, tree'ler, uzak depo | `init`, `hash-object`, `cat-file`, `ls-tree`, `remote`, `clone`, `fetch`, `push`, `pull` |
| Hamza Eskiadam | Index, staging, ignore, staged diff, makine öğrenmesi | `ls-files`, `add`, `rm`, `check-ignore`, `commit --suggest` |
| Selim Kadir Yaşar | Commit, geçmiş, ref'ler, dallar, dal değiştirme, etiketler, durum | `commit`, `log`, `rev-parse`, `show-ref`, `branch`, `checkout`, `tag`, `status` |

Not: Geliştirme sırasında bazı parçalar ekip içinde el değiştirdi, bu yüzden commit geçmişindeki
yazarlar her zaman yukarıdaki tabloyla birebir örtüşmez. Kesin sorumluluk dağılımı bu tablodur.

## Kaynaklar

- Write yourself a Git (WYAG): https://wyag.thb.lt/
- Git iç yapısı: https://git-scm.com/book/en/v2/Git-Internals-Plumbing-and-Porcelain
