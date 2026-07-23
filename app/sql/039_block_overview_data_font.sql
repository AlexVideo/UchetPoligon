ALTER TABLE block_overview_grid_settings
ADD COLUMN data_font_size INTEGER NOT NULL DEFAULT 9
CHECK(data_font_size BETWEEN 6 AND 24);

INSERT OR REPLACE INTO app_meta(key,value)
VALUES ('schema_version','039_block_overview_data_font');
