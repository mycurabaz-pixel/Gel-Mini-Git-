# Adım 10: `gel checkout`

Başka bir dala ya da commit'e geçer: çalışma klasörünü ve index'i o commit'in hâline getirir,
sonra HEAD'i değiştirir.

> İş bölümü: **Kişi 3** (Selim). 10 Aralık'ta PR #3 olarak geldi, 13 Aralık'ta main'e birleştirildi.
> Aynı PR'da opsiyonel `gel rm`, `gel tag` ve `.gelignore` / `gel check-ignore` da var.

Kaynaklar: WYAG [6.5 checkout](https://wyag.thb.lt/#checkout) ·
Video: [03:21:04 checkout](https://www.youtube.com/watch?v=g2cfjDENSyw&t=12064s)

## Deneme

```powershell
cd D:\GelMiniGit\Denemeler\deneme7
gel checkout -b yan                  # yeni dal aç ve geç
Set-Content -NoNewline -Path b.txt -Value "yan dal`n"
gel add b.txt; gel commit -m "yan dalda"
gel checkout main                    # b.txt diskten kalkar
gel checkout yan                     # b.txt geri gelir
gel checkout <kısa-sha>              # detached HEAD
gel checkout main
gel tag v1.0; gel tag -a v1.1 -m "sürüm"; gel tag
gel rm --cached b.txt                # sadece index'ten çıkar
Set-Content -Path .gelignore -Value "*.log"
gel check-ignore deneme.log          # deneme.log
```

## Kod nerede

| Dosya | Ne var |
| --- | --- |
| `gel/checkout.py` | `checkout_tree(repo, sha)` (çalışma klasörü + index, HEAD'e dokunmaz), `checkout`, `checkout_new_branch` |
| `gel/rm.py`, `gel/tags.py`, `gel/ignore.py` | opsiyonel komutlar |
| `tests/test_checkout.py`, `test_rm.py`, `test_tag.py`, `test_ignore.py` | 16 + 10 + 9 + 7 test |

## Püf noktalar

- Kaydedilmemiş değişiklik (staged ya da unstaged) varsa checkout reddedilir.
- Takip edilmeyen bir dosyanın üzerine yazılacaksa da reddedilir; o dosya kaybolmaz.
- `checkout_tree`, temizlik kontrolünü **şu anki HEAD'e göre** yapar. Dalı ilerletmeden önce çağrılmalı
  (pull bu sırayla kullanıyor).
