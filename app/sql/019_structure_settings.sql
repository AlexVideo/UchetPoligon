-- 019_structure_settings.sql
-- Managed block structure: acid warehouses, VL cells and production sites.

CREATE TABLE IF NOT EXISTS vl_cells (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    vl_name TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS production_sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'active',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

ALTER TABLE blocks ADD COLUMN vl_cell_id INTEGER REFERENCES vl_cells(id);
ALTER TABLE blocks ADD COLUMN site_id INTEGER REFERENCES production_sites(id);

INSERT OR IGNORE INTO vl_cells(name, vl_name, sort_order)
SELECT DISTINCT cell, NULLIF(vl, ''),
       ROW_NUMBER() OVER (ORDER BY cell)
FROM blocks
WHERE NULLIF(cell, '') IS NOT NULL;

UPDATE blocks
SET vl_cell_id=(SELECT id FROM vl_cells WHERE vl_cells.name=blocks.cell)
WHERE vl_cell_id IS NULL AND NULLIF(cell, '') IS NOT NULL;

INSERT OR IGNORE INTO production_sites(name, sort_order) VALUES ('Участок-1', 1);
INSERT OR IGNORE INTO production_sites(name, sort_order) VALUES ('Участок-2', 2);
INSERT OR IGNORE INTO production_sites(name, sort_order) VALUES ('Участок-3', 3);
INSERT OR IGNORE INTO production_sites(name, sort_order) VALUES ('Участок-4', 4);
INSERT OR IGNORE INTO production_sites(name, sort_order) VALUES ('Участок-5', 5);

UPDATE blocks
SET site_id=(
    SELECT id FROM production_sites
    WHERE name='Участок-' || (((COALESCE(blocks.dashboard_order, blocks.id) - 1) % 5) + 1)
)
WHERE site_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_blocks_structure
    ON blocks(acid_warehouse_id, vl_cell_id, site_id);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '019_structure_settings');
