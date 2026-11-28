# Ekipte Kişi 1'e (çekirdek) bağlı işler

Son güncelleme: 28 Kasım 2026. Biten adımlar: **1, 2, 3, 4, 5, 6**. Kişi 1'in çekirdek adımları tamam; artık hiçbir iş Kişi 1'i beklemiyor.
Adım 3 ve 5 iş bölümünde Kişi 3'ündü ama hazırlandı (Step3, Step5); Kişi 3 adım 9 (`branch`) ve 7'nin commit kısmından devam edebilir.
Adım 6 iş bölümünde Kişi 2'nindi ama hazırlandı (Step6); Kişi 2 adım 7'de `index_write` + `gel add`, adım 8'de `status` ile devam edebilir.

## Durum

| Kişi | Bekleyen iş | Bağlı olduğu adım | Gereken | Durum |
| --- | --- | --- | --- | --- |
| Herkes | Her yeni komut | 1 | CLI iskeleti, `COMMANDS`, `repo_find`, `repo_file/repo_dir`, test kalıbı | ✅ Karşılandı |
| Kişi 3 | Adım 3: `GelCommit`, `gel log` | 2 | `GelObject`, `OBJECT_TYPES`, `object_read`, `object_write` | ✅ Adımın kendisi de bitti |
| Kişi 3 | Adım 5: ref'ler, `rev-parse` | 2, 3 | `object_find` imzası; `refs.py` | ✅ Adımın kendisi de bitti (`rev-parse`, `show-ref`, kısa SHA, etiketler) |
| Kişi 3 | Adım 7: `gel commit` | 3, **4** | `GelCommit` ✅; `tree_build` (index girdilerinden tree) ✅ | ✅ Karşılandı (index okuma ✅ adım 6; index yazma Kişi 2'nin adım 7'si) |
| Kişi 3 | Adım 9: `gel branch` | 3 | `ref_list`, `ref_create`, `ref_delete`, `head_branch` (adım 5) | ✅ Karşılandı |
| Kişi 3 | Adım 10: `gel checkout` | 3, **4** | `GelCommit.tree` ✅; `tree_walk` ✅ | ✅ Karşılandı (temizlik kontrolü için Kişi 2'nin status'u gerekli) |
| Kişi 2 | Adım 6: index okuma, `ls-files` | 1 | `repo_file` (`.gel/index` yolu) | ✅ Adımın kendisi de bitti (`index.py`, `ls-files`) |
| Kişi 2 | Adım 7: `gel add` (blob + index yazma) | 2, 6 | `object_hash(veri, b"blob", repo)` ✅; `index_read`, `GelIndexEntry` ✅ | ✅ Karşılandı, başlayabilir (`index_write`'ı kendisi yazacak) |
| Kişi 2 | Adım 8: `gel status` | 3, 4, 6 | `object_find(repo, "HEAD", fmt=b"tree")` ✅; `tree_to_dict` ✅; `index_to_dict`, `quote_path` ✅ | ✅ Karşılandı |
| Kişi 2 | ML: `commit --suggest` | 2 | `object_read` ile blob okuma | ✅ Karşılandı |
| Kişi 4 | Test altyapısı | 1 | `repo_create` + `run_gel` + `DepoTesti` kalıbı (`tests/`) | ✅ Karşılandı |
| Kişi 4 | `push` / `fetch` obje kopyalama | 2 | `object_path(repo, sha)` | ✅ Karşılandı |
| Kişi 4 | `reachable()` | 2, 3, **4** | `object_read` ✅, `GelCommit.parents/.tree` ✅; `tree_read(...).items` ✅ | ✅ Karşılandı |
| Kişi 4 | `remote add` | 1 | `repo_config_write(repo)` ✅ | ✅ Karşılandı |

## Senden beklenenler (Kişi 1)

Bağımlılık olarak bekleyen iş kalmadı. Takvimdeki sıradaki işlerin:
- 30 Kas–3 Ara: kod review (diğerlerinin PR'ları), 3 Aralık kapısı için entegrasyon.
- 4–6 Ara: hata mesajları; 7–9 Ara: Kişi 4'e push/pull desteği.

## Kim neyi bekliyor (Kişi 1 dışı)

- **Kişi 3'ün commit'i (7)** → Kişi 2'nin index yazma kısmı (adım 7, `add` / `index_write`). Okuma (adım 6) hazır.
- **Kişi 3'ün checkout'u (10)** → Kişi 2'nin status'undaki "çalışma klasörü temiz mi" kontrolü (adım 8).
- **Kişi 4'ün push/pull'u** → Kişi 3'ün checkout'u (pull'da çalışma klasörünü güncellemek için).
