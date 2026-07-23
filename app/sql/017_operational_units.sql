-- 017_operational_units.sql
-- Explicit operational units and meter reading times.

ALTER TABLE acid_pipelines ADD COLUMN regulation_acidity_gpl REAL;
ALTER TABLE acid_pipeline_readings ADD COLUMN reading_time TEXT;
ALTER TABLE acid_pipeline_readings ADD COLUMN reading_time_prev TEXT;
ALTER TABLE acid_pipeline_readings ADD COLUMN density_t_per_m3 REAL DEFAULT 1.82;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '017_operational_units');
