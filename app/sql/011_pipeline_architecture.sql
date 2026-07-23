-- Миграция 011: Новая архитектура трубопроводов ВР и кислоты
-- Добавляет поддержку множественных трубопроводов на блок

-- 1. Таблица трубопроводов ВР на блоке
CREATE TABLE IF NOT EXISTS vr_pipelines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    block_id INTEGER NOT NULL,
    pipeline_no INTEGER NOT NULL, -- 1, 2, 3... (номер трубопровода)
    name TEXT NOT NULL, -- например "ВР-1", "ВР-2"
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (block_id) REFERENCES blocks(id) ON DELETE CASCADE,
    UNIQUE(block_id, pipeline_no)
);

-- 2. Таблица трубопроводов кислоты
CREATE TABLE IF NOT EXISTS acid_pipelines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    block_id INTEGER NOT NULL,
    pipeline_no INTEGER NOT NULL, -- 1, 2
    vr_pipeline_id INTEGER NOT NULL, -- к какому ВР подключен
    name TEXT NOT NULL, -- например "К-1", "К-2"
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (block_id) REFERENCES blocks(id) ON DELETE CASCADE,
    FOREIGN KEY (vr_pipeline_id) REFERENCES vr_pipelines(id) ON DELETE CASCADE,
    UNIQUE(block_id, pipeline_no)
);

-- 3. Таблица подключений скважин к трубопроводам
CREATE TABLE IF NOT EXISTS well_pipeline_connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    well_id INTEGER NOT NULL,
    vr_pipeline_id INTEGER, -- NULL = подключена к ПР
    acid_pipeline_id INTEGER, -- NULL = не подключена к кислоте
    connection_date TEXT NOT NULL, -- дата подключения
    disconnection_date TEXT, -- дата отключения, NULL = активно
    mode TEXT NOT NULL, -- "VR", "PR", "VR+ACID", "PR+ACID"
    note TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (well_id) REFERENCES wells(id) ON DELETE CASCADE,
    FOREIGN KEY (vr_pipeline_id) REFERENCES vr_pipelines(id) ON DELETE SET NULL,
    FOREIGN KEY (acid_pipeline_id) REFERENCES acid_pipelines(id) ON DELETE SET NULL
);

-- 4. Таблица показаний счётчиков кислоты по трубопроводам
CREATE TABLE IF NOT EXISTS acid_pipeline_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    acid_pipeline_id INTEGER NOT NULL,
    counter_prev_eff REAL, -- предыдущие показания счётчика
    counter_curr REAL, -- текущие показания счётчика
    volume_m3 REAL, -- объём кислоты за сутки
    hours REAL, -- часы работы
    downtime_h REAL, -- часы простоя
    note TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (acid_pipeline_id) REFERENCES acid_pipelines(id) ON DELETE CASCADE,
    UNIQUE(date, acid_pipeline_id)
);

-- 5. Обновляем паспорт блока для настройки количества трубопроводов
-- Добавляем колонки только если их нет
PRAGMA table_info(blocks);

-- 6. Индексы для производительности
CREATE INDEX IF NOT EXISTS idx_vr_pipelines_block ON vr_pipelines(block_id);
CREATE INDEX IF NOT EXISTS idx_acid_pipelines_block ON acid_pipelines(block_id);
CREATE INDEX IF NOT EXISTS idx_well_connections_well ON well_pipeline_connections(well_id);
CREATE INDEX IF NOT EXISTS idx_well_connections_date ON well_pipeline_connections(connection_date);
CREATE INDEX IF NOT EXISTS idx_acid_readings_date ON acid_pipeline_readings(date);
CREATE INDEX IF NOT EXISTS idx_acid_readings_pipeline ON acid_pipeline_readings(acid_pipeline_id);

-- 7. Представление для текущих подключений скважин
CREATE VIEW IF NOT EXISTS current_well_connections AS
SELECT 
    w.id as well_id,
    w.well_no,
    w.type as well_type,
    b.block_no,
    b.id as block_id,
    vp.pipeline_no as vr_pipeline_no,
    vp.name as vr_pipeline_name,
    ap.pipeline_no as acid_pipeline_no,
    ap.name as acid_pipeline_name,
    wpc.mode,
    wpc.connection_date,
    wpc.note
FROM wells w
JOIN blocks b ON w.block_id = b.id
LEFT JOIN well_pipeline_connections wpc ON w.id = wpc.well_id 
    AND wpc.disconnection_date IS NULL
LEFT JOIN vr_pipelines vp ON wpc.vr_pipeline_id = vp.id
LEFT JOIN acid_pipelines ap ON wpc.acid_pipeline_id = ap.id
ORDER BY b.block_no, w.well_no;

-- 8. Представление для сводки по трубопроводам ВР
CREATE VIEW IF NOT EXISTS vr_pipeline_summary AS
SELECT 
    b.block_no,
    vp.pipeline_no,
    vp.name as pipeline_name,
    COUNT(DISTINCT w.id) as wells_count,
    SUM(CASE WHEN w.type = 'VR' THEN 1 ELSE 0 END) as vr_wells_count,
    SUM(CASE WHEN w.type = 'PR' THEN 1 ELSE 0 END) as pr_wells_count,
    SUM(CASE WHEN ap.id IS NOT NULL THEN 1 ELSE 0 END) as acid_connected_wells
FROM blocks b
JOIN vr_pipelines vp ON b.id = vp.block_id
LEFT JOIN well_pipeline_connections wpc ON vp.id = wpc.vr_pipeline_id 
    AND wpc.disconnection_date IS NULL
LEFT JOIN wells w ON wpc.well_id = w.id
LEFT JOIN acid_pipelines ap ON vp.id = ap.vr_pipeline_id
WHERE vp.is_active = 1
GROUP BY b.id, vp.id
ORDER BY b.block_no, vp.pipeline_no;

-- 9. Представление для сводки по кислотным трубопроводам
CREATE VIEW IF NOT EXISTS acid_pipeline_summary AS
SELECT 
    b.block_no,
    ap.pipeline_no,
    ap.name as acid_pipeline_name,
    vp.name as vr_pipeline_name,
    COUNT(DISTINCT wpc.well_id) as connected_wells,
    SUM(CASE WHEN w.type = 'VR' THEN 1 ELSE 0 END) as vr_wells,
    SUM(CASE WHEN w.type = 'PR' THEN 1 ELSE 0 END) as pr_wells
FROM blocks b
JOIN acid_pipelines ap ON b.id = ap.block_id
JOIN vr_pipelines vp ON ap.vr_pipeline_id = vp.id
LEFT JOIN well_pipeline_connections wpc ON ap.id = wpc.acid_pipeline_id 
    AND wpc.disconnection_date IS NULL
LEFT JOIN wells w ON wpc.well_id = w.id
WHERE ap.is_active = 1
GROUP BY b.id, ap.id
ORDER BY b.block_no, ap.pipeline_no;

-- 10. Вставляем базовые данные для существующих блоков
-- (предполагаем, что у каждого блока по 2 трубопровода ВР и 2 кислотных)
INSERT OR IGNORE INTO vr_pipelines (block_id, pipeline_no, name)
SELECT id, 1, 'ВР-1' FROM blocks
UNION ALL
SELECT id, 2, 'ВР-2' FROM blocks;

INSERT OR IGNORE INTO acid_pipelines (block_id, pipeline_no, vr_pipeline_id, name)
SELECT 
    b.id, 
    1, 
    vp1.id, 
    'К-1'
FROM blocks b
JOIN vr_pipelines vp1 ON b.id = vp1.block_id AND vp1.pipeline_no = 1
UNION ALL
SELECT 
    b.id, 
    2, 
    vp2.id, 
    'К-2'
FROM blocks b
JOIN vr_pipelines vp2 ON b.id = vp2.block_id AND vp2.pipeline_no = 2;

-- 11. Создаём таблицу версий схемы, если её нет
CREATE TABLE IF NOT EXISTS schema_version (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 12. Обновляем версию схемы
INSERT OR REPLACE INTO schema_version (version, applied_at) 
VALUES ('011_pipeline_architecture', CURRENT_TIMESTAMP); 