-- 014_extended_dispatcher_schema.sql
-- Расширение схемы для функционала диспетчера

-- 1. Добавляем новые поля в daily_readings
ALTER TABLE daily_readings ADD COLUMN reading_time TEXT;  -- HH:MM
ALTER TABLE daily_readings ADD COLUMN reading_time_prev TEXT;  -- HH:MM предыдущего съёма
ALTER TABLE daily_readings ADD COLUMN acid_counter_prev REAL;
ALTER TABLE daily_readings ADD COLUMN acid_counter_curr REAL;
ALTER TABLE daily_readings ADD COLUMN acid_hours REAL;
ALTER TABLE daily_readings ADD COLUMN acid_downtime_h REAL DEFAULT 0.0;
ALTER TABLE daily_readings ADD COLUMN daily_pr_debit_m3h REAL;
ALTER TABLE daily_readings ADD COLUMN daily_vr_injectivity_m3h REAL;
ALTER TABLE daily_readings ADD COLUMN daily_acid_consumption_m3h REAL;

-- 2. Создаём таблицу показаний кислотных трубопроводов
CREATE TABLE IF NOT EXISTS acid_pipeline_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    acid_pipeline_id INTEGER NOT NULL,
    reading_time TEXT NOT NULL,  -- HH:MM
    reading_time_prev TEXT NOT NULL,  -- HH:MM предыдущего съёма
    counter_prev REAL NOT NULL,
    counter_curr REAL NOT NULL,
    hours_worked REAL NOT NULL,
    downtime_h REAL DEFAULT 0.0,
    daily_consumption_m3 REAL,
    daily_consumption_tons REAL,
    concentration_percent REAL,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (acid_pipeline_id) REFERENCES acid_pipelines(id)
);

-- 3. Расширяем таблицу blocks
ALTER TABLE blocks ADD COLUMN acid_warehouse_id INTEGER;
ALTER TABLE blocks ADD COLUMN grm_power REAL;
ALTER TABLE blocks ADD COLUMN reserves_volume REAL;
ALTER TABLE blocks ADD COLUMN status TEXT DEFAULT 'active';
ALTER TABLE blocks ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE blocks ADD COLUMN updated_at TIMESTAMP;

-- 4. Создаём таблицу складов кислоты
CREATE TABLE IF NOT EXISTS acid_warehouses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    location TEXT,
    capacity_m3 REAL,
    status TEXT DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Создаём таблицу типов РВР
CREATE TABLE IF NOT EXISTS repair_work_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    duration_h REAL NOT NULL,
    cost REAL NOT NULL,
    color TEXT NOT NULL,  -- hex цвет
    status TEXT DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. Создаём таблицу РВР
CREATE TABLE IF NOT EXISTS repair_works (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    block_id INTEGER NOT NULL,
    well_id INTEGER,
    repair_type_id INTEGER NOT NULL,
    repair_type_name TEXT,
    start_time TEXT NOT NULL,  -- HH:MM
    end_time TEXT NOT NULL,    -- HH:MM
    duration_h REAL NOT NULL,
    description TEXT,
    cost REAL,
    status TEXT DEFAULT 'completed',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (block_id) REFERENCES blocks(id),
    FOREIGN KEY (well_id) REFERENCES wells(id),
    FOREIGN KEY (repair_type_id) REFERENCES repair_work_types(id)
);

-- 7. Расширяем таблицу downtimes (исправляем название)
ALTER TABLE downtimes ADD COLUMN well_id INTEGER;
ALTER TABLE downtimes ADD COLUMN acid_pipeline_id INTEGER;
ALTER TABLE downtimes ADD COLUMN downtime_type TEXT;  -- "PR", "VR", "ACID"
ALTER TABLE downtimes ADD COLUMN reason TEXT NOT NULL DEFAULT 'Не указано';
ALTER TABLE downtimes ADD COLUMN status TEXT DEFAULT 'draft';
ALTER TABLE downtimes ADD COLUMN created_by TEXT;
ALTER TABLE downtimes ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;

-- 8. Создаём таблицу анализов металлов
CREATE TABLE IF NOT EXISTS metal_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    block_id INTEGER NOT NULL,
    well_id INTEGER,
    fe REAL,      -- Железо г/л
    cu REAL,      -- Медь г/л
    ni REAL,      -- Никель г/л
    co REAL,      -- Кобальт г/л
    zn REAL,      -- Цинк г/л
    mn REAL,      -- Марганец г/л
    al REAL,      -- Алюминий г/л
    total_metals_gpl REAL,
    ph REAL,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    validated_by TEXT,
    validated_at TIMESTAMP,
    FOREIGN KEY (block_id) REFERENCES blocks(id),
    FOREIGN KEY (well_id) REFERENCES wells(id)
);

-- 9. Создаём таблицу анализов кислоты
CREATE TABLE IF NOT EXISTS acid_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    block_id INTEGER NOT NULL,
    acid_pipeline_id INTEGER,
    concentration_percent REAL NOT NULL,
    density_kgm3 REAL,
    temperature_c REAL,
    fe_impurity_gpl REAL,
    other_impurities TEXT,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    validated_by TEXT,
    validated_at TIMESTAMP,
    FOREIGN KEY (block_id) REFERENCES blocks(id),
    FOREIGN KEY (acid_pipeline_id) REFERENCES acid_pipelines(id)
);

-- 10. Создаём таблицу сводных анализов по блокам
CREATE TABLE IF NOT EXISTS block_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    block_id INTEGER NOT NULL,
    avg_fe_gpl REAL,
    avg_cu_gpl REAL,
    avg_ni_gpl REAL,
    avg_co_gpl REAL,
    avg_zn_gpl REAL,
    avg_mn_gpl REAL,
    avg_al_gpl REAL,
    avg_acid_concentration_percent REAL,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    validated_by TEXT,
    validated_at TIMESTAMP,
    FOREIGN KEY (block_id) REFERENCES blocks(id)
);

-- 11. Расширяем таблицу daily_summaries
ALTER TABLE daily_summaries ADD COLUMN total_acid_consumption_tons REAL;
ALTER TABLE daily_summaries ADD COLUMN vr_collector_1_volume_m3 REAL;
ALTER TABLE daily_summaries ADD COLUMN vr_collector_2_volume_m3 REAL;
ALTER TABLE daily_summaries ADD COLUMN acid_collector_1_volume_m3 REAL;
ALTER TABLE daily_summaries ADD COLUMN acid_collector_1_tons REAL;
ALTER TABLE daily_summaries ADD COLUMN acid_collector_2_volume_m3 REAL;
ALTER TABLE daily_summaries ADD COLUMN acid_collector_2_tons REAL;
ALTER TABLE daily_summaries ADD COLUMN avg_acid_concentration_percent REAL;

-- 12. Создаём индексы для оптимизации
CREATE INDEX IF NOT EXISTS idx_daily_readings_date_block ON daily_readings(date, block_id);
CREATE INDEX IF NOT EXISTS idx_acid_pipeline_readings_date ON acid_pipeline_readings(date);
CREATE INDEX IF NOT EXISTS idx_repair_works_date_block ON repair_works(date, block_id);
CREATE INDEX IF NOT EXISTS idx_metal_analyses_date_block ON metal_analyses(date, block_id);
CREATE INDEX IF NOT EXISTS idx_acid_analyses_date_block ON acid_analyses(date, block_id);

-- 13. Обновляем версию схемы
INSERT OR REPLACE INTO app_meta (key, value) VALUES ('schema_version', '014_extended_dispatcher_schema'); 
