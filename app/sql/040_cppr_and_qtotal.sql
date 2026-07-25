ALTER TABLE acid_warehouses
ADD COLUMN supplies_cppr INTEGER NOT NULL DEFAULT 0
CHECK(supplies_cppr IN (0, 1));

CREATE UNIQUE INDEX IF NOT EXISTS ux_acid_warehouses_single_cppr
ON acid_warehouses(supplies_cppr)
WHERE supplies_cppr = 1;

CREATE TABLE IF NOT EXISTS acid_warehouse_daily_control (
    date                 TEXT NOT NULL,
    warehouse_id         INTEGER NOT NULL,
    q_total_counter_m3   REAL CHECK(q_total_counter_m3 IS NULL OR q_total_counter_m3 >= 0),
    cppr_consumption_t   REAL CHECK(cppr_consumption_t IS NULL OR cppr_consumption_t >= 0),
    updated_at           TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(date, warehouse_id),
    FOREIGN KEY(warehouse_id) REFERENCES acid_warehouses(id)
);

ALTER TABLE acid_day_status
ADD COLUMN cppr_consumption_t REAL NOT NULL DEFAULT 0;

ALTER TABLE acid_day_status
ADD COLUMN polygon_consumption_t REAL NOT NULL DEFAULT 0;

INSERT OR REPLACE INTO app_meta(key,value)
VALUES ('schema_version','040_cppr_and_qtotal');
