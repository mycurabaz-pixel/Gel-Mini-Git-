"""İzole ML modülü (`gel commit --suggest`).

Bağımlılık güvenliği kuralı: Bu paket `scikit-learn` veya `joblib` olmadan da
içe aktarılabilir. ML bağımlılıkları yalnızca `--suggest` veya eğitim betiği
çalıştırıldığında yüklenir; çekirdek `gel` komutları asla etkilenmez.
"""
