from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QComboBox, QTreeWidget, QTreeWidgetItem, QFrame, QMessageBox,
    QInputDialog, QLineEdit, QDateEdit
)
from PyQt6.QtCore import Qt, QDate
from PyQt6.QtGui import QFont
import sys
from pathlib import Path
from datetime import datetime

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from core.db.dao import Database
from core.services import PipelineService

class WellsTab(QWidget):
    """Вкладка управления скважинами."""
    
    def __init__(self, db=None):
        super().__init__()
        self.db = db if db else Database()
        self.pipeline_service = PipelineService(self.db)
        self.current_block_id = None
        self.setup_ui()
        self.load_blocks()
        
    def setup_ui(self):
        """Настройка интерфейса."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)
        
        # Заголовок
        title = QLabel("Управление скважинами")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        layout.addWidget(title)
        
        # Панель выбора блока
        block_frame = QFrame()
        block_frame.setStyleSheet("""
            QFrame {
                background-color: #2D2D30;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        
        block_layout = QHBoxLayout(block_frame)
        block_layout.setSpacing(15)
        
        block_label = QLabel("Блок:")
        block_label.setStyleSheet("color: #FFFFFF; font-weight: bold;")
        
        self.block_combo = QComboBox()
        self.block_combo.setMinimumWidth(200)
        self.block_combo.currentTextChanged.connect(self.on_block_changed)
        
        refresh_btn = QPushButton("🔄 Обновить")
        refresh_btn.clicked.connect(self.refresh_data)
        
        block_layout.addWidget(block_label)
        block_layout.addWidget(self.block_combo)
        block_layout.addWidget(refresh_btn)
        block_layout.addStretch()
        
        layout.addWidget(block_frame)
        
        # Основная область
        main_frame = QFrame()
        main_frame.setStyleSheet("""
            QFrame {
                background-color: #2D2D30;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        
        main_layout = QVBoxLayout(main_frame)
        
        # Список скважин
        wells_title = QLabel("📋 Список скважин")
        wells_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        wells_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        main_layout.addWidget(wells_title)
        
        self.wells_tree = QTreeWidget()
        self.wells_tree.setHeaderLabels([
            "ID", "№ скважины", "Тип", "ВР трубопровод", "Кислотный трубопровод", "Режим", "Дата подключения"
        ])
        self.wells_tree.setColumnWidth(0, 60)
        self.wells_tree.setColumnWidth(1, 120)
        self.wells_tree.setColumnWidth(2, 80)
        self.wells_tree.setColumnWidth(3, 120)
        self.wells_tree.setColumnWidth(4, 140)
        self.wells_tree.setColumnWidth(5, 100)
        self.wells_tree.setColumnWidth(6, 120)
        main_layout.addWidget(self.wells_tree)
        
        # Кнопки управления
        btn_frame = QFrame()
        btn_frame.setStyleSheet("""
            QFrame {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        btn_layout = QHBoxLayout(btn_frame)
        btn_layout.setSpacing(10)
        
        connect_vr_btn = QPushButton("🔌 Подключить к ВР")
        connect_vr_btn.clicked.connect(self.connect_well_to_vr)
        
        connect_acid_btn = QPushButton("🧪 Подключить к кислоте")
        connect_acid_btn.clicked.connect(self.connect_well_to_acid)
        
        disconnect_btn = QPushButton("❌ Отключить")
        disconnect_btn.clicked.connect(self.disconnect_well)
        
        btn_layout.addWidget(connect_vr_btn)
        btn_layout.addWidget(connect_acid_btn)
        btn_layout.addWidget(disconnect_btn)
        btn_layout.addStretch()
        
        main_layout.addWidget(btn_frame)
        
        layout.addWidget(main_frame)
        
        # Информационная панель
        info_frame = QFrame()
        info_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        info_layout = QHBoxLayout(info_frame)
        
        self.info_label = QLabel("Выберите блок для управления скважинами")
        self.info_label.setStyleSheet("color: #CCCCCC; font-style: italic;")
        info_layout.addWidget(self.info_label)
        
        layout.addWidget(info_frame)
    
    def load_blocks(self):
        """Загружает список блоков."""
        try:
            with self.db.connect() as con:
                blocks = list(con.execute("SELECT id, block_no FROM blocks ORDER BY block_no"))
            
            self.block_combo.clear()
            for block in blocks:
                self.block_combo.addItem(f"{block['block_no']} (ID: {block['id']})", block['id'])
            
            if blocks:
                self.block_combo.setCurrentIndex(0)
                self.on_block_changed(self.block_combo.currentText())
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить блоки: {e}")
    
    def on_block_changed(self, text):
        """Обработчик изменения выбранного блока."""
        if not text:
            return
        
        try:
            block_id = self.block_combo.currentData()
            self.current_block_id = block_id
            self.refresh_data()
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при выборе блока: {e}")
    
    def refresh_data(self):
        """Обновляет данные скважин."""
        if not self.current_block_id:
            return
        
        try:
            # Очищаем дерево
            self.wells_tree.clear()
            
            # Получаем подключения скважин
            connections = self.pipeline_service.get_block_current_connections(self.current_block_id)
            
            # Заполняем дерево
            for conn in connections:
                item = QTreeWidgetItem([
                    str(conn['well_id']),
                    conn['well_no'],
                    conn['well_type'],
                    conn.get('vr_pipeline_name', 'ПР'),
                    conn.get('acid_pipeline_name', 'Нет'),
                    conn.get('mode', 'N/A'),
                    conn.get('connection_date', 'N/A')
                ])
                self.wells_tree.addTopLevelItem(item)
            
            # Обновляем информацию
            self.info_label.setText(f"Блок {self.current_block_id}: {len(connections)} скважин")
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить данные скважин: {e}")
    
    def connect_well_to_vr(self):
        """Подключение скважины к ВР."""
        current_item = self.wells_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Предупреждение", "Выберите скважину")
            return
        
        try:
            well_id = int(current_item.text(0))
            well_no = current_item.text(1)
            
            # Получаем конфигурацию трубопроводов
            config = self.pipeline_service.get_block_pipeline_config(self.current_block_id)
            
            if not config.vr_pipelines:
                QMessageBox.warning(self, "Предупреждение", "Нет доступных ВР трубопроводов")
                return
            
            # Выбираем ВР трубопровод
            vr_names = [f"{p.name} (ID: {p.id})" for p in config.vr_pipelines]
            vr_name, ok = QInputDialog.getItem(
                self, "Подключение к ВР",
                f"Выберите ВР трубопровод для скважины {well_no}:",
                vr_names, 0, False
            )
            
            if ok and vr_name:
                vr_pipeline_id = int(vr_name.split("(ID: ")[1].rstrip(")"))
                
                # Выбираем кислотный трубопровод (опционально)
                acid_pipeline_id = None
                if config.acid_pipelines:
                    acid_names = ["Не подключать к кислоте"] + [f"{p.name} (ID: {p.id})" for p in config.acid_pipelines]
                    acid_name, ok = QInputDialog.getItem(
                        self, "Подключение к кислоте",
                        f"Подключить скважину {well_no} к кислоте?",
                        acid_names, 0, False
                    )
                    
                    if ok and acid_name != "Не подключать к кислоте":
                        acid_pipeline_id = int(acid_name.split("(ID: ")[1].rstrip(")"))
                
                # Определяем режим
                if acid_pipeline_id:
                    mode = "VR+ACID"
                else:
                    mode = "VR"
                
                # Запрашиваем дату подключения
                date_edit = QDateEdit()
                date_edit.setDate(QDate.currentDate())
                date_edit.setCalendarPopup(True)
                
                # TODO: Создать диалог с датой
                connection_date = datetime.now().strftime("%Y-%m-%d")
                
                # Подключаем скважину
                connection_id = self.pipeline_service.connect_well_to_pipeline(
                    well_id, vr_pipeline_id, acid_pipeline_id,
                    mode, connection_date, f"Подключение через GUI"
                )
                
                QMessageBox.information(self, "Успех", f"Скважина {well_no} подключена в режиме {mode}")
                self.refresh_data()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось подключить скважину: {e}")
    
    def connect_well_to_acid(self):
        """Подключение скважины к кислоте."""
        # Используем тот же диалог, что и для ВР
        self.connect_well_to_vr()
    
    def disconnect_well(self):
        """Отключение скважины."""
        current_item = self.wells_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Предупреждение", "Выберите скважину")
            return
        
        try:
            well_id = int(current_item.text(0))
            well_no = current_item.text(1)
            
            reply = QMessageBox.question(
                self, "Подтверждение", 
                f"Отключить скважину {well_no} от всех трубопроводов?\nЭто действие нельзя отменить.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                # Отключаем скважину
                disconnection_date = datetime.now().strftime("%Y-%m-%d")
                
                success = self.pipeline_service.disconnect_well(well_id, disconnection_date)
                
                if success:
                    QMessageBox.information(self, "Успех", f"Скважина {well_no} отключена")
                    self.refresh_data()
                else:
                    QMessageBox.critical(self, "Ошибка", "Не удалось отключить скважину")
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось отключить скважину: {e}") 