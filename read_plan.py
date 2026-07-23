#!/usr/bin/env python3
# -*- coding: utf-8 -*-

try:
    import docx
    doc = docx.Document('План работ.docx')
    print("=== СОДЕРЖИМОЕ ПЛАН РАБОТ ===")
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip():
            print(f"{i+1}: {p.text}")
except ImportError:
    print("Модуль python-docx не установлен")
    print("Установите: pip install python-docx")
except Exception as e:
    print(f"Ошибка чтения файла: {e}") 