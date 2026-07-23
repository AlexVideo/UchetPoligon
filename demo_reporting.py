#!/usr/bin/env python3
"""
Демо-скрипт для системы отчётности UchetPoligon.
Генерирует примеры ежедневных и сводных отчётов.
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent))

from core.db.dao import Database
from adapters.reporting import DailyReportGenerator, SummaryReportGenerator

def create_sample_data(db: Database):
    """Создаёт тестовые данные для демонстрации."""
    print("📊 Создание тестовых данных...")
    
    # Очищаем старые тестовые данные
    with db.connect() as con:
        con.execute("DELETE FROM daily_readings WHERE block_id IN (SELECT id FROM blocks WHERE block_no LIKE 'B_DEMO_%')")
        con.execute("DELETE FROM wells WHERE block_id IN (SELECT id FROM blocks WHERE block_no LIKE 'B_DEMO_%')")
        con.execute("DELETE FROM blocks WHERE block_no LIKE 'B_DEMO_%'")
        con.commit()
    
    # Создаём блоки
    b1 = db.create_block("B_DEMO_1", area_m2=1500.0)
    b2 = db.create_block("B_DEMO_2", area_m2=2000.0)
    b3 = db.create_block("B_DEMO_3", area_m2=1200.0)
    
    # Создаём скважины
    wells = []
    for block_id, block_no in [(b1, "B_DEMO_1"), (b2, "B_DEMO_2"), (b3, "B_DEMO_3")]:
        wells.extend([
            db.create_well(block_id, f"PR-{block_no[-1]}-1", "PR"),
            db.create_well(block_id, f"VR-{block_no[-1]}-1", "VR"),
            db.create_well(block_id, f"VR-{block_no[-1]}-2", "VR")
        ])
    
    # Создаём показания за последние 3 дня
    base_date = datetime.now() - timedelta(days=3)
    
    for day_offset in range(3):
        current_date = base_date + timedelta(days=day_offset)
        date_str = current_date.strftime("%Y-%m-%d")
        
        print(f"  📅 {date_str}")
        
        for i, well_id in enumerate(wells):
            # Разные показания для разных дней и скважин
            pr_base = 100 + day_offset * 50 + i * 10
            vr_base = 80 + day_offset * 30 + i * 15
            
            # Определяем блок по индексу скважины
            block_index = i // 3
            block_id = [b1, b2, b3][block_index]
            
            db.insert_daily_reading({
                "date": date_str,
                "block_id": block_id,
                "well_id": well_id,
                "pr_counter_prev_eff": pr_base,
                "pr_counter_curr": pr_base + 25 + day_offset * 5,
                "pr_hours": 12 - day_offset,  # Уменьшаем часы с каждым днём
                "pr_downtime_h": day_offset * 0.5,
                "vr_volume_m3": vr_base + day_offset * 10,
                "vr_hours": 10 - day_offset * 0.5,
                "vr_downtime_h": day_offset * 0.3
            })
    
    # Создаём данные по кислоте
    tank_id = db.insert_tank("DEMO-TANK-1", capacity_t=500.0)
    
    for day_offset in range(3):
        current_date = base_date + timedelta(days=day_offset)
        date_str = current_date.strftime("%Y-%m-%d")
        
        db.insert_acid_level({
            "date": date_str,
            "tank_id": tank_id,
            "level_begin_t": 400 - day_offset * 50,
            "level_end_t": 350 - day_offset * 50,
            "receipts_t": 0.0,
            "transfers_in_t": 0.0,
            "transfers_out_t": 50.0,
            "adjustments_t": 0.0
        })
    
    print(f"✅ Создано: {len(wells)} скважин, 3 блока, данные за 3 дня")

def generate_reports():
    """Генерирует примеры отчётов."""
    print("\n📋 Генерация отчётов...")
    
    db = Database()
    
    # Создаём тестовые данные
    create_sample_data(db)
    
    # Генераторы отчётов
    daily_gen = DailyReportGenerator(db)
    summary_gen = SummaryReportGenerator(db)
    
    # Генерируем ежедневный отчёт за вчера
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    print(f"\n📊 Ежедневный отчёт за {yesterday}")
    
    try:
        daily_report_path = f"reports/daily_report_{yesterday}.xlsx"
        success = daily_gen.save_to_file(daily_report_path, date=yesterday)
        if success:
            print(f"✅ Ежедневный отчёт сохранён: {daily_report_path}")
        else:
            print("❌ Ошибка сохранения ежедневного отчёта")
    except Exception as e:
        print(f"⚠️  Ежедневный отчёт не сгенерирован: {e}")
    
    # Генерируем сводный отчёт за последние 3 дня
    start_date = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    end_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    print(f"\n📊 Сводный отчёт за период {start_date} - {end_date}")
    
    try:
        summary_report_path = f"reports/summary_report_{start_date}_to_{end_date}.xlsx"
        success = summary_gen.save_to_file(
            summary_report_path, 
            start_date=start_date, 
            end_date=end_date
        )
        if success:
            print(f"✅ Сводный отчёт сохранён: {summary_report_path}")
        else:
            print("❌ Ошибка сохранения сводного отчёта")
    except Exception as e:
        print(f"⚠️  Сводный отчёт не сгенерирован: {e}")
    
    print("\n🎯 Демонстрация завершена!")
    print("📁 Проверьте папку 'reports' для сгенерированных файлов")

if __name__ == "__main__":
    print("🚀 Демо-скрипт системы отчётности UchetPoligon")
    print("=" * 50)
    
    try:
        generate_reports()
    except KeyboardInterrupt:
        print("\n\n⏹️  Демонстрация прервана пользователем")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        print("💡 Убедитесь, что установлен openpyxl: pip install openpyxl") 