-- Map-ready geometry and technical well properties.

ALTER TABLE blocks ADD COLUMN shape_geojson TEXT;
ALTER TABLE blocks ADD COLUMN coord_sys TEXT DEFAULT 'local';
ALTER TABLE wells ADD COLUMN diameter_mm REAL;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('map_geometry_format', 'GeoJSON');
INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '031_map_and_well_properties');
