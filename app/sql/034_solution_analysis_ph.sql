-- Add optional pH to PR solution analyses. Metal and pH may be measured separately.

DROP VIEW IF EXISTS v_block_acidity_asof;
DROP VIEW IF EXISTS v_block_metal_asof;
DROP VIEW IF EXISTS v_well_metal_asof;
DROP VIEW IF EXISTS v_block_lab_activity;
DROP VIEW IF EXISTS v_block_mode_on_date;

CREATE TABLE metal_analyses_v2 (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  date       TEXT NOT NULL,
  block_id   INTEGER NOT NULL REFERENCES blocks(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  well_id    INTEGER REFERENCES wells(id) ON UPDATE CASCADE ON DELETE SET NULL,
  metal_gpl  REAL,
  ph         REAL,
  sample_no  TEXT,
  lab_name   TEXT,
  note       TEXT,
  CHECK (metal_gpl IS NULL OR metal_gpl >= 0),
  CHECK (ph IS NULL OR (ph >= 0 AND ph <= 14)),
  CHECK (metal_gpl IS NOT NULL OR ph IS NOT NULL)
);

INSERT INTO metal_analyses_v2(
  id,date,block_id,well_id,metal_gpl,ph,sample_no,lab_name,note
)
SELECT id,date,block_id,well_id,metal_gpl,NULL,sample_no,lab_name,note
FROM metal_analyses;

DROP TABLE metal_analyses;
ALTER TABLE metal_analyses_v2 RENAME TO metal_analyses;

CREATE INDEX IF NOT EXISTS idx_metal_analyses_block_date
  ON metal_analyses(block_id, date);
CREATE INDEX IF NOT EXISTS idx_metal_analyses_well_date
  ON metal_analyses(well_id, date);

DROP VIEW IF EXISTS v_block_metal_asof;
CREATE VIEW v_block_metal_asof AS
SELECT d.date,b.id AS block_id,
  (SELECT ma.metal_gpl FROM metal_analyses ma
   WHERE ma.block_id=b.id AND ma.well_id IS NULL
     AND ma.metal_gpl IS NOT NULL AND ma.date<=d.date
   ORDER BY ma.date DESC,ma.id DESC LIMIT 1) AS metal_gpl_asof
FROM blocks b
JOIN (
  SELECT date FROM daily_readings UNION SELECT date FROM acid_levels
  UNION SELECT date FROM rvr_events UNION SELECT date FROM downtimes
  UNION SELECT date FROM metal_analyses
) d;

DROP VIEW IF EXISTS v_well_metal_asof;
CREATE VIEW v_well_metal_asof AS
SELECT d.date,w.id AS well_id,w.block_id,
  (SELECT ma.metal_gpl FROM metal_analyses ma
   WHERE ma.well_id=w.id AND ma.metal_gpl IS NOT NULL AND ma.date<=d.date
   ORDER BY ma.date DESC,ma.id DESC LIMIT 1) AS metal_gpl_asof
FROM wells w
JOIN (
  SELECT date FROM daily_readings UNION SELECT date FROM rvr_events
  UNION SELECT date FROM metal_analyses
) d;

CREATE VIEW v_block_acidity_asof AS
SELECT d.date,b.id AS block_id,m.metric_name,
  (SELECT a.value FROM block_acidity_analyses a
   WHERE a.block_id=b.id AND a.metric_name=m.metric_name AND a.date<=d.date
   ORDER BY a.date DESC,a.id DESC LIMIT 1) AS value_asof
FROM blocks b
JOIN (
  SELECT date FROM daily_readings UNION SELECT date FROM acid_levels
  UNION SELECT date FROM analyses UNION SELECT date FROM rvr_events
  UNION SELECT date FROM downtimes UNION SELECT date FROM block_acidity_analyses
  UNION SELECT date FROM metal_analyses
) d
JOIN (SELECT DISTINCT metric_name FROM block_acidity_analyses) m;

CREATE VIEW v_block_lab_activity AS
SELECT d.date,b.id AS block_id,
  EXISTS(SELECT 1 FROM block_acidity_analyses a
         WHERE a.block_id=b.id AND a.date=d.date) AS has_acidity,
  EXISTS(SELECT 1 FROM metal_analyses m
         WHERE m.block_id=b.id AND m.well_id IS NULL
           AND m.date=d.date AND m.metal_gpl IS NOT NULL) AS has_block_metal,
  EXISTS(SELECT 1 FROM metal_analyses m
         WHERE m.block_id=b.id AND m.well_id IS NULL
           AND m.date=d.date AND m.ph IS NOT NULL) AS has_block_ph
FROM blocks b
JOIN (
  SELECT date FROM block_acidity_analyses
  UNION SELECT date FROM metal_analyses
) d;

CREATE VIEW v_block_mode_on_date AS
SELECT b.id AS block_id,d.date,
  (SELECT h.mode FROM block_mode_history h
   WHERE h.block_id=b.id AND h.date_from<=d.date
     AND (h.date_to IS NULL OR d.date<=h.date_to)
   ORDER BY h.date_from DESC LIMIT 1) AS mode
FROM blocks b
JOIN (
  SELECT date FROM daily_readings UNION SELECT date FROM acid_levels
  UNION SELECT date FROM rvr_events UNION SELECT date FROM analyses
  UNION SELECT date FROM block_acidity_analyses
  UNION SELECT date FROM metal_analyses
) d;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '034_solution_analysis_ph');
