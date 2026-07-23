-- 018_dashboard_preferences.sql
-- Persistent visibility of blocks in the main operational report.

ALTER TABLE blocks ADD COLUMN dashboard_hidden INTEGER NOT NULL DEFAULT 0;

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '018_dashboard_preferences');
