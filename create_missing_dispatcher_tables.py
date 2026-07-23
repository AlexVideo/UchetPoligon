#!/usr/bin/env python3
"""Создание недостающих таблиц диспетчера"""

import sqlite3
import os

def create_missing_dispatcher_tables():
    """Создаёт недостающие таблицы диспетчера."""
    db_path = "data/uchet.db"
    
    if not os.path.exists(db_path):
        print(f"❌ База данных {db_path} не найдена!")
        return
    
    print(f"🔧 Создаю недостающие таблицы диспетчера в {db_path}...")
    
    try:
        conn = sqlite3.connect(db_path)
        
        # 1. Создаём таблицу складов кислоты
        print("  🏭 Создаю acid_warehouses...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS acid_warehouses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                location TEXT,
                capacity_m3 REAL,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 2. Создаём таблицу типов РВР
        print("  🔧 Создаю repair_work_types...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS repair_work_types (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                duration_h REAL NOT NULL,
                cost REAL NOT NULL,
                color TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 3. Создаём таблицу РВР
        print("  🛠️ Создаю repair_works...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS repair_works (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                block_id INTEGER NOT NULL,
                well_id INTEGER,
                repair_type_id INTEGER NOT NULL,
                repair_type_name TEXT,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                duration_h REAL NOT NULL,
                description TEXT,
                cost REAL,
                status TEXT DEFAULT 'completed',
                created_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (block_id) REFERENCES blocks(id),
                FOREIGN KEY (well_id) REFERENCES wells(id),
                FOREIGN KEY (repair_type_id) REFERENCES repair_work_types(id)
            )
        """)
        
        # 4. Создаём таблицу анализов кислоты
        print("  🧪 Создаю acid_analyses...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS acid_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                block_id INTEGER NOT NULL,
                acid_pipeline_id INTEGER,
                concentration_percent REAL NOT NULL,
                density_kgm3 REAL,
                temperature_c REAL,
                fe_impurity_gpl REAL,
                other_impurities TEXT,
                status TEXT DEFAULT 'draft',
                created_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                validated_by TEXT,
                validated_at TIMESTAMP,
                FOREIGN KEY (block_id) REFERENCES blocks(id),
                FOREIGN KEY (acid_pipeline_id) REFERENCES acid_pipelines(id)
            )
        """)
        
        # 5. Создаём таблицу сводных анализов по блокам
        print("  📊 Создаю block_analyses...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS block_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                block_id INTEGER NOT NULL,
                avg_fe_gpl REAL,
                avg_cu_gpl REAL,
                avg_ni_gpl REAL,
                avg_co_gpl REAL,
                avg_zn_gpl REAL,
                avg_mn_gpl REAL,
                avg_al_gpl REAL,
                avg_acid_concentration_percent REAL,
                status TEXT DEFAULT 'draft',
                created_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                validated_by TEXT,
                validated_at TIMESTAMP,
                FOREIGN KEY (block_id) REFERENCES blocks(id)
            )
        """)
        
        # 6. Обновляем версию схемы
        print("  📊 Обновляю версию схемы...")
        conn.execute("""
            INSERT OR REPLACE INTO app_meta (key, value) 
            VALUES ('schema_version', '014_extended_dispatcher_schema')
        """)
        
        conn.commit()
        print("✅ Все таблицы созданы успешно!")
        
        # Проверяем результат
        cursor = conn.execute("SELECT value FROM app_meta WHERE key = 'schema_version'")
        version = cursor.fetchone()
        print(f"🔧 Версия схемы: {version[0] if version else 'не найдена'}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    create_missing_dispatcher_tables() 