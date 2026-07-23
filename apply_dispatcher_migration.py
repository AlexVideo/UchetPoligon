#!/usr/bin/env python3
"""Применение миграции диспетчера к основной базе данных"""

import sqlite3
import os

def apply_dispatcher_migration():
    """Применяет миграцию диспетчера к основной базе данных."""
    db_path = "data/uchet.db"
    
    if not os.path.exists(db_path):
        print(f"❌ База данных {db_path} не найдена!")
        return
    
    print(f"🔧 Применяю миграцию диспетчера к {db_path}...")
    
    try:
        # Читаем SQL-миграцию
        migration_file = "app/sql/014_extended_dispatcher_schema.sql"
        if not os.path.exists(migration_file):
            print(f"❌ Файл миграции {migration_file} не найден!")
            return
        
        with open(migration_file, 'r', encoding='utf-8') as f:
            migration_sql = f.read()
        
        # Применяем миграцию
        conn = sqlite3.connect(db_path)
        
        # Разбиваем на отдельные команды
        commands = migration_sql.split(';')
        
        for i, command in enumerate(commands):
            command = command.strip()
            if command and not command.startswith('--'):
                try:
                    conn.execute(command)
                    print(f"  ✅ Команда {i+1} выполнена")
                except sqlite3.OperationalError as e:
                    if "duplicate column name" in str(e):
                        print(f"  ⚠️ Команда {i+1}: колонка уже существует")
                    else:
                        print(f"  ❌ Команда {i+1}: {e}")
                except Exception as e:
                    print(f"  ❌ Команда {i+1}: {e}")
        
        conn.commit()
        print("✅ Миграция применена успешно!")
        
        # Проверяем результат
        cursor = conn.execute("SELECT value FROM app_meta WHERE key = 'schema_version'")
        version = cursor.fetchone()
        print(f"🔧 Версия схемы: {version[0] if version else 'не найдена'}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    apply_dispatcher_migration() 