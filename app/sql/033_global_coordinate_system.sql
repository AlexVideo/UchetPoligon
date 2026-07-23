-- One coordinate system is used for the whole polygon project.

INSERT OR IGNORE INTO app_meta(key, value)
VALUES ('coordinate_system', '');

UPDATE blocks SET coord_sys=NULL WHERE LOWER(TRIM(COALESCE(coord_sys, '')))='local';
UPDATE wells SET coord_sys=NULL WHERE LOWER(TRIM(COALESCE(coord_sys, '')))='local';

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '033_global_coordinate_system');
