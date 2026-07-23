-- Density is measured separately in every acid tank at the midnight reading.

CREATE TABLE IF NOT EXISTS acid_tank_density (
    date TEXT NOT NULL,
    tank_id INTEGER NOT NULL REFERENCES acid_tanks(id) ON DELETE CASCADE,
    density_kg_m3 REAL NOT NULL CHECK(density_kg_m3 > 0),
    reading_time TEXT NOT NULL DEFAULT '00:00',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY(date, tank_id)
);

INSERT OR IGNORE INTO acid_tank_density(date, tank_id, density_kg_m3)
SELECT date, tank_id, COALESCE(density_t_per_m3, 1.82) * 1000.0
FROM acid_levels;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '029_tank_density');
