-- 021_daily_regulations.sql
-- Effective-dated regulations and immutable per-day snapshots.

CREATE TABLE IF NOT EXISTS well_regulation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    effective_date TEXT NOT NULL,
    well_id INTEGER NOT NULL REFERENCES wells(id),
    target_m3h REAL NOT NULL CHECK(target_m3h >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(effective_date, well_id)
);

CREATE TABLE IF NOT EXISTS collector_regulation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    effective_date TEXT NOT NULL,
    acid_pipeline_id INTEGER NOT NULL REFERENCES acid_pipelines(id),
    target_gpl REAL NOT NULL CHECK(target_gpl >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(effective_date, acid_pipeline_id)
);

CREATE TABLE IF NOT EXISTS daily_well_regulations (
    date TEXT NOT NULL,
    block_id INTEGER NOT NULL REFERENCES blocks(id),
    well_id INTEGER NOT NULL REFERENCES wells(id),
    well_type TEXT NOT NULL CHECK(well_type IN ('VR','PR')),
    target_m3h REAL NOT NULL CHECK(target_m3h >= 0),
    source_effective_date TEXT NOT NULL,
    PRIMARY KEY(date, well_id)
);

CREATE TABLE IF NOT EXISTS daily_collector_regulations (
    date TEXT NOT NULL,
    block_id INTEGER NOT NULL REFERENCES blocks(id),
    acid_pipeline_id INTEGER NOT NULL REFERENCES acid_pipelines(id),
    target_gpl REAL NOT NULL CHECK(target_gpl >= 0),
    source_effective_date TEXT NOT NULL,
    PRIMARY KEY(date, acid_pipeline_id)
);

INSERT OR IGNORE INTO well_regulation_history(effective_date, well_id, target_m3h)
SELECT COALESCE((SELECT MIN(date) FROM daily_summaries), date('now')),
       w.id,
       CASE WHEN COALESCE(NULLIF(w.current_mode,''), w.type)='VR' THEN 4.0 ELSE 7.0 END
FROM wells w
WHERE w.status='active' AND COALESCE(NULLIF(w.current_mode,''), w.type) IN ('VR','PR');

INSERT OR IGNORE INTO collector_regulation_history(
    effective_date, acid_pipeline_id, target_gpl
)
SELECT COALESCE((SELECT MIN(date) FROM daily_summaries), date('now')),
       ap.id, COALESCE(ap.regulation_acidity_gpl, 0)
FROM acid_pipelines ap
WHERE ap.is_active=1;

INSERT OR IGNORE INTO daily_well_regulations(
    date, block_id, well_id, well_type, target_m3h, source_effective_date
)
SELECT ds.date, w.block_id, w.id,
       COALESCE(NULLIF(w.current_mode,''), w.type),
       wr.target_m3h, wr.effective_date
FROM daily_summaries ds
JOIN wells w ON w.status='active'
JOIN well_regulation_history wr ON wr.well_id=w.id
WHERE wr.effective_date=(
    SELECT MAX(wr2.effective_date) FROM well_regulation_history wr2
    WHERE wr2.well_id=w.id AND wr2.effective_date<=ds.date
);

INSERT OR IGNORE INTO daily_collector_regulations(
    date, block_id, acid_pipeline_id, target_gpl, source_effective_date
)
SELECT ds.date, ap.block_id, ap.id, cr.target_gpl, cr.effective_date
FROM daily_summaries ds
JOIN acid_pipelines ap ON ap.is_active=1
JOIN collector_regulation_history cr ON cr.acid_pipeline_id=ap.id
WHERE cr.effective_date=(
    SELECT MAX(cr2.effective_date) FROM collector_regulation_history cr2
    WHERE cr2.acid_pipeline_id=ap.id AND cr2.effective_date<=ds.date
);

CREATE INDEX IF NOT EXISTS idx_well_regulation_asof
    ON well_regulation_history(well_id, effective_date);
CREATE INDEX IF NOT EXISTS idx_collector_regulation_asof
    ON collector_regulation_history(acid_pipeline_id, effective_date);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '021_daily_regulations');
