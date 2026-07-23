-- 025_tank_height_600cm.sql
-- Correct common test tank height: 600 cm = 300 m3.

DELETE FROM tank_calibration;

WITH RECURSIVE centimeters(cm) AS (
    SELECT 0
    UNION ALL SELECT cm + 1 FROM centimeters WHERE cm < 600
)
INSERT INTO tank_calibration(tank_id, cm, tons, volume_m3)
SELECT at.id, centimeters.cm,
       (300.0 * centimeters.cm / 600.0) * 1.82,
       300.0 * centimeters.cm / 600.0
FROM acid_tanks at CROSS JOIN centimeters
WHERE at.is_active=1;

UPDATE acid_tanks
SET height_cm=600, capacity_t=300.0 * 1.82
WHERE is_active=1;

UPDATE acid_levels
SET level_begin_cm=CAST(ROUND(level_begin_m3 * 2.0) AS INTEGER),
    level_end_cm=CAST(ROUND(level_end_m3 * 2.0) AS INTEGER)
WHERE level_begin_m3 IS NOT NULL AND level_end_m3 IS NOT NULL;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '025_tank_height_600cm');
