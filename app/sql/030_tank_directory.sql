-- Explicit tank parameters for the structure directory.

ALTER TABLE acid_tanks ADD COLUMN capacity_m3 REAL;

UPDATE acid_tanks
SET capacity_m3=COALESCE(
    (SELECT MAX(tc.volume_m3) FROM tank_calibration tc WHERE tc.tank_id=acid_tanks.id),
    capacity_t / 1.82,
    300.0
)
WHERE capacity_m3 IS NULL;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '030_tank_directory');
