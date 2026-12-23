-- Tablolar CLICKHOUSE_DB ile verilen veritabanında oluşturulur.
-- run_id tek bir simülasyon koşusunu tanımlar.

-- Spark'ın pencere bazlı kavşak göstergeleri.
-- Spark bir mikro grubu yeniden yazarsa aynı pencere tekilleşir (sorguda FINAL kullanın).
CREATE TABLE IF NOT EXISTS intersection_metrics
(
    run_id         LowCardinality(String),
    scenario       LowCardinality(String),
    control_mode   LowCardinality(String),
    seed           UInt32,
    intersection   LowCardinality(String),
    window_start   DateTime64(3, 'UTC'),
    window_end     DateTime64(3, 'UTC'),
    sim_time       Float64,                  -- penceredeki son simülasyon anı (sn)
    plan           LowCardinality(String),   -- pencere sonundaki aktif plan
    main_queue     Float64,                  -- araç
    side_queue     Float64,
    main_wait      Float64,                  -- araç başına bekleme (sn)
    side_wait      Float64,
    main_speed     Float64,                  -- m/sn
    side_speed     Float64,
    main_occupancy Float64,                  -- %
    side_occupancy Float64,
    main_level     LowCardinality(String),   -- low | medium | high
    side_level     LowCardinality(String),
    level          LowCardinality(String),   -- iki yönün yüksek olanı
    records        UInt32,                   -- pencerede işlenen kayıt sayısı
    produced_at    DateTime64(3, 'UTC'),     -- penceredeki son kaydın SUMO'da üretildiği an
    processed_at   DateTime64(3, 'UTC')
)
ENGINE = ReplacingMergeTree(processed_at)
ORDER BY (run_id, intersection, window_start);

-- SUMO'da uygulanan plan değişiklikleri ve uçtan uca gecikme.
CREATE TABLE IF NOT EXISTS plan_changes
(
    run_id        LowCardinality(String),
    scenario      LowCardinality(String),
    seed          UInt32,
    intersection  LowCardinality(String),
    sim_time      Float64,
    old_plan      LowCardinality(String),
    new_plan      LowCardinality(String),
    reason        String,
    produced_at   DateTime64(3, 'UTC'),      -- karara yol açan son verinin üretildiği an
    processed_at  DateTime64(3, 'UTC'),      -- Spark'ın pencereyi yazdığı an
    decided_at    DateTime64(3, 'UTC'),      -- karar servisinin kararı verdiği an
    applied_at    DateTime64(3, 'UTC'),      -- planın SUMO'da uygulandığı an
    latency_ms    Float64 MATERIALIZED toUnixTimestamp64Milli(applied_at) - toUnixTimestamp64Milli(produced_at)
)
ENGINE = MergeTree
ORDER BY (run_id, applied_at);

-- Spark mikro grup istatistikleri: işlenen kayıt/sn ve akış sürekliliği.
CREATE TABLE IF NOT EXISTS stream_stats
(
    ts                 DateTime64(3, 'UTC'),
    batch_id           UInt64,
    input_rows         UInt64,
    input_rows_per_s   Float64,
    processed_rows_per_s Float64,
    batch_duration_ms  UInt64
)
ENGINE = MergeTree
ORDER BY ts;
