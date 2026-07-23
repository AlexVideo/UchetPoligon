-- 024_tank_calibration_volume.sql
-- Level in cm -> calibrated volume in m3 -> mass by measured density.

ALTER TABLE tank_calibration ADD COLUMN volume_m3 REAL;
ALTER TABLE acid_levels ADD COLUMN density_t_per_m3 REAL NOT NULL DEFAULT 1.82;
ALTER TABLE acid_levels ADD COLUMN level_begin_m3 REAL;
ALTER TABLE acid_levels ADD COLUMN level_end_m3 REAL;
ALTER TABLE acid_levels ADD COLUMN reading_time TEXT NOT NULL DEFAULT '00:00';

UPDATE tank_calibration
SET volume_m3=tons / 1.82
WHERE volume_m3 IS NULL;

-- Test calibration for vertical cylindrical 300 m3 tanks, height 1200 cm.
WITH RECURSIVE centimeters(cm) AS (
    SELECT 0
    UNION ALL SELECT cm + 1 FROM centimeters WHERE cm < 1200
)
INSERT OR IGNORE INTO tank_calibration(tank_id, cm, tons, volume_m3)
SELECT at.id, centimeters.cm,
       (300.0 * centimeters.cm / 1200.0) * 1.82,
       300.0 * centimeters.cm / 1200.0
FROM acid_tanks at CROSS JOIN centimeters
WHERE at.is_active=1;

UPDATE acid_levels
SET density_t_per_m3=COALESCE(density_t_per_m3, 1.82),
    level_begin_m3=COALESCE(level_begin_m3, level_begin_t / 1.82),
    level_end_m3=COALESCE(level_end_m3, level_end_t / 1.82);

UPDATE acid_levels
SET level_begin_cm=COALESCE(level_begin_cm,
        CAST(ROUND(level_begin_m3 * 4.0) AS INTEGER)),
    level_end_cm=COALESCE(level_end_cm,
        CAST(ROUND(level_end_m3 * 4.0) AS INTEGER));

CREATE INDEX IF NOT EXISTS idx_tank_calibration_tank_cm
    ON tank_calibration(tank_id, cm);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '024_tank_calibration_volume');
