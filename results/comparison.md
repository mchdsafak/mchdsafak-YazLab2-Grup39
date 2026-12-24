# Sabit ve adaptif kontrol karşılaştırması

Her senaryoda iki kontrol yöntemi aynı üç rota dosyasını kullandı (42, 43 ve 44). Her koşu 900 simülasyon saniyesi sürdü. 18 koşuda toplam 97.200 mesaj gönderildi. Gönderim hatası kaydedilmedi.

Yan yol yoğun senaryosunda sabit kontrolün 43 ve 44 numaralı koşularında simülasyon saati gerçek zamanın en fazla 1,84 ve 6,25 saniye gerisinde kaldı. Bu iki koşu 1 saniyelik uyarı eşiğini aştı ve ortalamalara dahil edildi.

Bu klasör teslim sonuçlarını içerir. Yeni deneyler `output/results/` altına yazılır.

Değerler seed'lerin ortalaması ± standart sapmasıdır. İyileşme pozitifse adaptif kontrol daha iyidir.

| Senaryo | Metrik | Sabit | Adaptif | Değişim | İyileşme | Koşu |
|---|---|---|---|---|---|---|
| Normal | Bekleme süresi (sn) | 26.95 ± 2.88 | 26.95 ± 2.88 | %+0.0 | %+0.0 | 3+3 |
| Normal | Kuyruk uzunluğu (araç) | 2.27 ± 0.29 | 2.27 ± 0.29 | %+0.0 | %+0.0 | 3+3 |
| Normal | Seyahat süresi (sn) | 111.62 ± 3.20 | 111.62 ± 3.20 | %+0.0 | %+0.0 | 3+3 |
| Normal | Throughput (araç/saat) | 1634.67 ± 88.03 | 1634.67 ± 88.03 | %+0.0 | %+0.0 | 3+3 |
| Normal | Ortalama hız (m/s) | 7.66 ± 0.27 | 7.66 ± 0.27 | %+0.0 | %+0.0 | 3+3 |
| Normal | Duruş sayısı (duruş/araç) | 1.28 ± 0.06 | 1.28 ± 0.06 | %+0.0 | %+0.0 | 3+3 |
| Ana yol yoğun | Bekleme süresi (sn) | 32.05 ± 3.17 | 26.39 ± 1.04 | %-17.7 | %+17.7 | 3+3 |
| Ana yol yoğun | Kuyruk uzunluğu (araç) | 3.41 ± 0.39 | 2.80 ± 0.13 | %-17.9 | %+17.9 | 3+3 |
| Ana yol yoğun | Seyahat süresi (sn) | 122.56 ± 3.90 | 115.27 ± 2.25 | %-5.9 | %+5.9 | 3+3 |
| Ana yol yoğun | Throughput (araç/saat) | 2121.33 ± 65.03 | 2116.00 ± 59.19 | %-0.3 | %-0.3 | 3+3 |
| Ana yol yoğun | Ortalama hız (m/s) | 7.12 ± 0.25 | 7.56 ± 0.11 | %+6.1 | %+6.1 | 3+3 |
| Ana yol yoğun | Duruş sayısı (duruş/araç) | 1.62 ± 0.09 | 1.47 ± 0.05 | %-9.3 | %+9.3 | 3+3 |
| Yan yol yoğun | Bekleme süresi (sn) | 39.00 ± 0.49 | 34.13 ± 1.11 | %-12.5 | %+12.5 | 3+3 |
| Yan yol yoğun | Kuyruk uzunluğu (araç) | 3.53 ± 0.14 | 3.28 ± 0.22 | %-7.1 | %+7.1 | 3+3 |
| Yan yol yoğun | Seyahat süresi (sn) | 128.52 ± 0.63 | 124.32 ± 0.94 | %-3.3 | %+3.3 | 3+3 |
| Yan yol yoğun | Throughput (araç/saat) | 1878.67 ± 40.86 | 1909.33 ± 44.24 | %+1.6 | %+1.6 | 3+3 |
| Yan yol yoğun | Ortalama hız (m/s) | 6.52 ± 0.07 | 6.82 ± 0.08 | %+4.7 | %+4.7 | 3+3 |
| Yan yol yoğun | Duruş sayısı (duruş/araç) | 1.55 ± 0.05 | 1.50 ± 0.03 | %-3.0 | %+3.0 | 3+3 |

## Sistem

Karar gecikmesi: son ölçümden kararın simülasyona ulaşmasına kadar. Uçtan uca: ışığın güvenle değiştiği ana kadar.

| Senaryo | Uygulanan karar | Karar gecikmesi (sn) | Uçtan uca (sn) | Mesaj/sn (koşu başına) |
|---|---|---|---|---|
| Normal | 0 | - | - | 6.0 |
| Ana yol yoğun | 11 | 1.92 | 2.10 | 6.0 |
| Yan yol yoğun | 19 | 2.02 | 3.44 | 6.0 |
