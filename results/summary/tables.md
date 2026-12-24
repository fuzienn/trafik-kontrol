# Deney sonuçları

Deney: `exp20261224`. Değerler 3 tohumun ortalaması ± standart sapmasıdır.

## Sabit ve adaptif kontrol

| Senaryo | Metrik | Sabit | Adaptif | Değişim | Adaptif |
|---|---|---|---|---|---|
| Normal | Ortalama bekleme (sn/araç) | 45.4 ± 4.7 | 39.1 ± 3.9 | -13.7% | iyi |
| Normal | Ortalama kuyruk (araç) | 11.6 ± 1.5 | 10.1 ± 1.3 | -12.7% | iyi |
| Normal | Ortalama seyahat süresi (sn/araç) | 190.8 ± 9.5 | 184.1 ± 6.6 | -3.5% | iyi |
| Normal | Throughput (araç) | 467 ± 17 | 467 ± 17 | +0.0% | = |
| Normal | Ortalama hız (m/sn) | 8.52 ± 0.39 | 8.82 ± 0.28 | +3.6% | iyi |
| Normal | Duruş sayısı (duruş/araç) | 1.76 ± 0.21 | 1.72 ± 0.15 | -2.1% | iyi |
| Ani talep artışı | Ortalama bekleme (sn/araç) | 179.5 ± 7.9 | 92.4 ± 15.1 | -48.5% | iyi |
| Ani talep artışı | Ortalama kuyruk (araç) | 47.4 ± 2.3 | 24.0 ± 4.1 | -49.3% | iyi |
| Ani talep artışı | Ortalama seyahat süresi (sn/araç) | 406.9 ± 18.3 | 306.9 ± 25.0 | -24.6% | iyi |
| Ani talep artışı | Throughput (araç) | 522 ± 8 | 602 ± 8 | +15.3% | iyi |
| Ani talep artışı | Ortalama hız (m/sn) | 3.86 ± 0.20 | 5.38 ± 0.46 | +39.3% | iyi |
| Ani talep artışı | Duruş sayısı (duruş/araç) | 9.64 ± 1.09 | 7.07 ± 1.27 | -26.6% | iyi |
| Şerit kapanması | Ortalama bekleme (sn/araç) | 97.3 ± 10.8 | 54.6 ± 5.5 | -43.9% | iyi |
| Şerit kapanması | Ortalama kuyruk (araç) | 22.2 ± 2.6 | 13.7 ± 1.4 | -38.3% | iyi |
| Şerit kapanması | Ortalama seyahat süresi (sn/araç) | 280.4 ± 16.2 | 223.2 ± 10.1 | -20.4% | iyi |
| Şerit kapanması | Throughput (araç) | 519 ± 15 | 519 ± 15 | +0.0% | = |
| Şerit kapanması | Ortalama hız (m/sn) | 5.83 ± 0.32 | 7.32 ± 0.31 | +25.5% | iyi |
| Şerit kapanması | Duruş sayısı (duruş/araç) | 4.96 ± 0.57 | 3.10 ± 0.56 | -37.6% | iyi |
| Yan yoldan katılım | Ortalama bekleme (sn/araç) | 183.6 ± 12.7 | 123.8 ± 19.3 | -32.6% | iyi |
| Yan yoldan katılım | Ortalama kuyruk (araç) | 42.5 ± 5.6 | 29.2 ± 4.1 | -31.3% | iyi |
| Yan yoldan katılım | Ortalama seyahat süresi (sn/araç) | 373.5 ± 14.2 | 304.1 ± 21.8 | -18.6% | iyi |
| Yan yoldan katılım | Throughput (araç) | 641 ± 21 | 706 ± 20 | +10.1% | iyi |
| Yan yoldan katılım | Ortalama hız (m/sn) | 4.07 ± 0.17 | 5.17 ± 0.36 | +27.1% | iyi |
| Yan yoldan katılım | Duruş sayısı (duruş/araç) | 9.02 ± 0.66 | 6.86 ± 0.72 | -24.0% | iyi |

## Ek karşılaştırma: ana yola sürekli öncelik

| Bekleme (sn/araç) | Sabit (dengeli) | Adaptif | Sabit (ana yol öncelikli) |
|---|---|---|---|
| Normal | 45.4 ± 4.7 | 39.1 ± 3.9 | 24.1 ± 1.1 |
| Ani talep artışı | 179.5 ± 7.9 | 92.4 ± 15.1 | 63.9 ± 12.4 |
| Şerit kapanması | 97.3 ± 10.8 | 54.6 ± 5.5 | 26.3 ± 1.7 |
| Yan yoldan katılım | 183.6 ± 12.7 | 123.8 ± 19.3 | 94.5 ± 9.4 |

## Uçtan uca gecikme

| Senaryo | Plan değişikliği | Ortanca (ms) | %95 (ms) | En yüksek (ms) | SUMO→Spark (ort.) | Spark→karar (ort.) | Karar→SUMO (ort.) |
|---|---|---|---|---|---|---|---|
| Normal | 34 | 3996 | 3999 | 4001 | 3322 | 119 | 321 |
| Ani talep artışı | 26 | 3497 | 3500 | 3501 | 3302 | 116 | 79 |
| Şerit kapanması | 40 | 3997 | 4000 | 4001 | 3377 | 117 | 353 |
| Yan yoldan katılım | 45 | 3498 | 3999 | 4002 | 3314 | 120 | 273 |
| Tümü | 145 | 3499 | 3999 | 4002 | 3331 | 118 | 272 |

## Akış

| Ölçüm | Değer |
|---|---|
| Koşu / kavşak serisi | 36 / 108 |
| İşlenen kayıt | 193.887 |
| Ortalama akış (kayıt/sn) | 107.6 |
| Spark işleme hızı, ortalama (kayıt/sn) | 509 |
| Mikro grup süresi, ortalama / %95 (ms) | 215 / 249 |
| Veri sürekliliği (gelen / beklenen kayıt) | %100.00 |
| Eksik pencere | 0 |
