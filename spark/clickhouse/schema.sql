-- ClickHouse tabloları. scripts/init_services.py her açılışta çalıştırır; var olana dokunmaz.
-- Spark bir pencereyi doldukça yeniden gönderir. ReplacingMergeTree en son halini tutar;
-- birleştirme arka planda yapıldığı için sorgularda FINAL kullanılmalıdır.

-- Kavşak ve kol başına 10 saniyelik pencereler
CREATE TABLE IF NOT EXISTS traffic_metrics (
    run_id String,
    junction_id String,
    approach String,
    window_start DateTime64(3, 'UTC'),
    window_end DateTime64(3, 'UTC'),
    last_produced_at DateTime64(3, 'UTC'),
    record_count UInt32,
    signal_plan String,
    avg_vehicle_count Float64,
    avg_queue_length Float64,
    avg_speed Nullable(Float64),   -- pencere boyunca araç yoksa NULL
    avg_waiting_time Float64,
    avg_occupancy Float64,
    processed_at DateTime64(3, 'UTC') DEFAULT now64(3)
) ENGINE = ReplacingMergeTree(processed_at)
ORDER BY (run_id, junction_id, approach, window_start);

-- Simülasyonda uygulanmış plan değişiklikleri ve gecikmeleri (saniye)
CREATE TABLE IF NOT EXISTS signal_decisions (
    run_id String,
    junction_id String,
    signal_plan String,
    previous_plan String,
    main_level String,
    side_level String,
    reason String,
    last_produced_at DateTime64(3, 'UTC'),
    decided_at DateTime64(3, 'UTC'),
    received_at DateTime64(3, 'UTC'),
    applied_at DateTime64(3, 'UTC'),
    applied_sim_time Float64,
    delivery_latency Float64,
    end_to_end_latency Float64
) ENGINE = ReplacingMergeTree
ORDER BY (run_id, junction_id, applied_at);

-- Spark'ın her mikro grupta işlediği kayıt sayısı ve hızı
CREATE TABLE IF NOT EXISTS stream_progress (
    batch_time DateTime64(3, 'UTC'),
    batch_id UInt64,
    input_rows UInt64,
    input_rows_per_second Float64,
    processed_rows_per_second Float64,
    batch_duration_ms UInt64
) ENGINE = MergeTree
ORDER BY batch_time;
