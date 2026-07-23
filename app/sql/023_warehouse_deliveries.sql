-- 023_warehouse_deliveries.sql
-- A truck delivery belongs to a warehouse, not to an individual tank.

ALTER TABLE acid_truck_deliveries RENAME TO acid_truck_deliveries_legacy;

CREATE TABLE acid_truck_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    vehicle_plate TEXT NOT NULL,
    ttn_number TEXT NOT NULL,
    mass_t REAL NOT NULL CHECK (mass_t > 0),
    warehouse_id INTEGER NOT NULL REFERENCES acid_warehouses(id) ON DELETE RESTRICT,
    note TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT INTO acid_truck_deliveries(
    id, date, vehicle_plate, ttn_number, mass_t, warehouse_id,
    note, created_by, created_at
)
SELECT d.id, d.date, d.vehicle_plate, d.ttn_number,
       d.mass_kg / 1000.0, t.warehouse_id,
       d.note, d.created_by, d.created_at
FROM acid_truck_deliveries_legacy d
JOIN acid_tanks t ON t.id=d.tank_id
WHERE t.warehouse_id IS NOT NULL;

DROP TABLE acid_truck_deliveries_legacy;

CREATE INDEX idx_acid_truck_deliveries_date
    ON acid_truck_deliveries(date);
CREATE INDEX idx_acid_truck_deliveries_warehouse_date
    ON acid_truck_deliveries(warehouse_id, date);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '023_warehouse_deliveries');
