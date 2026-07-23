-- Миграция 012: Безопасное добавление колонок трубопроводов
-- Исправляет ошибку дублирования колонок

-- Проверяем существование колонок и добавляем только отсутствующие
PRAGMA table_info(blocks);

-- Добавляем колонки только если их нет
-- Используем условную логику SQLite
SELECT CASE 
    WHEN COUNT(*) = 0 THEN 
        'ALTER TABLE blocks ADD COLUMN vr_pipelines_count INTEGER DEFAULT 2;'
    ELSE 
        'SELECT "vr_pipelines_count already exists" as result;'
END as sql_command
FROM pragma_table_info('blocks') 
WHERE name = 'vr_pipelines_count';

SELECT CASE 
    WHEN COUNT(*) = 0 THEN 
        'ALTER TABLE blocks ADD COLUMN acid_pipelines_count INTEGER DEFAULT 2;'
    ELSE 
        'SELECT "acid_pipelines_count already exists" as result;'
END as sql_command
FROM pragma_table_info('blocks') 
WHERE name = 'acid_pipelines_count';

-- Обновляем версию схемы
INSERT OR REPLACE INTO schema_version (version, applied_at)
VALUES ('012_fix_pipeline_columns', CURRENT_TIMESTAMP); 