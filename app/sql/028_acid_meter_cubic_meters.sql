-- Acid flow-meter counters are volumes in cubic metres.
-- Migration 027 temporarily converted them to tonnes; restore the original
-- volumes using the SSK density saved for the corresponding day.

UPDATE acid_pipeline_readings
SET counter_prev_eff = counter_prev_eff / COALESCE((
        SELECT awd.density_kg_m3 / 1000.0
        FROM acid_pipelines ap
        JOIN blocks b ON b.id=ap.block_id
        JOIN acid_warehouse_density awd
          ON awd.warehouse_id=b.acid_warehouse_id
         AND awd.date=acid_pipeline_readings.date
        WHERE ap.id=acid_pipeline_readings.acid_pipeline_id
    ), 1.82),
    counter_curr = counter_curr / COALESCE((
        SELECT awd.density_kg_m3 / 1000.0
        FROM acid_pipelines ap
        JOIN blocks b ON b.id=ap.block_id
        JOIN acid_warehouse_density awd
          ON awd.warehouse_id=b.acid_warehouse_id
         AND awd.date=acid_pipeline_readings.date
        WHERE ap.id=acid_pipeline_readings.acid_pipeline_id
    ), 1.82),
    volume_m3 = volume_m3 / COALESCE((
        SELECT awd.density_kg_m3 / 1000.0
        FROM acid_pipelines ap
        JOIN blocks b ON b.id=ap.block_id
        JOIN acid_warehouse_density awd
          ON awd.warehouse_id=b.acid_warehouse_id
         AND awd.date=acid_pipeline_readings.date
        WHERE ap.id=acid_pipeline_readings.acid_pipeline_id
    ), 1.82),
    density_t_per_m3 = COALESCE((
        SELECT awd.density_kg_m3 / 1000.0
        FROM acid_pipelines ap
        JOIN blocks b ON b.id=ap.block_id
        JOIN acid_warehouse_density awd
          ON awd.warehouse_id=b.acid_warehouse_id
         AND awd.date=acid_pipeline_readings.date
        WHERE ap.id=acid_pipeline_readings.acid_pipeline_id
    ), 1.82);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('acid_meter_unit', 'm3');
INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '028_acid_meter_cubic_meters');
