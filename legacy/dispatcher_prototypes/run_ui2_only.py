#!/usr/bin/env python3
"""
Простой запуск UI интерфейса vvod_dannih_v_block2 с QTableWidget
С настраиваемой шириной и сохранением настроек
"""

import sys
from PyQt6.QtWidgets import QApplication, QWidget, QHeaderView, QSplitter, QVBoxLayout, QHBoxLayout, QMenu
from PyQt6.QtCore import QCoreApplication, Qt, QSettings, QSize, QTimer
from PyQt6.QtGui import QAction

# Импортируем новый UI с QTableWidget
from vvod_dannih_v_block2_ui import Ui_Form
from ui.qt.theme import apply_dark_theme

class SimpleUIForm2(QWidget, Ui_Form):
    """Простая форма для отображения нового UI с QTableWidget."""
    
    def __init__(self):
        super().__init__()
        self.settings = QSettings('UchetPoligon', 'DispatcherDialog')
        self.setupUi(self)
        
        # Устанавливаем заголовок
        self.setWindowTitle("Ввод данных по блоку - vvod_dannih_v_block2 (QTableWidget)")
        
        # Устанавливаем размер окна из сохранённых настроек
        self.restore_geometry()
        
        # Устанавливаем тёмную тему
        self.set_dark_theme()
        
        # Настраиваем таблицы
        self.setup_tables()
        
        # Настраиваем контекстное меню для таблиц
        self.setup_context_menus()
        
        # Восстанавливаем размеры столбцов
        self.restore_column_sizes()
        
    def setup_tables(self):
        """Настраивает таблицы QTableWidget."""
        # Настраиваем первую таблицу (tableWidget)
        self.tableWidget.setColumnCount(5)
        self.tableWidget.setRowCount(3)
        self.tableWidget.setHorizontalHeaderLabels([
            "Скважина", "Прошлый счётчик", "Текущий счётчик", 
            "Среднесуточный дебит (м³/ч)", "Примечание"
        ])
        
        # Настраиваем вторую таблицу (tableWidget_2)
        self.tableWidget_2.setColumnCount(4)
        self.tableWidget_2.setRowCount(3)
        self.tableWidget_2.setHorizontalHeaderLabels([
            "Скважина", "Приемистость (м³/ч)", "Коллектор", "Примечание"
        ])
        
        # Настраиваем третью таблицу (tableWidget_3)
        self.tableWidget_3.setColumnCount(3)
        self.tableWidget_3.setRowCount(2)
        self.tableWidget_3.setHorizontalHeaderLabels([
            "Коллектор", "Расход кислоты (м³/ч)", "Концентрация (%)"
        ])
        
        # Настройка всех таблиц
        for i, table in enumerate([self.tableWidget, self.tableWidget_2, self.tableWidget_3]):
            header = table.horizontalHeader()
            
            # Разрешаем изменение размера столбцов
            header.setSectionsMovable(True)  # Можно перетаскивать столбцы
            header.setStretchLastSection(False)
            
            # Устанавливаем автоматическую подгонку ширины под содержимое
            for j in range(table.columnCount()):
                header.setSectionResizeMode(j, QHeaderView.ResizeMode.ResizeToContents)
            
            # Убираем горизонтальный скролл
            table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            
            # Устанавливаем размеры строк
            table.verticalHeader().setDefaultSectionSize(30)
            table.verticalHeader().setVisible(False)  # Скрываем номера строк
            
            # Подключаем сигнал изменения размера столбцов
            header.sectionResized.connect(self.on_column_resized)
            
            # Добавляем отладочную информацию
            print(f"Таблица {i+1} настроена: {table.columnCount()} колонок, {table.rowCount()} строк")
            
            # Дополнительная отладка для таблицы кислоты
            if i == 2:  # Третья таблица (кислота)
                print(f"  Таблица кислоты: заголовки = {[header.model().headerData(j, Qt.Orientation.Horizontal) for j in range(table.columnCount())]}")
                print(f"  Режим изменения размера: {[header.sectionResizeMode(j) for j in range(table.columnCount())]}")
                
        # Принудительно настраиваем таблицу кислоты
        print("Принудительная настройка таблицы кислоты...")
        acid_header = self.tableWidget_3.horizontalHeader()
        for i in range(self.tableWidget_3.columnCount()):
            acid_header.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        print("Таблица кислоты принудительно настроена!")
        
        # Принудительно подгоняем ширину таблицы кислоты
        print("Принудительная подгонка ширины таблицы кислоты...")
        self.tableWidget_3.resizeColumnsToContents()
        
        # Проверяем текущие размеры столбцов
        print(f"Размеры столбцов таблицы кислоты после подгонки:")
        for i in range(self.tableWidget_3.columnCount()):
            width = self.tableWidget_3.columnWidth(i)
            print(f"  Колонка {i}: {width} пикселей")
            
        # Отложенная подгонка ширины через 100мс
        print("Устанавливаем отложенную подгонку ширины...")
        timer = QTimer(self)
        timer.singleShot(100, self.delayed_resize_acid_table)
        
    def setup_context_menus(self):
        """Настраивает контекстные меню для таблиц."""
        for table in [self.tableWidget, self.tableWidget_2, self.tableWidget_3]:
            table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            table.customContextMenuRequested.connect(self.show_table_context_menu)
            
    def show_table_context_menu(self, position):
        """Показывает контекстное меню для таблицы."""
        table = self.sender()
        if not table:
            return
            
        context_menu = QMenu(self)
        
        # Действие для автоматической подгонки размера
        auto_resize_action = QAction("Автоматическая ширина столбцов", self)
        auto_resize_action.triggered.connect(lambda: self.auto_resize_columns(table))
        context_menu.addAction(auto_resize_action)
        
        # Действие для сброса размеров
        reset_action = QAction("Сбросить размеры столбцов", self)
        reset_action.triggered.connect(lambda: self.reset_column_sizes(table))
        context_menu.addAction(reset_action)
        
        # Разделитель
        context_menu.addSeparator()
        
        # Действие для сохранения текущих размеров
        save_action = QAction("Сохранить текущие размеры", self)
        save_action.triggered.connect(self.save_column_sizes)
        context_menu.addAction(save_action)
        
        # Показываем меню
        context_menu.exec(table.mapToGlobal(position))
        
    def auto_resize_columns(self, table):
        """Автоматически подгоняет размер столбцов под содержимое."""
        table.resizeColumnsToContents()
        
    def reset_column_sizes(self, table):
        """Сбрасывает размеры столбцов к автоматической подгонке."""
        table.resizeColumnsToContents()
            
    def on_column_resized(self, logical_index, old_size, new_size):
        """Обработчик изменения размера столбца."""
        # Автоматически сохраняем размеры при изменении
        self.save_column_sizes()
        
    def save_column_sizes(self):
        """Сохраняет размеры столбцов всех таблиц."""
        # Сохраняем размеры для первой таблицы
        for i in range(self.tableWidget.columnCount()):
            self.settings.setValue(f'table1_col_{i}_width', self.tableWidget.columnWidth(i))
            
        # Сохраняем размеры для второй таблицы
        for i in range(self.tableWidget_2.columnCount()):
            self.settings.setValue(f'table2_col_{i}_width', self.tableWidget_2.columnWidth(i))
            
        # Сохраняем размеры для третьей таблицы
        for i in range(self.tableWidget_3.columnCount()):
            self.settings.setValue(f'table3_col_{i}_width', self.tableWidget_3.columnWidth(i))
            
        # Сохраняем размеры окна
        self.settings.setValue('window_size', self.size())
        self.settings.setValue('window_position', self.pos())
        
        print("Настройки таблиц сохранены!")
        
    def restore_column_sizes(self):
        """Восстанавливает размеры столбцов из сохранённых настроек."""
        # Применяем автоматическую подгонку для всех таблиц
        print("Применяем автоматическую подгонку для всех таблиц...")
        self.tableWidget.resizeColumnsToContents()
        self.tableWidget_2.resizeColumnsToContents()
        self.tableWidget_3.resizeColumnsToContents()
        print("Автоматическая подгонка применена!")
        
    def delayed_resize_acid_table(self):
        """Отложенная подгонка ширины таблицы кислоты."""
        print("Выполняем отложенную подгонку ширины таблицы кислоты...")
        self.tableWidget_3.resizeColumnsToContents()
        
        # Проверяем размеры после отложенной подгонки
        print(f"Размеры столбцов таблицы кислоты после отложенной подгонки:")
        for i in range(self.tableWidget_3.columnCount()):
            width = self.tableWidget_3.columnWidth(i)
            print(f"  Колонка {i}: {width} пикселей")
        
    def restore_geometry(self):
        """Восстанавливает размеры и позицию окна."""
        # Восстанавливаем размер окна
        size = self.settings.value('window_size', QSize(1200, 900), type=QSize)
        self.resize(size)
        
        # Восстанавливаем позицию окна
        pos = self.settings.value('window_position', self.pos(), type=self.pos().__class__)
        self.move(pos)
        
    def closeEvent(self, event):
        """Обработчик закрытия окна."""
        # Сохраняем настройки перед закрытием
        self.save_column_sizes()
        event.accept()
        
    def set_dark_theme(self):
        """Устанавливает тёмную тему."""
        self.setStyleSheet("""
            QWidget {
                background-color: #1E1E1E;
                color: #FFFFFF;
            }
            QLabel {
                color: #FFFFFF;
                font-size: 12px;
            }
            QTableWidget {
                background-color: #2D2D30;
                color: #FFFFFF;
                gridline-color: #3F3F46;
                border: 1px solid #3F3F46;
                border-radius: 4px;
                selection-background-color: #007ACC;
                selection-color: #FFFFFF;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #007ACC;
                color: #FFFFFF;
                padding: 8px;
                border: none;
                font-weight: bold;
                font-size: 11px;
            }
            QDateEdit, QTimeEdit, QSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 6px;
                font-size: 11px;
            }
            QTableWidget::item {
                padding: 4px;
                border-bottom: 1px solid #3F3F46;
            }
            QTableWidget::item:selected {
                background-color: #007ACC;
                color: #FFFFFF;
            }
            QMenu {
                background-color: #2D2D30;
                color: #FFFFFF;
                border: 1px solid #3F3F46;
                border-radius: 4px;
            }
            QMenu::item {
                padding: 8px 20px;
            }
            QMenu::item:selected {
                background-color: #007ACC;
            }
        """)

def main():
    """Главная функция."""
    # Создаём приложение
    app = QApplication(sys.argv)
    apply_dark_theme(app)
    
    # Создаём и показываем форму
    form = SimpleUIForm2()
    form.show()
    
    # Запускаем главный цикл
    sys.exit(app.exec())

if __name__ == "__main__":
    main() 
