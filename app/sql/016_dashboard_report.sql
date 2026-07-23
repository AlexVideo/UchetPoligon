-- 016_dashboard_report.sql
-- Repair databases that were advanced by the legacy migration runner after a
-- partially applied 014 migration. The Python runner removes each statement
-- below when the target column already exists.
ALTER TABLE daily_readings ADD COLUMN reading_time TEXT;
ALTER TABLE daily_readings ADD COLUMN reading_time_prev TEXT;
ALTER TABLE daily_readings ADD COLUMN acid_counter_prev REAL;
ALTER TABLE blocks ADD COLUMN acid_warehouse_id INTEGER;
ALTER TABLE blocks ADD COLUMN updated_at TIMESTAMP;
ALTER TABLE daily_summaries ADD COLUMN total_acid_consumption_tons REAL;

-- Настройки гибкой суточной сводки.

ALTER TABLE blocks ADD COLUMN dashboard_order INTEGER NOT NULL DEFAULT 0;
ALTER TABLE acid_tanks ADD COLUMN warehouse_id INTEGER REFERENCES acid_warehouses(id);
ALTER TABLE acid_pipelines ADD COLUMN regulation_acid_rate_m3h REAL;

INSERT INTO acid_warehouses(name, location, status)
SELECT 'Основной склад', '', 'active'
WHERE NOT EXISTS (SELECT 1 FROM acid_warehouses);

UPDATE acid_tanks
SET warehouse_id=(SELECT id FROM acid_warehouses ORDER BY id LIMIT 1)
WHERE warehouse_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_blocks_dashboard_order
    ON blocks(dashboard_order, block_no);
CREATE INDEX IF NOT EXISTS idx_blocks_dashboard_filters
    ON blocks(flank, acid_warehouse_id, vl, cell);
CREATE INDEX IF NOT EXISTS idx_acid_tanks_warehouse
    ON acid_tanks(warehouse_id);

UPDATE blocks SET dashboard_order=id WHERE dashboard_order=0;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '016_dashboard_report');
