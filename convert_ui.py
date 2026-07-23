#!/usr/bin/env python3
"""Конвертация .ui файлов в Python код"""

import os
import subprocess
import sys

def convert_ui_to_python(ui_file_path):
    """Конвертирует .ui файл в Python код."""
    try:
        # Проверяем, что .ui файл существует
        if not os.path.exists(ui_file_path):
            print(f"❌ Файл {ui_file_path} не найден!")
            return False
            
        # Формируем имя выходного файла
        base_name = os.path.splitext(os.path.basename(ui_file_path))[0]
        output_file = f"{base_name}_ui.py"
        
        # Команда конвертации
        cmd = [
            sys.executable, "-m", "PyQt6.uic.pyuic",
            "-x",  # Создать исполняемый файл
            ui_file_path,
            "-o", output_file
        ]
        
        print(f"🔄 Конвертирую {ui_file_path} в {output_file}...")
        
        # Выполняем конвертацию
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"✅ Конвертация успешна! Создан файл: {output_file}")
            return True
        else:
            print(f"❌ Ошибка конвертации:")
            print(f"STDOUT: {result.stdout}")
            print(f"STDERR: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return False

def main():
    """Главная функция."""
    print("🔧 Конвертер .ui файлов в Python код")
    print("=" * 50)
    
    # Ищем .ui файлы в папке dialogs
    dialogs_dir = "ui/qt/dialogs"
    
    if not os.path.exists(dialogs_dir):
        print(f"❌ Папка {dialogs_dir} не найдена!")
        return
    
    ui_files = [f for f in os.listdir(dialogs_dir) if f.endswith('.ui')]
    
    if not ui_files:
        print(f"❌ В папке {dialogs_dir} нет .ui файлов!")
        print("💡 Сохраните ваш дизайн из Qt Designer как .ui файл в эту папку")
        return
    
    print(f"📁 Найдены .ui файлы в {dialogs_dir}:")
    for i, ui_file in enumerate(ui_files, 1):
        print(f"  {i}. {ui_file}")
    
    # Конвертируем все найденные файлы
    for ui_file in ui_files:
        ui_path = os.path.join(dialogs_dir, ui_file)
        convert_ui_to_python(ui_path)
        print()

if __name__ == "__main__":
    main() 