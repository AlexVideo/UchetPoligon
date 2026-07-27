-- Содержание металла в продуктивном растворе хранится в мг/л.
-- Числовые значения уже вводились как мг/л, поэтому пересчёт не требуется.

DROP VIEW IF EXISTS v_block_metal_asof;
DROP VIEW IF EXISTS v_well_metal_asof;
DROP VIEW IF EXISTS v_block_lab_activity;

ALTER TABLE metal_analyses RENAME COLUMN metal_gpl TO metal_mg_l;

CREATE VIEW v_block_metal_asof AS
SELECT d.date,b.id AS block_id,
  (SELECT ma.metal_mg_l FROM metal_analyses ma
   WHERE ma.block_id=b.id AND ma.well_id IS NULL
     AND ma.metal_mg_l IS NOT NULL AND ma.date<=d.date
   ORDER BY ma.date DESC,ma.id DESC LIMIT 1) AS metal_mg_l_asof
FROM blocks b
JOIN (
  SELECT date FROM daily_readings UNION SELECT date FROM acid_levels
  UNION SELECT date FROM rvr_events UNION SELECT date FROM downtimes
  UNION SELECT date FROM metal_analyses
) d;

CREATE VIEW v_well_metal_asof AS
SELECT d.date,w.id AS well_id,w.block_id,
  (SELECT ma.metal_mg_l FROM metal_analyses ma
   WHERE ma.well_id=w.id AND ma.metal_mg_l IS NOT NULL AND ma.date<=d.date
   ORDER BY ma.date DESC,ma.id DESC LIMIT 1) AS metal_mg_l_asof
FROM wells w
JOIN (
  SELECT date FROM daily_readings UNION SELECT date FROM rvr_events
  UNION SELECT date FROM metal_analyses
) d;

CREATE VIEW v_block_lab_activity AS
SELECT d.date,b.id AS block_id,
  EXISTS(SELECT 1 FROM block_acidity_analyses a
         WHERE a.block_id=b.id AND a.date=d.date) AS has_acidity,
  EXISTS(SELECT 1 FROM metal_analyses m
         WHERE m.block_id=b.id AND m.well_id IS NULL
           AND m.date=d.date AND m.metal_mg_l IS NOT NULL) AS has_block_metal,
  EXISTS(SELECT 1 FROM metal_analyses m
         WHERE m.block_id=b.id AND m.well_id IS NULL
           AND m.date=d.date AND m.ph IS NOT NULL) AS has_block_ph
FROM blocks b
JOIN (
  SELECT date FROM block_acidity_analyses
  UNION SELECT date FROM metal_analyses
) d;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '044_metal_unit_mg_l');
