# Yol ağı

- **Konum:** İzmit / Kocaeli merkezi, D-100'e paralel ışıklı ana yol ile
  Cevdet Dengel Hoca Caddesi ve Alemdar Caddesi bağlantıları.
- **Kaynak:** © OpenStreetMap katkıcıları (ODbL). `izmit.osm.gz`, OSM API'sinden
  22 Aralık 2026'da `29.9185,40.7595,29.9385,40.7655` alanı için alındı.
- **Üretim:** `build_network.sh` → `izmit.net.xml`
- **Sinyal planları:** `config/network.yaml` → `python sumo/network/build_plans.py` → `plans.add.xml`

| Kavşak | Konum (enlem, boylam) | Yan yol |
|---|---|---|
| K1 | 40.7617, 29.9222 | Batı bağlantısı |
| K2 | 40.7616, 29.9252 | Cevdet Dengel Hoca Caddesi |
| K3 | 40.7617, 29.9287 | Alemdar Caddesi |

Kavşaklar aynı ana yol üzerinde birbirini izler: K1–K2 arası yaklaşık 230 m,
K2–K3 arası yaklaşık 280 m.

Işık konumları OSM'den gelir; gerçek faz süreleri OSM'de bulunmadığından
sinyal süreleri proje için tanımlanmıştır.
