#!/usr/bin/env python3
"""
Демонстрация новой архитектуры трубопроводов Учёт Полигон
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent))

from core.db.dao import Database
from core.services import PipelineService, AcidService

def demo_pipeline_architecture():
    """Демонстрация архитектуры трубопроводов."""
    print("🚀 Демонстрация архитектуры трубопроводов Учёт Полигон")
    print("=" * 60)
    
    # Инициализация
    db = Database()
    pipeline_service = PipelineService(db)
    acid_service = AcidService(db)
    
    try:
        # 1. Создаём тестовый блок
        print("\n1️⃣ Создание тестового блока...")
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        block_name = f"B_DEMO_PIPELINES_{timestamp}"
        block_id = db.create_block(block_name, area_m2=1500.0)
        print(f"   ✅ Блок создан с ID: {block_id} (имя: {block_name})")
        
        # 2. Создаём трубопроводы ВР
        print("\n2️⃣ Создание трубопроводов ВР...")
        vr1_id = pipeline_service.create_vr_pipeline(block_id, 1, "ВР-1")
        vr2_id = pipeline_service.create_vr_pipeline(block_id, 2, "ВР-2")
        print(f"   ✅ ВР-1 создан с ID: {vr1_id}")
        print(f"   ✅ ВР-2 создан с ID: {vr2_id}")
        
        # 3. Создаём кислотные трубопроводы
        print("\n3️⃣ Создание кислотных трубопроводов...")
        acid1_id = pipeline_service.create_acid_pipeline(block_id, 1, vr1_id, "К-1")
        acid2_id = pipeline_service.create_acid_pipeline(block_id, 2, vr2_id, "К-2")
        print(f"   ✅ К-1 создан с ID: {acid1_id} (подключен к ВР-1)")
        print(f"   ✅ К-2 создан с ID: {acid2_id} (подключен к ВР-2)")
        
        # 4. Создаём скважины
        print("\n4️⃣ Создание скважин...")
        well1_id = db.create_well(block_id, "PR-1", "PR")
        well2_id = db.create_well(block_id, "VR-1", "VR")
        well3_id = db.create_well(block_id, "VR-2", "VR")
        print(f"   ✅ PR-1 создана с ID: {well1_id}")
        print(f"   ✅ VR-1 создана с ID: {well2_id}")
        print(f"   ✅ VR-2 создана с ID: {well3_id}")
        
        # 5. Подключаем скважины к трубопроводам
        print("\n5️⃣ Подключение скважин к трубопроводам...")
        
        # PR-1 остаётся на ПР
        print("   📍 PR-1 подключена к ПР (по умолчанию)")
        
        # VR-1 подключаем к ВР-1 + кислоте
        connection1_id = pipeline_service.connect_well_to_pipeline(
            well2_id, vr1_id, acid1_id, "VR+ACID", "2025-07-15", 
            "Подключение для закисления"
        )
        print(f"   ✅ VR-1 подключена к ВР-1 + К-1 (ID: {connection1_id})")
        
        # VR-2 подключаем к ВР-2
        connection2_id = pipeline_service.connect_well_to_pipeline(
            well3_id, vr2_id, None, "VR", "2025-07-15", 
            "Подключение для выщелачивания"
        )
        print(f"   ✅ VR-2 подключена к ВР-2 (ID: {connection2_id})")
        
        # 6. Вводим показания счётчиков кислоты
        print("\n6️⃣ Ввод показаний счётчиков кислоты...")
        
        # Показания для К-1
        reading1_id = pipeline_service.insert_acid_pipeline_reading(
            "2025-07-15", acid1_id, 100.0, 150.0, 12.0, 1.0, 
            "Работа в режиме закисления"
        )
        print(f"   ✅ Показания К-1: 100 → 150 м³ (ID: {reading1_id})")
        
        # Показания для К-2
        reading2_id = pipeline_service.insert_acid_pipeline_reading(
            "2025-07-15", acid2_id, 200.0, 250.0, 10.0, 0.0, 
            "Работа в режиме выщелачивания"
        )
        print(f"   ✅ Показания К-2: 200 → 250 м³ (ID: {reading2_id})")
        
        # 7. Получаем конфигурацию блока
        print("\n7️⃣ Анализ конфигурации блока...")
        config = pipeline_service.get_block_pipeline_config(block_id)
        print(f"   📊 Блок {block_id}: {config.vr_pipelines_count} ВР, {config.acid_pipelines_count} кислотных")
        
        for vr_pipe in config.vr_pipelines:
            print(f"      🔵 {vr_pipe.name} (№{vr_pipe.pipeline_no})")
        
        for acid_pipe in config.acid_pipelines:
            print(f"      🟠 {acid_pipe.name} (№{acid_pipe.pipeline_no})")
        
        # 8. Анализ подключений
        print("\n8️⃣ Анализ текущих подключений...")
        connections = pipeline_service.get_block_current_connections(block_id)
        
        for conn in connections:
            vr_info = conn.get('vr_pipeline_name', 'ПР')
            acid_info = conn.get('acid_pipeline_name', 'Нет')
            print(f"   🔌 {conn['well_no']} ({conn['well_type']}): ВР={vr_info}, К={acid_info}")
        
        # 9. Расчёт потребления кислоты
        print("\n9️⃣ Расчёт потребления кислоты...")
        consumption = pipeline_service.calculate_block_acid_consumption("2025-07-15", block_id)
        
        if consumption["status"] == "calculated":
            print(f"   📈 Общее потребление: {consumption['total_consumption_m3']:.2f} м³")
            
            for pipeline in consumption["pipelines"]:
                print(f"      🟠 {pipeline['acid_pipeline_name']} → {pipeline['vr_pipeline_name']}: "
                      f"{pipeline['volume_m3']:.2f} м³")
        else:
            print(f"   ⚠️ Статус: {consumption['status']}")
        
        # 10. Интеграция с AcidService
        print("\n🔟 Интеграция с AcidService...")
        pipeline_summary = acid_service.get_acid_pipeline_summary("2025-07-15")
        
        if pipeline_summary["status"] == "calculated":
            print(f"   📊 Общее потребление по всем блокам: {pipeline_summary['total_consumption_m3']:.2f} м³")
            
            for block in pipeline_summary["blocks"]:
                print(f"      🏗️ Блок {block['block_no']}: {block['consumption']['total_consumption_m3']:.2f} м³")
        else:
            print(f"   ⚠️ Статус: {pipeline_summary['status']}")
        
        # 11. Демонстрация переключений
        print("\n1️⃣1️⃣ Демонстрация переключений...")
        
        # Переключаем VR-2 на ПР
        pipeline_service.connect_well_to_pipeline(
            well3_id, None, None, "PR", "2025-07-16", 
            "Переключение на откачку"
        )
        print("   🔄 VR-2 переключена с ВР-2 на ПР")
        
        # Получаем историю
        history = pipeline_service.get_pipeline_switching_history(well3_id, "2025-07-15", "2025-07-16")
        print(f"   📜 История переключений VR-2: {len(history)} записей")
        
        for i, record in enumerate(history):
            vr_pipe = record.get('vr_pipeline_name', 'ПР')
            acid_pipe = record.get('acid_pipeline_name', 'Нет')
            print(f"      {i+1}. {record['connection_date']}: ВР={vr_pipe}, К={acid_pipe} [{record['mode']}]")
        
        print("\n✅ Демонстрация завершена успешно!")
        print("\n📋 Что было продемонстрировано:")
        print("   • Создание трубопроводов ВР и кислоты")
        print("   • Подключение скважин к трубопроводам")
        print("   • Ввод показаний счётчиков")
        print("   • Расчёт потребления кислоты")
        print("   • Переключение режимов работы")
        print("   • История изменений")
        print("   • Интеграция с существующими сервисами")
        
    except Exception as e:
        print(f"\n❌ Ошибка в демонстрации: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Очистка тестовых данных
        print("\n🧹 Очистка тестовых данных...")
        try:
            with db.connect() as con:
                # Удаляем в обратном порядке из-за foreign keys
                con.execute("DELETE FROM acid_pipeline_readings WHERE acid_pipeline_id IN (SELECT id FROM acid_pipelines WHERE block_id = ?)", (block_id,))
                con.execute("DELETE FROM well_pipeline_connections WHERE well_id IN (SELECT id FROM wells WHERE block_id = ?)", (block_id,))
                con.execute("DELETE FROM acid_pipelines WHERE block_id = ?", (block_id,))
                con.execute("DELETE FROM vr_pipelines WHERE block_id = ?", (block_id,))
                con.execute("DELETE FROM wells WHERE block_id = ?", (block_id,))
                con.execute("DELETE FROM blocks WHERE id = ?", (block_id,))
                con.commit()
            print("   ✅ Тестовые данные очищены")
        except Exception as e:
            print(f"   ⚠️ Ошибка очистки: {e}")

if __name__ == "__main__":
    demo_pipeline_architecture() 