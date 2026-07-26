CREATE TABLE IF NOT EXISTS pump_capacity_limits (
    well_id INTEGER PRIMARY KEY
        REFERENCES wells(id) ON UPDATE CASCADE ON DELETE CASCADE,
    max_debit_m3h REAL NOT NULL
        CHECK(max_debit_m3h >= 0),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_pump_capacity_limits_updated
ON pump_capacity_limits(updated_at);

INSERT OR REPLACE INTO app_meta(key,value)
VALUES ('schema_version','043_pump_capacity_limits');
