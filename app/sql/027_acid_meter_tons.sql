-- 027_acid_meter_tons.sql
-- Acid flow-meter counters and differences are accounted in tonnes.

UPDATE acid_pipeline_readings
SET counter_prev_eff=counter_prev_eff * COALESCE(density_t_per_m3, 1.82),
    counter_curr=counter_curr * COALESCE(density_t_per_m3, 1.82),
    volume_m3=volume_m3 * COALESCE(density_t_per_m3, 1.82),
    density_t_per_m3=1.0;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('acid_meter_unit', 't');
INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '027_acid_meter_tons');
