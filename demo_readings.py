#!/usr/bin/env python3
"""
Демонстрация функционала показаний счётчиков кислоты
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent))

from core.db.dao import Database
from core.services import PipelineService, AcidService

def demo_acid_readings():
    """Демонстрация функционала показаний."""
    print("🚀 Демонстрация функционала показаний счётчиков кислоты")
    print("=" * 60)

    # Инициализация
    db = Database()
    pipeline_service = PipelineService(db)
    acid_service = AcidService(db)

    block_id = None
    acid_pipeline_id = None

    try:
        # 1. Создаём тестовый блок
        print("\n1️⃣ Создание тестового блока...")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        block_name = f"B_DEMO_READINGS_{timestamp}"
        block_id = db.create_block(block_name, area_m2=1500.0)
        print(f"   ✅ Блок создан с ID: {block_id} (имя: {block_name})")

        # 2. Создаём трубопроводы
        print("\n2️⃣ Создание трубопроводов...")
        vr_pipe_id = pipeline_service.create_vr_pipeline(block_id, 1, "ВР-1")
        acid_pipeline_id = pipeline_service.create_acid_pipeline(block_id, 1, vr_pipe_id, "К-1")
        print(f"   ✅ ВР-1 создан с ID: {vr_pipe_id}")
        print(f"   ✅ К-1 создан с ID: {acid_pipeline_id}")

        # 3. Вводим показания за несколько дней
        print("\n3️⃣ Ввод показаний за несколько дней...")
        
        base_date = datetime.now() - timedelta(days=5)
        
        for i in range(5):
            current_date = base_date + timedelta(days=i)
            date_str = current_date.strftime("%Y-%m-%d")
            
            # Симулируем показания счётчика
            prev_counter = 100.0 + i * 10.0
            curr_counter = prev_counter + 15.0 + (i * 2.0)  # Немного увеличиваем каждый день
            
            # Вставляем показания
            reading_id = pipeline_service.insert_acid_pipeline_reading(
                date_str, acid_pipeline_id,
                prev_counter, curr_counter,
                24.0, 2.0, f"Демо показания день {i+1}"
            )
            
            volume = curr_counter - prev_counter
            print(f"   📊 {date_str}: {prev_counter:.2f} → {curr_counter:.2f} м³ (объём: {volume:.2f} м³)")

        # 4. Анализируем показания
        print("\n4️⃣ Анализ показаний...")
        
        # Получаем показания за последние 7 дней
        end_date = datetime.now()
        start_date = end_date - timedelta(days=7)
        
        readings = pipeline_service.get_acid_pipeline_readings(
            end_date.strftime("%Y-%m-%d"), block_id
        )
        
        if readings:
            print(f"   📈 Последние показания: {len(readings)} записей")
            
            total_volume = sum(r.volume_m3 or 0.0 for r in readings)
            total_hours = sum(r.hours or 0.0 for r in readings)
            total_downtime = sum(r.downtime_h or 0.0 for r in readings)
            
            print(f"   📊 Общий объём: {total_volume:.2f} м³")
            print(f"   ⏰ Общие часы работы: {total_hours:.1f} ч")
            print(f"   ⏸️ Общие часы простоя: {total_downtime:.1f} ч")
        
        # 5. Расчёт потребления кислоты
        print("\n5️⃣ Расчёт потребления кислоты...")
        consumption = pipeline_service.calculate_block_acid_consumption(
            end_date.strftime("%Y-%m-%d"), block_id
        )
        
        if consumption["status"] == "calculated":
            print(f"   🧪 Потребление за {end_date.strftime('%Y-%m-%d')}: {consumption['total_consumption_m3']:.2f} м³")
            
            for pipeline in consumption["pipelines"]:
                print(f"      🟠 {pipeline['acid_pipeline_name']}: {pipeline['volume_m3']:.2f} м³")
        else:
            print(f"   ⚠️ Статус: {consumption['status']}")

        # 6. Интеграция с AcidService
        print("\n6️⃣ Интеграция с AcidService...")
        pipeline_summary = acid_service.get_acid_pipeline_summary(end_date.strftime("%Y-%m-%d"))
        
        if pipeline_summary["status"] == "calculated":
            print(f"   🌍 Общее потребление по всем блокам: {pipeline_summary['total_consumption_m3']:.2f} м³")
            
            for block in pipeline_summary["blocks"]:
                print(f"      🏗️ Блок {block['block_id']}: {block['consumption']['total_consumption_m3']:.2f} м³")
        else:
            print(f"   ⚠️ Статус: {pipeline_summary['status']}")

        print("\n✅ Демонстрация показаний завершена успешно!")
        print("\n📋 Что было продемонстрировано:")
        print("   • Создание блока и трубопроводов")
        print("   • Ввод показаний за несколько дней")
        print("   • Анализ показаний и расчёты")
        print("   • Интеграция с сервисами")
        print("   • Расчёт потребления кислоты")

    except Exception as e:
        print(f"\n❌ Ошибка в демонстрации: {e}")
        import traceback
        traceback.print_exc()

    finally:
        # Очистка тестовых данных
        print("\n🧹 Очистка тестовых данных...")
        try:
            if block_id:
                with db.connect() as con:
                    # Удаляем в обратном порядке из-за foreign keys
                    con.execute("DELETE FROM acid_pipeline_readings WHERE acid_pipeline_id IN (SELECT id FROM acid_pipelines WHERE block_id = ?)", (block_id,))
                    con.execute("DELETE FROM acid_pipelines WHERE block_id = ?", (block_id,))
                    con.execute("DELETE FROM vr_pipelines WHERE block_id = ?", (block_id,))
                    con.execute("DELETE FROM blocks WHERE id = ?", (block_id,))
                    con.commit()
                print("   ✅ Тестовые данные очищены")
            else:
                print("   ⚠️ Пропуск очистки: блок не был создан из-за ошибки.")
        except Exception as e:
            print(f"   ⚠️ Ошибка очистки: {e}")

if __name__ == "__main__":
    demo_acid_readings() 