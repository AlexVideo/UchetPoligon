-- 026_warehouse_density.sql
-- One density value in kg/m3 for each SSK closing measurement.

CREATE TABLE IF NOT EXISTS acid_warehouse_density (
    date TEXT NOT NULL,
    warehouse_id INTEGER NOT NULL REFERENCES acid_warehouses(id) ON DELETE RESTRICT,
    density_kg_m3 REAL NOT NULL CHECK(density_kg_m3 > 0),
    reading_time TEXT NOT NULL DEFAULT '00:00',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY(date, warehouse_id)
);

INSERT OR IGNORE INTO acid_warehouse_density(date, warehouse_id, density_kg_m3)
SELECT al.date, at.warehouse_id,
       AVG(COALESCE(al.density_t_per_m3, 1.82)) * 1000.0
FROM acid_levels al
JOIN acid_tanks at ON at.id=al.tank_id
WHERE at.warehouse_id IS NOT NULL
GROUP BY al.date, at.warehouse_id;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '026_warehouse_density');
