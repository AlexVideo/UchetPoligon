-- 020_single_vl_cell.sql
-- A VL cell is one electrical entity. Remove the obsolete separate VL value.

UPDATE vl_cells SET vl_name=NULL;
UPDATE blocks SET vl='';

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '020_single_vl_cell');
