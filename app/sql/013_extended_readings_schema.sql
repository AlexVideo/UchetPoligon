-- Миграция 013: Расширенная схема показаний и жизненный цикл данных
-- Добавляет поддержку полного рабочего процесса от оператора до технолога

-- 1. Обновляем таблицу daily_readings для расширенных показаний
-- Колонки уже добавлены в предыдущих миграциях
-- ALTER TABLE daily_readings ADD COLUMN created_by TEXT;
-- ALTER TABLE daily_readings ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
-- ALTER TABLE daily_readings ADD COLUMN validated_by TEXT;
-- ALTER TABLE daily_readings ADD COLUMN validated_at TIMESTAMP;
-- ALTER TABLE daily_readings ADD COLUMN approved_by TEXT;
-- ALTER TABLE daily_readings ADD COLUMN approved_at TIMESTAMP;

-- 2. Таблица уровней кислоты в ёмкостях
CREATE TABLE IF NOT EXISTS acid_levels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    tank_id INTEGER NOT NULL,
    level_mm REAL NOT NULL,
    temperature_c REAL,
    volume_m3 REAL,  -- расчётный по градуировке
    note TEXT,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tank_id) REFERENCES acid_tanks(id) ON DELETE CASCADE,
    UNIQUE(date, tank_id)
);

-- 3. Таблица прихода кислоты на склад
CREATE TABLE IF NOT EXISTS acid_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    delivery_no TEXT NOT NULL,  -- номер поставки
    volume_m3 REAL NOT NULL,
    concentration_percent REAL NOT NULL,
    supplier TEXT,
    note TEXT,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(delivery_no)
);

-- 4. Таблица расхода кислоты по направлениям
CREATE TABLE IF NOT EXISTS acid_consumption (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    direction TEXT NOT NULL,  -- "polygon" или "workshop"
    
    -- Расходомер
    flowmeter_prev REAL,
    flowmeter_curr REAL,
    flowmeter_volume_m3 REAL,
    
    -- Расчётный расход (для полигона)
    calculated_volume_m3 REAL,
    
    -- Контроль
    deviation_percent REAL,
    note TEXT,
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date, direction)
);

-- 5. Таблица сводных отчётов за сутки
CREATE TABLE IF NOT EXISTS daily_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL UNIQUE,
    
    -- Общие показатели
    total_vr_volume_m3 REAL DEFAULT 0.0,
    total_pr_volume_m3 REAL DEFAULT 0.0,
    total_acid_consumption_m3 REAL DEFAULT 0.0,
    
    -- Расход по направлениям
    acid_polygon_m3 REAL DEFAULT 0.0,
    acid_workshop_m3 REAL DEFAULT 0.0,
    
    -- Статус отчёта
    status TEXT DEFAULT 'draft',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    validated_by TEXT,
    validated_at TIMESTAMP,
    approved_by TEXT,
    approved_at TIMESTAMP,
    
    -- Комментарии
    operator_comment TEXT,
    dispatcher_comment TEXT,
    technologist_comment TEXT
);

-- 6. Обновляем таблицу downtime для расширенной информации
-- Колонки уже добавлены в предыдущих миграциях
-- ALTER TABLE downtime ADD COLUMN start_time TEXT;  -- HH:MM
-- ALTER TABLE downtime ADD COLUMN end_time TEXT;    -- HH:MM
-- ALTER TABLE downtime ADD COLUMN note TEXT;

-- 7. Индексы для производительности
CREATE INDEX IF NOT EXISTS idx_daily_readings_status ON daily_readings(status);
CREATE INDEX IF NOT EXISTS idx_daily_readings_date_status ON daily_readings(date, status);
CREATE INDEX IF NOT EXISTS idx_acid_levels_date ON acid_levels(date);
CREATE INDEX IF NOT EXISTS idx_acid_levels_tank ON acid_levels(tank_id);
CREATE INDEX IF NOT EXISTS idx_acid_deliveries_date ON acid_deliveries(date);
CREATE INDEX IF NOT EXISTS idx_acid_consumption_date ON acid_consumption(date);
CREATE INDEX IF NOT EXISTS idx_daily_summaries_status ON daily_summaries(status);

-- 8. Представление для текущего статуса показаний
CREATE VIEW IF NOT EXISTS current_readings_status AS
SELECT
    dr.date,
    dr.block_id,
    b.block_no,
    COUNT(dr.id) as total_readings,
    SUM(CASE WHEN dr.status = 'draft' THEN 1 ELSE 0 END) as draft_count,
    SUM(CASE WHEN dr.status = 'validated' THEN 1 ELSE 0 END) as validated_count,
    SUM(CASE WHEN dr.status = 'approved' THEN 1 ELSE 0 END) as approved_count,
    dr.status as overall_status
FROM daily_readings dr
JOIN blocks b ON dr.block_id = b.id
GROUP BY dr.date, dr.block_id, b.block_no
ORDER BY dr.date DESC, b.block_no;

-- 9. Представление для сводки по кислоте
CREATE VIEW IF NOT EXISTS acid_summary_view AS
SELECT
    date,
    SUM(CASE WHEN direction = 'polygon' THEN flowmeter_volume_m3 ELSE 0 END) as polygon_flowmeter,
    SUM(CASE WHEN direction = 'polygon' THEN calculated_volume_m3 ELSE 0 END) as polygon_calculated,
    SUM(CASE WHEN direction = 'workshop' THEN flowmeter_volume_m3 ELSE 0 END) as workshop_flowmeter,
    SUM(CASE WHEN direction = 'polygon' THEN deviation_percent ELSE 0 END) as polygon_deviation
FROM acid_consumption
GROUP BY date
ORDER BY date DESC;

-- 10. Обновляем версию схемы
INSERT OR REPLACE INTO schema_version (version, applied_at)
VALUES ('013_extended_readings_schema', CURRENT_TIMESTAMP); 