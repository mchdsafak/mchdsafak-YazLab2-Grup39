# Kafka mesaj formatı (taslak)

Simülasyon tarafının yazıp Spark tarafının okuyacağı verinin tanımı. Alan adı
değişecekse önce burada değiştirilir.

## Topic'ler

| Topic | Yazan | Okuyan | Key |
|---|---|---|---|
| `traffic.raw` | Simülasyon üreticisi | Spark | `junction_id` |
| `traffic.metrics` | Spark | Karar servisi | `junction_id` |
| `traffic.decisions` | Karar servisi | Simülasyon (TraCI) | `junction_id` |

Değerler UTF-8 JSON'dur. Topic adları `config/settings.yaml` içindedir.

## Bağlantı

Simülasyon Windows'ta, Docker'ın dışında çalışır. Bu yüzden Kafka'nın iki listener'ı olmalı:

| Kim bağlanıyor | Adres |
|---|---|
| Docker içindeki servisler (Spark, karar servisi) | `traffic-kafka:9092` |
| Bilgisayardaki simülasyon üreticisi | `localhost:29092` |

Üreticinin adresi `KAFKA_BOOTSTRAP_SERVERS` ortam değişkeniyle değiştirilebilir.

## traffic.raw

Her simülasyon saniyesinde, kavşak ve kol başına bir mesaj: 3 kavşak x 2 kol = 6.

```json
{
  "run_id": "normal_fixed_42",
  "junction_id": "ethem_efendi",
  "approach": "main",
  "sim_time": 300.0,
  "produced_at": "2026-12-17T20:15:30.125+00:00",
  "signal_plan": "0",
  "signal_phase": 2,
  "vehicle_count": 22,
  "queue_length": 7,
  "mean_speed": 4.5,
  "mean_waiting_time": 1.09,
  "occupancy": 0.167
}
```

| Alan | Tür | Anlamı |
|---|---|---|
| `run_id` | string | Koşunun adı: senaryo, kontrol türü, seed |
| `junction_id` | string | `noyan`, `ethem_efendi`, `iskele` |
| `approach` | string | `main` ana yol, `side` yan yol |
| `sim_time` | double | Simülasyon saati (saniye) |
| `produced_at` | string | Verinin üretildiği gerçek zaman (UTC). Pencere ve gecikme hesabı için |
| `signal_plan` | string | O an çalışan sinyal planı |
| `signal_phase` | int | Planın kaçıncı fazında olduğu |
| `vehicle_count` | int | Koldaki araç sayısı |
| `queue_length` | int | Duran araç sayısı (hız < 0.1 m/s) |
| `mean_speed` | double, null | Ortalama hız (m/s). Araç yoksa `null` |
| `mean_waiting_time` | double | Araçların o anki kesintisiz bekleme süresi ortalaması (s) |
| `occupancy` | double | Doluluk, 0 ile 1 arası |

Bu mesajları `simulation/producer.py` üretir. Örnek: `normal_fixed_42` = normal senaryo, sabit zamanlı kontrol, seed 42.
Saniyede 6 mesaj gider; simülasyon gerçek zaman hızında çalışır.

## traffic.metrics (Kişi B ile kesinleşecek)

```json
{
  "run_id": "normal_fixed_42",
  "junction_id": "ethem_efendi",
  "approach": "main",
  "window_start": "2026-12-17T20:15:30.000+00:00",
  "window_end": "2026-12-17T20:15:40.000+00:00",
  "last_produced_at": "2026-12-17T20:15:39.980+00:00",
  "record_count": 10,
  "avg_queue_length": 8.4,
  "avg_speed": 4.1,
  "avg_waiting_time": 3.2,
  "avg_occupancy": 0.18
}
```

`last_produced_at`, penceredeki en son verinin `produced_at` değeridir. Uçtan uca
gecikme = kararın uygulandığı an - `last_produced_at`.

Simülasyon her uygulanan karar için iki değeri `decisions.json` dosyasına yazar:
`delivery_latency` (karar simülasyona ulaşana kadar) ve `end_to_end_latency` (ışık
güvenle değişene kadar; yeni planın ışıklarının mevcutla aynı olması beklenir).

## traffic.decisions

```json
{
  "run_id": "normal_adaptive_42",
  "junction_id": "ethem_efendi",
  "signal_plan": "main_priority",
  "previous_plan": "fixed",
  "main_level": "high",
  "side_level": "low",
  "reason": "3 pencere üst üste: ana yol high (9.9 araç), yan yol low (1.3 araç)",
  "decided_at": "2026-12-17T20:15:41.300+00:00",
  "last_produced_at": "2026-12-17T20:15:39.980+00:00"
}
```

Planlar: `fixed`, `main_priority`, `side_priority` (`config/signal_plans.yaml`).
Düzeyler: `low`, `medium`, `high` (`config/decision.yaml`).

Karar servisi (`control/decision_service.py`) yalnızca `run_id` içinde `_adaptive_`
geçen koşulara karar üretir. Mesaj yalnızca plan değişeceği zaman gönderilir.
10 kaydın en az 8'ini içermeyen pencereleri ve tekrar gelen pencereleri atlar.

## Birlikte karar verilecekler

1. Pencere süresi (öneri: 10 saniye) ve watermark
2. Pencerenin `produced_at` ile hesaplanması; bunun için simülasyon gerçek zaman
   hızında çalışmalı
3. Araç başına ayrı bir `traffic.vehicles` topic'i gerekli mi (seyahat süresi
   deney sonunda SUMO çıktısından da alınabilir)
