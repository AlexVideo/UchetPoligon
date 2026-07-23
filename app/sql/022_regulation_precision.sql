-- 022_regulation_precision.sql
-- Regulations are stored with one decimal place.

UPDATE well_regulation_history SET target_m3h=ROUND(target_m3h, 1);
UPDATE collector_regulation_history SET target_gpl=ROUND(target_gpl, 1);
UPDATE daily_well_regulations SET target_m3h=ROUND(target_m3h, 1);
UPDATE daily_collector_regulations SET target_gpl=ROUND(target_gpl, 1);
UPDATE acid_pipelines
SET regulation_acidity_gpl=ROUND(regulation_acidity_gpl, 1)
WHERE regulation_acidity_gpl IS NOT NULL;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '022_regulation_precision');
