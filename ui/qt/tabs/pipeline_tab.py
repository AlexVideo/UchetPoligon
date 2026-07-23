from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QComboBox, QTreeWidget, QTreeWidgetItem, QFrame, QMessageBox,
    QInputDialog, QLineEdit
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
import sys
from pathlib import Path

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from core.db.dao import Database
from core.services import PipelineService

class PipelineTab(QWidget):
    """Вкладка управления трубопроводами."""
    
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
        title = QLabel("Управление трубопроводами")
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
        
        main_layout = QHBoxLayout(main_frame)
        main_layout.setSpacing(20)
        
        # Левая панель - трубопроводы ВР
        left_frame = QFrame()
        left_frame.setStyleSheet("""
            QFrame {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        left_layout = QVBoxLayout(left_frame)
        
        # Заголовок ВР
        vr_title = QLabel("🔵 Трубопроводы ВР")
        vr_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        vr_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        left_layout.addWidget(vr_title)
        
        # Список ВР трубопроводов
        self.vr_tree = QTreeWidget()
        self.vr_tree.setHeaderLabels(["ID", "№", "Название", "Скважин"])
        self.vr_tree.setColumnWidth(0, 60)
        self.vr_tree.setColumnWidth(1, 40)
        self.vr_tree.setColumnWidth(2, 120)
        self.vr_tree.setColumnWidth(3, 80)
        left_layout.addWidget(self.vr_tree)
        
        # Кнопки управления ВР
        vr_btn_layout = QHBoxLayout()
        add_vr_btn = QPushButton("➕ Добавить ВР")
        add_vr_btn.clicked.connect(self.add_vr_pipeline)
        remove_vr_btn = QPushButton("🗑️ Удалить ВР")
        remove_vr_btn.clicked.connect(self.remove_vr_pipeline)
        
        vr_btn_layout.addWidget(add_vr_btn)
        vr_btn_layout.addWidget(remove_vr_btn)
        left_layout.addLayout(vr_btn_layout)
        
        main_layout.addWidget(left_frame)
        
        # Правая панель - трубопроводы кислоты
        right_frame = QFrame()
        right_frame.setStyleSheet("""
            QFrame {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        right_layout = QVBoxLayout(right_frame)
        
        # Заголовок кислотных трубопроводов
        acid_title = QLabel("🟠 Трубопроводы кислоты")
        acid_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        acid_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        right_layout.addWidget(acid_title)
        
        # Список кислотных трубопроводов
        self.acid_tree = QTreeWidget()
        self.acid_tree.setHeaderLabels(["ID", "№", "Название", "Подключен к ВР", "Скважин"])
        self.acid_tree.setColumnWidth(0, 60)
        self.acid_tree.setColumnWidth(1, 40)
        self.acid_tree.setColumnWidth(2, 80)
        self.acid_tree.setColumnWidth(3, 120)
        self.acid_tree.setColumnWidth(4, 80)
        right_layout.addWidget(self.acid_tree)
        
        # Кнопки управления кислотными трубопроводами
        acid_btn_layout = QHBoxLayout()
        add_acid_btn = QPushButton("➕ Добавить К")
        add_acid_btn.clicked.connect(self.add_acid_pipeline)
        remove_acid_btn = QPushButton("🗑️ Удалить К")
        remove_acid_btn.clicked.connect(self.remove_acid_pipeline)
        
        acid_btn_layout.addWidget(add_acid_btn)
        acid_btn_layout.addWidget(remove_acid_btn)
        right_layout.addLayout(acid_btn_layout)
        
        main_layout.addWidget(right_frame)
        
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
        
        self.info_label = QLabel("Выберите блок для управления трубопроводами")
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
        """Обновляет данные трубопроводов."""
        if not self.current_block_id:
            return
        
        try:
            # Очищаем деревья
            self.vr_tree.clear()
            self.acid_tree.clear()
            
            # Получаем конфигурацию блока
            config = self.pipeline_service.get_block_pipeline_config(self.current_block_id)
            
            # Заполняем ВР трубопроводы
            for vr_pipe in config.vr_pipelines:
                # Подсчитываем количество подключенных скважин
                connections = self.pipeline_service.get_block_current_connections(self.current_block_id)
                vr_wells_count = sum(1 for c in connections if c.get('vr_pipeline_no') == vr_pipe.pipeline_no)
                
                item = QTreeWidgetItem([
                    str(vr_pipe.id),
                    str(vr_pipe.pipeline_no),
                    vr_pipe.name,
                    str(vr_wells_count)
                ])
                self.vr_tree.addTopLevelItem(item)
            
            # Заполняем кислотные трубопроводы
            for acid_pipe in config.acid_pipelines:
                # Находим название ВР трубопровода
                vr_name = "N/A"
                for vr_pipe in config.vr_pipelines:
                    if vr_pipe.id == acid_pipe.vr_pipeline_id:
                        vr_name = vr_pipe.name
                        break
                
                # Подсчитываем количество подключенных скважин
                connections = self.pipeline_service.get_block_current_connections(self.current_block_id)
                acid_wells_count = sum(1 for c in connections if c.get('acid_pipeline_no') == acid_pipe.pipeline_no)
                
                item = QTreeWidgetItem([
                    str(acid_pipe.id),
                    str(acid_pipe.pipeline_no),
                    acid_pipe.name,
                    vr_name,
                    str(acid_wells_count)
                ])
                self.acid_tree.addTopLevelItem(item)
            
            # Обновляем информацию
            self.info_label.setText(
                f"Блок {config.block_id}: {len(config.vr_pipelines)} ВР, {len(config.acid_pipelines)} кислотных трубопроводов"
            )
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить данные: {e}")
    
    def add_vr_pipeline(self):
        """Добавляет ВР трубопровод."""
        if not self.current_block_id:
            QMessageBox.warning(self, "Предупреждение", "Выберите блок")
            return
        
        try:
            # Получаем существующие трубопроводы
            config = self.pipeline_service.get_block_pipeline_config(self.current_block_id)
            
            # Находим следующий доступный номер
            existing_numbers = [p.pipeline_no for p in config.vr_pipelines]
            next_number = 1
            while next_number in existing_numbers:
                next_number += 1
            
            # Запрашиваем название
            name, ok = QInputDialog.getText(
                self, "Добавить ВР трубопровод", 
                f"Название для ВР-{next_number}:",
                QLineEdit.EchoMode.Normal,
                f"ВР-{next_number}"
            )
            
            if ok and name:
                # Создаём трубопровод
                pipeline_id = self.pipeline_service.create_vr_pipeline(
                    self.current_block_id, next_number, name
                )
                
                QMessageBox.information(self, "Успех", f"ВР трубопровод {name} создан")
                self.refresh_data()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось создать ВР трубопровод: {e}")
    
    def remove_vr_pipeline(self):
        """Удаляет ВР трубопровод."""
        current_item = self.vr_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Предупреждение", "Выберите трубопровод для удаления")
            return
        
        pipeline_id = int(current_item.text(0))
        pipeline_name = current_item.text(2)
        
        reply = QMessageBox.question(
            self, "Подтверждение", 
            f"Удалить ВР трубопровод {pipeline_name}?\nЭто действие нельзя отменить.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                # TODO: Реализовать удаление трубопровода
                QMessageBox.information(self, "Информация", "Функция удаления будет реализована позже")
                
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось удалить трубопровод: {e}")
    
    def add_acid_pipeline(self):
        """Добавляет кислотный трубопровод."""
        if not self.current_block_id:
            QMessageBox.warning(self, "Предупреждение", "Выберите блок")
            return
        
        try:
            # Получаем существующие трубопроводы
            config = self.pipeline_service.get_block_pipeline_config(self.current_block_id)
            
            if not config.vr_pipelines:
                QMessageBox.warning(self, "Предупреждение", "Сначала создайте ВР трубопровод")
                return
            
            # Находим следующий доступный номер
            existing_numbers = [p.pipeline_no for p in config.acid_pipelines]
            next_number = 1
            while next_number in existing_numbers:
                next_number += 1
            
            # Запрашиваем название
            name, ok = QInputDialog.getText(
                self, "Добавить кислотный трубопровод", 
                f"Название для К-{next_number}:",
                QLineEdit.EchoMode.Normal,
                f"К-{next_number}"
            )
            
            if ok and name:
                # Выбираем ВР трубопровод
                vr_names = [f"{p.name} (ID: {p.id})" for p in config.vr_pipelines]
                vr_name, ok = QInputDialog.getItem(
                    self, "Выбор ВР трубопровода",
                    "Подключить к ВР трубопроводу:",
                    vr_names, 0, False
                )
                
                if ok and vr_name:
                    vr_pipeline_id = int(vr_name.split("(ID: ")[1].rstrip(")"))
                    
                    # Создаём трубопровод
                    pipeline_id = self.pipeline_service.create_acid_pipeline(
                        self.current_block_id, next_number, vr_pipeline_id, name
                    )
                    
                    QMessageBox.information(self, "Успех", f"Кислотный трубопровод {name} создан")
                    self.refresh_data()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось создать кислотный трубопровод: {e}")
    
    def remove_acid_pipeline(self):
        """Удаляет кислотный трубопровод."""
        current_item = self.acid_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Предупреждение", "Выберите трубопровод для удаления")
            return
        
        pipeline_id = int(current_item.text(0))
        pipeline_name = current_item.text(2)
        
        reply = QMessageBox.question(
            self, "Подтверждение", 
            f"Удалить кислотный трубопровод {pipeline_name}?\nЭто действие нельзя отменить.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                # TODO: Реализовать удаление трубопровода
                QMessageBox.information(self, "Информация", "Функция удаления будет реализована позже")
                
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось удалить трубопровод: {e}") 