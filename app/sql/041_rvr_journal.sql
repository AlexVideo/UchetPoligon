ALTER TABLE rvr_types
ADD COLUMN short_code TEXT;

ALTER TABLE rvr_types
ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1
CHECK(is_active IN (0, 1));

ALTER TABLE rvr_types
ADD COLUMN created_at TEXT;

ALTER TABLE rvr_types
ADD COLUMN updated_at TEXT;

UPDATE rvr_types
SET short_code='РВР-' || id
WHERE short_code IS NULL OR TRIM(short_code)='';

UPDATE rvr_types
SET default_color='#607D8B'
WHERE default_color IS NULL OR TRIM(default_color)='';

CREATE UNIQUE INDEX IF NOT EXISTS ux_rvr_types_short_code
ON rvr_types(short_code COLLATE NOCASE);

ALTER TABLE rvr_events
ADD COLUMN created_at TEXT;

ALTER TABLE rvr_events
ADD COLUMN updated_at TEXT;

CREATE INDEX IF NOT EXISTS idx_rvr_events_type_date
ON rvr_events(rvr_type_id, date);

CREATE INDEX IF NOT EXISTS idx_rvr_events_well_date
ON rvr_events(well_id, date);

UPDATE rvr_types
SET created_at=CURRENT_TIMESTAMP
WHERE created_at IS NULL;

UPDATE rvr_events
SET created_at=CURRENT_TIMESTAMP
WHERE created_at IS NULL;

INSERT INTO rvr_types(
    name, short_code, avg_duration_h, default_color, default_cost, is_active
)
SELECT 'Эрлифтная прокачка', 'ЭП', NULL, '#2F80ED', 0, 1
WHERE NOT EXISTS (
    SELECT 1 FROM rvr_types WHERE short_code='ЭП' COLLATE NOCASE
);

INSERT INTO rvr_types(
    name, short_code, avg_duration_h, default_color, default_cost, is_active
)
SELECT 'Гидросвабирование', 'ГС', NULL, '#F2994A', 0, 1
WHERE NOT EXISTS (
    SELECT 1 FROM rvr_types WHERE short_code='ГС' COLLATE NOCASE
);

INSERT INTO rvr_types(
    name, short_code, avg_duration_h, default_color, default_cost, is_active
)
SELECT 'Гидродинамическая обработка', 'ГДО', NULL, '#9B51E0', 0, 1
WHERE NOT EXISTS (
    SELECT 1 FROM rvr_types WHERE short_code='ГДО' COLLATE NOCASE
);

INSERT INTO rvr_types(
    name, short_code, avg_duration_h, default_color, default_cost, is_active
)
SELECT 'Пневмоимпульсная обработка', 'ПО', NULL, '#27AE60', 0, 1
WHERE NOT EXISTS (
    SELECT 1 FROM rvr_types WHERE short_code='ПО' COLLATE NOCASE
);

INSERT INTO rvr_events(date, well_id, rvr_type_id, duration_h, cost, note)
SELECT dr.date, dr.well_id, dr.rvr_type_id, 0, 0,
       'Перенесено из суточного ввода'
FROM daily_readings dr
WHERE dr.rvr_type_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM rvr_events re
      WHERE re.date=dr.date
        AND re.well_id=dr.well_id
        AND re.rvr_type_id=dr.rvr_type_id
  );

UPDATE rvr_types
SET created_at=CURRENT_TIMESTAMP
WHERE created_at IS NULL;

UPDATE rvr_events
SET created_at=CURRENT_TIMESTAMP
WHERE created_at IS NULL;

INSERT OR REPLACE INTO app_meta(key,value)
VALUES ('schema_version','041_rvr_journal');
