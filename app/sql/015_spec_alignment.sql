-- 015_spec_alignment.sql
-- Сквозной процесс закрытия суток и складской учёт кислоты.

ALTER TABLE daily_readings ADD COLUMN created_by TEXT;
ALTER TABLE daily_readings ADD COLUMN validated_by TEXT;
ALTER TABLE daily_readings ADD COLUMN validated_at TEXT;
ALTER TABLE daily_readings ADD COLUMN approved_by TEXT;
ALTER TABLE daily_readings ADD COLUMN approved_at TEXT;
ALTER TABLE blocks ADD COLUMN vr_pipelines_count INTEGER NOT NULL DEFAULT 2;
ALTER TABLE blocks ADD COLUMN acid_pipelines_count INTEGER NOT NULL DEFAULT 2;

CREATE TABLE IF NOT EXISTS acid_truck_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    arrival_time TEXT,
    vehicle_plate TEXT NOT NULL,
    trailer_plate TEXT,
    ttn_number TEXT NOT NULL,
    supplier TEXT,
    mass_kg REAL NOT NULL CHECK (mass_kg > 0),
    tank_id INTEGER NOT NULL REFERENCES acid_tanks(id) ON DELETE RESTRICT,
    density_t_per_m3 REAL,
    note TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS acid_day_status (
    date TEXT PRIMARY KEY,
    warehouse_consumption_t REAL NOT NULL DEFAULT 0,
    allocated_t REAL NOT NULL DEFAULT 0,
    delta_t REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'calculated', 'reconciled', 'approved')),
    calculated_at TEXT,
    reconciled_at TEXT,
    approved_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_acid_truck_deliveries_date
    ON acid_truck_deliveries(date);
CREATE INDEX IF NOT EXISTS idx_acid_truck_deliveries_tank_date
    ON acid_truck_deliveries(tank_id, date);
CREATE INDEX IF NOT EXISTS idx_daily_readings_date_block_status
    ON daily_readings(date, block_id, status);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '015_spec_alignment');
