-- Flanks are a managed directory and blocks reference them by id.

CREATE TABLE IF NOT EXISTS flanks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'active',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

ALTER TABLE blocks ADD COLUMN flank_id INTEGER REFERENCES flanks(id);

INSERT OR IGNORE INTO flanks(name, sort_order)
SELECT flank, ROW_NUMBER() OVER (ORDER BY flank)
FROM (
    SELECT DISTINCT TRIM(flank) AS flank
    FROM blocks
    WHERE NULLIF(TRIM(COALESCE(flank, '')), '') IS NOT NULL
);

UPDATE blocks
SET flank_id=(SELECT id FROM flanks WHERE flanks.name=TRIM(blocks.flank))
WHERE flank_id IS NULL AND NULLIF(TRIM(COALESCE(flank, '')), '') IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_blocks_flank_id ON blocks(flank_id);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '032_flank_directory');
