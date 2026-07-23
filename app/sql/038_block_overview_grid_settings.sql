CREATE TABLE IF NOT EXISTS block_overview_grid_settings (
    context      TEXT PRIMARY KEY CHECK(context IN ('PR','VR')),
    column_width INTEGER NOT NULL DEFAULT 60 CHECK(column_width BETWEEN 36 AND 240)
);

CREATE TABLE IF NOT EXISTS block_overview_row_settings (
    context       TEXT NOT NULL CHECK(context IN ('PR','VR')),
    row_key       TEXT NOT NULL,
    visible       INTEGER NOT NULL DEFAULT 1 CHECK(visible IN (0,1)),
    orientation   TEXT NOT NULL DEFAULT 'horizontal'
                  CHECK(orientation IN ('horizontal','vertical')),
    font_size     INTEGER NOT NULL DEFAULT 8 CHECK(font_size BETWEEN 6 AND 24),
    color         TEXT NOT NULL DEFAULT '#2D2D30',
    sort_order    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(context,row_key)
);

INSERT OR IGNORE INTO block_overview_grid_settings(context,column_width)
VALUES ('PR',60),('VR',60);

INSERT OR IGNORE INTO block_overview_row_settings
    (context,row_key,visible,orientation,font_size,color,sort_order)
VALUES
    ('PR','kg_day',1,'horizontal',8,'#2D2D30',1),
    ('PR','kg_h',1,'horizontal',8,'#2D2D30',2),
    ('PR','metal',1,'horizontal',8,'#2D2D30',3),
    ('PR','regulation',1,'horizontal',8,'#2D2D30',4),
    ('PR','well',1,'horizontal',8,'#174C35',5),
    ('VR','radius',1,'horizontal',8,'#2D2D30',1),
    ('VR','acid',1,'horizontal',8,'#2D2D30',2),
    ('VR','solution',1,'horizontal',8,'#2D2D30',3),
    ('VR','regulation',1,'horizontal',8,'#2D2D30',4),
    ('VR','well',1,'horizontal',8,'#174C35',5);

INSERT OR REPLACE INTO app_meta(key,value)
VALUES ('schema_version','038_block_overview_grid_settings');
