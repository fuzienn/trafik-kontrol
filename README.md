# Adaptif Trafik Sinyal Kontrol Sistemi

SUMO'da çalışan gerçek bir yol ağının trafiğini Kafka ve Spark ile canlı izleyen, yoğunluk
eşikleri aşıldığında kavşakların sinyal planını otomatik değiştiren prototip sistem.
Makine öğrenmesi kullanılmaz; kararlar ölçülebilir göstergelere ve açık eşik kurallarına dayanır.

![Mimari](docs/architecture.svg)

Proje raporu: [`docs/rapor.pdf`](docs/rapor.pdf)

## Hızlı başlangıç

Gerekenler: Docker Desktop (veya Docker Engine + Compose v2), en az 6 GB boş RAM. İlk kurulumda
yaklaşık 4 GB image indirilir.

```sh
docker compose up --build
```

- **Dashboard:** http://localhost:3000 (giriş gerekmez)
- Simülasyon, akış hazır olunca kendiliğinden başlar; 2x hızda yaklaşık 15 dakika sürer.
- Üstteki **Koşu** kutusundan izlenecek koşu seçilir.
- Durdurmak için `docker compose down`, saklanan verileri de silmek için `docker compose down -v`.

![Dashboard](docs/dashboard.png)

Simülasyon bitince servisler açık kalır. Başka bir senaryo çalıştırmak için:

```sh
docker compose run --rm -e SCENARIO=demand_surge -e CONTROL_MODE=adaptive -e SEED=1 sumo-bridge
```

| Değişken | Değerler |
|---|---|
| `SCENARIO` | `normal`, `demand_surge`, `lane_closure`, `side_surge` |
| `CONTROL_MODE` | `fixed` (sabit zamanlı), `adaptive` (eşik tabanlı) |
| `SEED` | Rastgele tohum; aynı senaryo ve tohum her zaman aynı araçları üretir |

> Windows'ta komutları WSL veya Git Bash içinde çalıştırın.

## Nasıl çalışır?

1. **sumo-bridge**, SUMO'yu TraCI ile adım adım yürütür. Her simülasyon saniyesinde her kavşağın
   kuyruk, bekleme, hız ve doluluk verisini zaman damgasıyla `traffic.raw` topic'ine yazar.
2. **spark** (Structured Streaming), veriyi 10 saniyelik pencerelerde işler; ana ve yan yol için
   göstergeleri ve yoğunluk seviyesini (düşük, orta, yüksek) hesaplar. Sonucu `traffic.metrics`
   topic'ine ve ClickHouse'a yazar. Karar vermez.
3. **decision**, göstergelere eşik kurallarını uygular ve gerekirse `traffic.control` topic'ine
   plan değişikliği yazar.
4. **sumo-bridge** planı SUMO'da uygular, uçtan uca gecikmeyi ClickHouse'a kaydeder.
5. **grafana**, üç kavşağın durumunu, planları, karar çizelgesini ve sistem ölçümlerini gösterir.

### Karar kuralı

- Kuyruk 8 aracı **veya** doluluk %40'ı aşarsa yön yoğun sayılır; ancak kuyruk 2 aracın **ve**
  doluluk %12'nin altına inince normale döner (hysteresis).
- Yalnız ana yol yoğunsa `main_priority`, yalnız yan yol yoğunsa `side_priority`, diğer
  durumlarda `balanced` planı istenir.
- Aynı istek 3 ardışık pencerede sürerse plan değişir. Aynı kavşakta iki değişiklik arasında
  en az 120 simülasyon saniyesi geçer.

Tüm eşikler [`config/thresholds.yaml`](config/thresholds.yaml) dosyasındadır.

## Yol ağı ve senaryolar

![Yol ağı](docs/network.png)

Ağ, İzmit (Kocaeli) merkezinde D-100'e paralel ana yol üzerindeki üç bağlantılı ışıklı kavşaktan
oluşur ve OpenStreetMap verisinden üretilmiştir. Ayrıntılar: [`sumo/network/README.md`](sumo/network/README.md)

| Senaryo | Durum (300–900. saniyeler arası) |
|---|---|
| `normal` | Düşük-orta talep, bozulma yok |
| `demand_surge` | Doğudan batıya talep 600'den 1400 araç/saate çıkar |
| `lane_closure` | Ana yol talebi 750 araç/saat; K2 girişinde bir şerit kapanır |
| `side_surge` | Yan yolların talebi 200 ve 150'den 900 araç/saate çıkar |

## Deneyler

```sh
bash experiments/run_experiments.sh        # aynı anda 12 koşu
bash experiments/run_experiments.sh 4      # daha zayıf bilgisayar için
```

Her senaryo sabit ve adaptif kontrolle, 3 tohumla çalıştırılır. Aynı senaryo ve tohumda rota
dosyaları birebir aynıdır; analiz betiği bunu denetler. Eşikler, deneylerde kullanılmayan
tohumlarla (11, 12, 13) seçilmiştir. Sonuçlar `results/summary` ve `results/figures`
klasörlerine yazılır.

### Sonuçlar

3 tohumun ortalaması. Tüm metrikler, standart sapmalar ve sistem ölçümleri:
[`results/summary/tables.md`](results/summary/tables.md)

| Senaryo | Bekleme: sabit → adaptif | Kuyruk | Seyahat süresi | Throughput |
|---|---|---|---|---|
| Normal | 45,4 → 39,1 sn | −%12,7 | −%3,5 | aynı |
| Ani talep artışı | 179,5 → 92,4 sn | −%49,3 | −%24,6 | +%15,3 |
| Şerit kapanması | 97,3 → 54,6 sn | −%38,3 | −%20,4 | aynı |
| Yan yoldan katılım | 183,6 → 123,8 sn | −%31,3 | −%18,6 | +%10,1 |

![Kuyruk](results/figures/queue_over_time.png)

- **Uçtan uca gecikme:** Penceredeki son verinin SUMO'da üretilmesinden kararın uygulanmasına
  kadar ortanca 3,5 sn, en yüksek 4,0 sn.
- **Akış:** 18 koşu aynı anda çalışırken saniyede yaklaşık 108 kayıt işlendi, eksik pencere yok.
- **Sınır:** Bu ağda ana yol baskındır. Ana yola sürekli öncelik veren sabit bir plan, denenen
  dört senaryoda da adaptif kontrolden daha az bekleme verdi (`tables.md`, ek karşılaştırma).
  Adaptif kontrolün üstünlüğü dengeli sabit plana göredir.

## Klasörler

| Klasör | İçerik |
|---|---|
| `config/` | Kavşaklar, sinyal planları, senaryolar, eşikler |
| `sumo/` | Yol ağı ve senaryo üreticisi |
| `services/` | `sumo_bridge` ve `decision` servisleri |
| `spark/jobs/` | Spark akış işi |
| `clickhouse/`, `grafana/` | Tablo şeması ve dashboard |
| `experiments/`, `results/` | Deney betikleri ve sonuçlar |
| `docker/` | Image tanımları |

Bağlantı, topic, hız ve pencere ayarları [`.env`](.env) dosyasındadır.

### Başka bir yol ağı kullanmak

1. `sumo/network/build_network.sh` ile yeni ağı üretin (`OSM_FILE`, `BOUNDARY`, `OUT` değişkenleri).
2. `config/network.yaml` içinde ağ dosyasını, kavşakları ve yaklaşım yollarını tanımlayın.
3. `python sumo/network/build_plans.py` ile sinyal planlarını üretin.
4. `config/scenarios.yaml` içindeki akışları yeni ağın yollarına göre düzenleyin.

Kod değişikliği gerekmez.

### Testler

```sh
docker compose run --rm --no-deps -w /app/services/decision decision python -m unittest -v
```

## Kullanılan kaynaklar

Harita verisi © [OpenStreetMap](https://www.openstreetmap.org/copyright) katkıcıları (ODbL).
Eclipse SUMO 1.29, Apache Kafka 3.9.1, Apache Spark 3.5.5, ClickHouse 24.8, Grafana 11.6,
Python kütüphaneleri: traci, confluent-kafka, clickhouse-connect, PyYAML, matplotlib.
