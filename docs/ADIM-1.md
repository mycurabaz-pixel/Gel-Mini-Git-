# Adım 1: CLI iskeleti ve `gel init`

Bu adımın sonunda `gel init` gerçek git'in tanıdığı bir `.gel` deposu kuruyor ve
ekipteki herkesin yeni komut ekleyeceği iskelet hazır oluyor.

Kaynaklar: WYAG [2 Getting started](https://wyag.thb.lt/#getting-started),
[3.1–3.3](https://wyag.thb.lt/#init) · Video [00:03:01 CLI](https://www.youtube.com/watch?v=g2cfjDENSyw&t=181s),
[00:10:31 init](https://www.youtube.com/watch?v=g2cfjDENSyw&t=631s)

## Kurulum ve çalıştırma

```bash
cd gel                      # bu klasör (pyproject.toml'un olduğu yer)
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .            # artık terminalde `gel` komutu var

gel --help
gel init /tmp/deneme
```

Kurmadan denemek isterseniz: `python3 -m gel init /tmp/deneme`

### Windows

Windows'ta komut `python3` değil `py` (veya `python`). Python kurulu değilse
[python.org](https://www.python.org/downloads/windows/)'dan 3.10+ kurun ve kurulumda
**"Add python.exe to PATH"** kutusunu işaretleyin (ya da `winget install Python.Python.3.12`).
"Python was not found ... Microsoft Store" hatası alırsanız: Ayarlar > Uygulamalar >
Gelişmiş uygulama ayarları > Uygulama yürütme diğer adları'nda `python.exe` ve `python3.exe`
satırlarını kapatın, terminali yeniden açın.

```powershell
cd D:\GelMiniGit\gel
py -m venv .venv
.venv\Scripts\activate          # PowerShell hata verirse: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -e .
gel init D:\GelMiniGit\Denemeler\deneme1
py -m unittest -v               # git kurulu değilse 2 git testi "skipped" olur
```

## Test

```bash
python3 -m unittest -v      # 8 test, hepsi geçmeli (Windows: py -m unittest -v)
```

Elle kontrol (asıl kanıt bu: gerçek git bizim depomuzu tanıyor):

```bash
cd /tmp/deneme
git --git-dir=.gel --work-tree=. status
# On branch main
# No commits yet
```

## Dosyalar ne işe yarıyor

| Dosya | İçinde ne var | WYAG karşılığı |
| --- | --- | --- |
| `gel/cli.py` | argparse ile alt komutlar, `COMMANDS` sözlüğü, `main()` | 2 Getting started |
| `gel/repository.py` | `GEL_DIR`, `GelRepository`, `repo_path/repo_dir/repo_file`, `repo_create`, `repo_find` | 3.1, 3.2, 3.3 |
| `gel/__main__.py` | `python -m gel` ile çalıştırma | — |
| `tests/test_init.py` | init, repo_find ve gerçek git uyumu testleri | — |
| `pyproject.toml` | `pip install -e .` ile `gel` komutunu kurar | — |

## Kod nasıl çalışıyor

1. **`gel init <klasör>`** → `cli.main()` argümanları ayrıştırır, `COMMANDS["init"]`
   yani `cmd_init` çağrılır, o da `repo_create()`'i çağırır.
2. **`repo_create()`** şunu kurar:
   ```
   .gel/
   ├── HEAD           "ref: refs/heads/main"  (henüz commit yok, dal dosyası da yok)
   ├── config         [core] repositoryformatversion = 0 ...
   ├── description
   ├── info/exclude   ".gel/"  (git bizim klasörü untracked göstermesin diye)
   ├── branches/
   ├── objects/       adım 2'de blob/tree/commit'ler buraya yazılacak
   └── refs/heads/, refs/tags/
   ```
3. **`repo_find()`** bulunduğunuz klasörden başlayıp `/`'e kadar yukarı çıkar ve
   `.gel` olan ilk klasörü döndürür. Sonraki bütün komutlar depoyu bununla bulacak,
   böylece deponun alt klasörlerinde de çalışacaklar.
4. Hatalar `GelError` olarak fırlatılır, `main()` bunları yakalayıp
   `gel: hata: ...` basar ve 1 ile çıkar. Kullanıcıya Python traceback'i gösterilmez.

## WYAG'dan farklarımız

- Klasör `.git` değil `.gel`; ad sadece `GEL_DIR` sabitinde geçiyor.
- Varsayılan dal `master` değil `main`.
- WYAG `match` ile dağıtım yapıyor, biz `COMMANDS` sözlüğü kullanıyoruz (Python 3.10 öncesiyle de okunaklı).
- `.gel/info/exclude` yazıyoruz (WYAG yazmıyor).

## Yeni komut ekleme kuralı (adım 2'den itibaren herkes için)

1. `build_parser()` içine `sub.add_parser("komut", ...)` ve argümanlarını ekleyin.
2. `cmd_komut(args)` yazın; depoya ihtiyaç varsa ilk satır `repo = repo_find()`.
3. `COMMANDS` sözlüğüne ekleyin.
4. `tests/test_komut.py` yazın; mümkünse çıktıyı `git --git-dir=.gel ...` ile karşılaştırın.
5. `.gel` altındaki yolları her zaman `repo_file` / `repo_dir` ile üretin.

## Sıradaki adım

Adım 2: object deposu (`object_read`, `object_write`, `hash-object`, `cat-file`),
WYAG [4.1–4.7](https://wyag.thb.lt/#objects). `gel/objects.py` adında yeni bir modül olarak
eklenmesi önerilir.
