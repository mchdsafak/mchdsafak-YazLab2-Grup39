# Sabit ve adaptif kontrol karşılaştırması

Her senaryoda iki kontrol yöntemi aynı üç rota dosyasını kullandı (42, 43 ve 44). Her koşu 900 simülasyon saniyesi sürdü. 18 koşuda gönderilen 97.200 kaydın tamamı Spark'ta işlendi. Hiçbir koşu gerçek zamanın gerisinde kalmadı.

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
| Ana yol yoğun | Bekleme süresi (sn) | 32.05 ± 3.17 | 25.99 ± 1.73 | %-18.9 | %+18.9 | 3+3 |
| Ana yol yoğun | Kuyruk uzunluğu (araç) | 3.41 ± 0.39 | 2.76 ± 0.17 | %-19.2 | %+19.2 | 3+3 |
| Ana yol yoğun | Seyahat süresi (sn) | 122.56 ± 3.90 | 114.87 ± 2.92 | %-6.3 | %+6.3 | 3+3 |
| Ana yol yoğun | Throughput (araç/saat) | 2121.33 ± 65.03 | 2121.33 ± 65.03 | %+0.0 | %+0.0 | 3+3 |
| Ana yol yoğun | Ortalama hız (m/s) | 7.12 ± 0.25 | 7.60 ± 0.19 | %+6.7 | %+6.7 | 3+3 |
| Ana yol yoğun | Duruş sayısı (duruş/araç) | 1.62 ± 0.09 | 1.46 ± 0.06 | %-10.3 | %+10.3 | 3+3 |
| Yan yol yoğun | Bekleme süresi (sn) | 39.00 ± 0.49 | 34.87 ± 1.98 | %-10.6 | %+10.6 | 3+3 |
| Yan yol yoğun | Kuyruk uzunluğu (araç) | 3.53 ± 0.14 | 3.32 ± 0.23 | %-6.0 | %+6.0 | 3+3 |
| Yan yol yoğun | Seyahat süresi (sn) | 128.52 ± 0.63 | 125.24 ± 1.94 | %-2.5 | %+2.5 | 3+3 |
| Yan yol yoğun | Throughput (araç/saat) | 1878.67 ± 40.86 | 1913.33 ± 52.20 | %+1.8 | %+1.8 | 3+3 |
| Yan yol yoğun | Ortalama hız (m/s) | 6.52 ± 0.07 | 6.77 ± 0.13 | %+3.9 | %+3.9 | 3+3 |
| Yan yol yoğun | Duruş sayısı (duruş/araç) | 1.55 ± 0.05 | 1.52 ± 0.03 | %-1.9 | %+1.9 | 3+3 |

## Sistem

Karar gecikmesi: son ölçümden kararın simülasyona ulaşmasına kadar. Uçtan uca: ışığın güvenle değiştiği ana kadar.

| Senaryo | Uygulanan karar | Karar gecikmesi (sn) | Uçtan uca (sn) | Mesaj/sn (koşu başına) |
|---|---|---|---|---|
| Normal | 0 | - | - | 6.0 |
| Ana yol yoğun | 10 | 1.02 | 1.02 | 6.0 |
| Yan yol yoğun | 17 | 1.01 | 3.48 | 6.0 |
