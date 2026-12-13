# Adım 9: `gel branch`

Dal, `.gel/refs/heads/` altında içinde bir commit SHA'sı yazan küçük bir dosyadır.
Dal açmak bu dosyayı yazmak, silmek dosyayı silmektir.

> İş bölümü: **Kişi 3** (Selim). Repoya 29 Kasım'da girdi.

Kaynaklar: Video [04:15:13 branch](https://www.youtube.com/watch?v=g2cfjDENSyw&t=15313s)

## Deneme

```powershell
cd D:\GelMiniGit\Denemeler\deneme7
gel branch                     # * main
gel branch yan                 # HEAD'de yeni dal
gel branch eski <kısa-sha>     # verilen commit'te dal
gel branch                     #   eski / * main / yan  (git ile aynı sıra)
gel branch -d yan              # main'e birleştirilmişse siler
gel branch -D eski             # her durumda siler
```

## Kod nerede

| Dosya | Ne var |
| --- | --- |
| `gel/branches.py` | `branch_check_name`, `branch_list`, `branch_create`, `branch_delete` |
| `gel/commits.py` | `is_ancestor(repo, ata, torun)`: `-d`'nin "birleştirilmiş mi" kontrolü |
| `tests/test_branch.py` | 19 test |

## Püf noktalar

- Üzerinde bulunulan dal silinemez. `-d`, dalın commit'i HEAD'in geçmişinde değilse reddeder.
- `ozellik/ziplama` gibi adlar klasör açar; dal silinince boş kalan klasör de silinir.
- Sadece `packed-refs` içinde duran dallar (git `gc` sonrası) gel ile silinemiyor.
