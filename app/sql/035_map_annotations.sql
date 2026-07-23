CREATE TABLE IF NOT EXISTS map_annotations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kind          TEXT NOT NULL CHECK(kind IN ('polyline','polygon','text')),
    geometry_json TEXT NOT NULL,
    text          TEXT,
    color         TEXT NOT NULL DEFAULT '#a7c7ff',
    line_width    REAL NOT NULL DEFAULT 2.0 CHECK(line_width > 0),
    fill_alpha    INTEGER NOT NULL DEFAULT 35 CHECK(fill_alpha BETWEEN 0 AND 255),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '035_map_annotations');
