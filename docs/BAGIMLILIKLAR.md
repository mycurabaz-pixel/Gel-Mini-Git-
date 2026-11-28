# Ekipte Kişi 1'e (çekirdek) bağlı işler

Son güncelleme: 28 Kasım 2026. Biten adımlar: **1, 2, 3**. Kalan: **4** (Kişi 1).
Adım 3 iş bölümünde Kişi 3'ündü ama hazırlandı (Step3\ADIM-3.md); Kişi 3 adım 5'ten devam edebilir.

## Durum

| Kişi | Bekleyen iş | Bağlı olduğu adım | Gereken | Durum |
| --- | --- | --- | --- | --- |
| Herkes | Her yeni komut | 1 | CLI iskeleti, `COMMANDS`, `repo_find`, `repo_file/repo_dir`, test kalıbı | ✅ Karşılandı |
| Kişi 3 | Adım 3: `GelCommit`, `gel log` | 2 | `GelObject`, `OBJECT_TYPES`, `object_read`, `object_write` | ✅ Adımın kendisi de bitti |
| Kişi 3 | Adım 5: ref'ler, `rev-parse` | 2, 3 | `object_find` imzası; `refs.py` (`ref_resolve`, `head_branch`) başlangıç olarak hazır | ✅ Karşılandı, başlayabilir |
| Kişi 3 | Adım 7: `gel commit` | 3, **4** | `GelCommit` ✅; `GelTree` + tree yazma (doğru sıralama) | ⏳ Adım 4'ü bekliyor |
| Kişi 3 | Adım 9: `gel branch` | 3 | `ref_resolve`, `head_branch` | ✅ Karşılandı (adım 5'le birlikte) |
| Kişi 3 | Adım 10: `gel checkout` | 3, **4** | `GelCommit.tree` ✅; tree okuma/gezme | ⏳ Adım 4'ü bekliyor |
| Kişi 2 | Adım 6: index okuma, `ls-files` | 1 | `repo_file` (`.gel/index` yolu) | ✅ Karşılandı, başlayabilir |
| Kişi 2 | Adım 7: `gel add` (blob yazma) | 2 | `GelBlob`, `object_hash(veri, b"blob", repo)` | ✅ Karşılandı, başlayabilir |
| Kişi 2 | Adım 8: `gel status` | 3, **4** | HEAD'i çözme (`object_find(repo, "HEAD")`) ✅; HEAD tree'sini `{yol: sha}` olarak açma | ⏳ Adım 4'ü bekliyor |
| Kişi 2 | ML: `commit --suggest` | 2 | `object_read` ile blob okuma | ✅ Karşılandı |
| Kişi 4 | Test altyapısı | 1 | `repo_create` + `run_gel` + `DepoTesti` kalıbı (`tests/`) | ✅ Karşılandı |
| Kişi 4 | `push` / `fetch` obje kopyalama | 2 | `object_path(repo, sha)` | ✅ Karşılandı |
| Kişi 4 | `reachable()` | 2, 3, **4** | `object_read` ✅, `GelCommit.parents/.tree` ✅; tree girdilerini listeleme | ⏳ Adım 4'ü bekliyor (commit gezme kısmı yazılabilir) |
| Kişi 4 | `remote add` | 1 | Config'i diske geri yazan `repo_config_write(repo)` | ❌ Eksik, küçük iş (Kişi 1) |

## Senden beklenenler (Kişi 1)

1. **Adım 4: `GelTree`, tree ayrıştırma/yazma, sıralama kuralı, `gel ls-tree`.** Hedef **1 Aralık**.
   Dört iş bunu bekliyor: Kişi 3'ün commit (7) ve checkout'u (10), Kişi 2'nin status'u (8),
   Kişi 4'ün `reachable()`'ı. Teslim etmen gerekenler:
   - `GelTree` (`OBJECT_TYPES[b"tree"]` kaydı) ve girdi sınıfı (mod, yol, sha)
   - Tree'yi yazma: girdileri git'in kuralıyla sırala (klasör adları sonunda `/` varmış gibi)
   - Tree'yi okuma ve bir tree'yi düz `{yol: sha}` sözlüğüne açan yardımcı (status ve checkout için)
2. **`repo_config_write(repo)`**: Kişi 4'ün `remote add`'i için, 3 Aralık'tan önce. 10 dakikalık iş,
   adım 4'le birlikte yapılabilir.

## Şu an seni beklemeden başlayabilecekler

- **Kişi 2:** adım 6 (index okuma, `ls-files`) ve adım 7'nin `add` kısmı.
- **Kişi 3:** adım 5 (ref'ler, `rev-parse`, kısa SHA) ve adım 9 (`branch`).
- **Kişi 4:** test altyapısı, `push`/`fetch`'in obje kopyalama kısmı, `reachable()`'ın commit gezen kısmı.
