#!/usr/bin/env python3
"""
Запуск Qt6 GUI приложения Учёт Полигон
"""

import sys
from pathlib import Path

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent))

try:
    from core.db.migrate import run_all
    from ui.qt.main_window import main

    # Схема обновляется до открытия первого соединения из интерфейса.
    run_all()

    print("🚀 Запуск Qt6 GUI приложения Учёт Полигон...")
    print("📊 Суточный производственный учёт полигона")
    print("🎨 Тёмная тема с кастомным тулбаром")
    print()
    
    main()
    
except ImportError as e:
    print(f"❌ Ошибка импорта: {e}")
    print("Убедитесь, что все зависимости установлены:")
    print("pip install PyQt6")
    sys.exit(1)
    
except Exception as e:
    print(f"❌ Ошибка запуска: {e}")
    print("Проверьте настройки базы данных и миграции")
    sys.exit(1) 
