CREATE TABLE IF NOT EXISTS well_sort_preferences (
    context    TEXT NOT NULL,
    block_id   INTEGER NOT NULL REFERENCES blocks(id) ON DELETE CASCADE,
    well_id    INTEGER NOT NULL REFERENCES wells(id) ON DELETE CASCADE,
    sort_order INTEGER NOT NULL,
    PRIMARY KEY(context, block_id, well_id),
    UNIQUE(context, block_id, sort_order)
);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '036_well_sort_preferences');
