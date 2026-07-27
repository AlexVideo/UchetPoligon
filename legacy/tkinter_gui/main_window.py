import tkinter as tk
from tkinter import ttk, messagebox
from typing import Dict, Any
import sqlite3
from pathlib import Path
import sys

# Добавляем корневую папку в путь для импорта
sys.path.append(str(Path(__file__).parent.parent))

from core.db.dao import Database
from core.services import PipelineService, AcidService, ReadingsService, ModeService

class MainWindow:
    """Главное окно приложения."""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Учёт Полигон - Система управления трубопроводами")
        self.root.geometry("1200x800")
        
        # Инициализация базы данных
        self.db = Database()
        self.pipeline_service = PipelineService(self.db)
        self.acid_service = AcidService(self.db)
        self.readings_service = ReadingsService(self.db)
        self.mode_service = ModeService(self.db)
        
        self.setup_ui()
        self.load_data()
    
    def setup_ui(self):
        """Настройка интерфейса."""
        # Главное меню
        self.create_menu()
        
        # Основной контейнер
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Вкладки
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        # Создаём вкладки
        self.create_pipeline_tab()
        self.create_wells_tab()
        self.create_readings_tab()
        self.create_reports_tab()
    
    def create_menu(self):
        """Создание главного меню."""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        # Файл
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Файл", menu=file_menu)
        file_menu.add_command(label="Обновить данные", command=self.load_data)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.root.quit)
        
        # Инструменты
        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Инструменты", menu=tools_menu)
        tools_menu.add_command(label="Настройки блоков", command=self.show_block_settings)
        tools_menu.add_command(label="Миграция БД", command=self.run_migration)
        
        # Справка
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Справка", menu=help_menu)
        help_menu.add_command(label="О программе", command=self.show_about)
    
    def create_pipeline_tab(self):
        """Вкладка управления трубопроводами."""
        pipeline_frame = ttk.Frame(self.notebook)
        self.notebook.add(pipeline_frame, text="Трубопроводы")
        
        # Верхняя панель
        top_frame = ttk.Frame(pipeline_frame)
        top_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(top_frame, text="Блок:").pack(side=tk.LEFT)
        self.block_var = tk.StringVar()
        self.block_combo = ttk.Combobox(top_frame, textvariable=self.block_var, state="readonly")
        self.block_combo.pack(side=tk.LEFT, padx=5)
        self.block_combo.bind("<<ComboboxSelected>>", self.on_block_selected)
        
        ttk.Button(top_frame, text="Обновить", command=self.refresh_pipeline_data).pack(side=tk.LEFT, padx=5)
        
        # Основная область
        main_pipeline_frame = ttk.Frame(pipeline_frame)
        main_pipeline_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Левая панель - трубопроводы ВР
        left_frame = ttk.LabelFrame(main_pipeline_frame, text="Трубопроводы ВР")
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        # Список трубопроводов ВР
        self.vr_tree = ttk.Treeview(left_frame, columns=("pipeline_no", "name", "wells"), show="tree headings")
        self.vr_tree.heading("#0", text="ID")
        self.vr_tree.heading("pipeline_no", text="№")
        self.vr_tree.heading("name", text="Название")
        self.vr_tree.heading("wells", text="Скважин")
        self.vr_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Кнопки управления ВР
        vr_btn_frame = ttk.Frame(left_frame)
        vr_btn_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(vr_btn_frame, text="Добавить ВР", command=self.add_vr_pipeline).pack(side=tk.LEFT, padx=2)
        ttk.Button(vr_btn_frame, text="Удалить ВР", command=self.remove_vr_pipeline).pack(side=tk.LEFT, padx=2)
        
        # Правая панель - трубопроводы кислоты
        right_frame = ttk.LabelFrame(main_pipeline_frame, text="Трубопроводы кислоты")
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))
        
        # Список трубопроводов кислоты
        self.acid_tree = ttk.Treeview(right_frame, columns=("pipeline_no", "name", "vr_pipeline", "wells"), show="tree headings")
        self.acid_tree.heading("#0", text="ID")
        self.acid_tree.heading("pipeline_no", text="№")
        self.acid_tree.heading("name", text="Название")
        self.acid_tree.heading("vr_pipeline", text="Подключен к ВР")
        self.acid_tree.heading("wells", text="Скважин")
        self.acid_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Кнопки управления кислотными трубопроводами
        acid_btn_frame = ttk.Frame(right_frame)
        acid_btn_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(acid_btn_frame, text="Добавить К", command=self.add_acid_pipeline).pack(side=tk.LEFT, padx=2)
        ttk.Button(acid_btn_frame, text="Удалить К", command=self.remove_acid_pipeline).pack(side=tk.LEFT, padx=2)
    
    def create_wells_tab(self):
        """Вкладка управления скважинами."""
        wells_frame = ttk.Frame(self.notebook)
        self.notebook.add(wells_frame, text="Скважины")
        
        # Верхняя панель
        top_frame = ttk.Frame(wells_frame)
        top_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(top_frame, text="Блок:").pack(side=tk.LEFT)
        self.wells_block_var = tk.StringVar()
        self.wells_block_combo = ttk.Combobox(top_frame, textvariable=self.wells_block_var, state="readonly")
        self.wells_block_combo.pack(side=tk.LEFT, padx=5)
        self.wells_block_combo.bind("<<ComboboxSelected>>", self.on_wells_block_selected)
        
        ttk.Button(top_frame, text="Обновить", command=self.refresh_wells_data).pack(side=tk.LEFT, padx=5)
        
        # Основная область
        main_wells_frame = ttk.Frame(wells_frame)
        main_wells_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Список скважин
        self.wells_tree = ttk.Treeview(main_wells_frame, columns=("well_no", "type", "vr_pipeline", "acid_pipeline", "mode"), show="tree headings")
        self.wells_tree.heading("#0", text="ID")
        self.wells_tree.heading("well_no", text="№ скважины")
        self.wells_tree.heading("type", text="Тип")
        self.wells_tree.heading("vr_pipeline", text="ВР трубопровод")
        self.wells_tree.heading("acid_pipeline", text="Кислотный трубопровод")
        self.wells_tree.heading("mode", text="Режим")
        self.wells_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Кнопки управления
        btn_frame = ttk.Frame(main_wells_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(btn_frame, text="Подключить к ВР", command=self.connect_well_to_vr).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Подключить к кислоте", command=self.connect_well_to_acid).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Отключить", command=self.disconnect_well).pack(side=tk.LEFT, padx=2)
    
    def create_readings_tab(self):
        """Вкладка показаний счётчиков."""
        readings_frame = ttk.Frame(self.notebook)
        self.notebook.add(readings_frame, text="Показания")
        
        # Верхняя панель
        top_frame = ttk.Frame(readings_frame)
        top_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(top_frame, text="Дата:").pack(side=tk.LEFT)
        self.date_var = tk.StringVar()
        self.date_entry = ttk.Entry(top_frame, textvariable=self.date_var, width=12)
        self.date_entry.pack(side=tk.LEFT, padx=5)
        self.date_entry.insert(0, "2025-07-15")
        
        ttk.Label(top_frame, text="Блок:").pack(side=tk.LEFT, padx=(10, 0))
        self.readings_block_var = tk.StringVar()
        self.readings_block_combo = ttk.Combobox(top_frame, textvariable=self.readings_block_var, state="readonly")
        self.readings_block_combo.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(top_frame, text="Загрузить", command=self.load_readings_data).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_frame, text="Сохранить", command=self.save_readings_data).pack(side=tk.LEFT, padx=5)
        
        # Основная область
        main_readings_frame = ttk.Frame(readings_frame)
        main_readings_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Список показаний
        self.readings_tree = ttk.Treeview(main_readings_frame, columns=("pipeline_name", "counter_prev", "counter_curr", "volume", "hours", "downtime"), show="tree headings")
        self.readings_tree.heading("#0", text="ID")
        self.readings_tree.heading("pipeline_name", text="Трубопровод")
        self.readings_tree.heading("counter_prev", text="Пред. показания")
        self.readings_tree.heading("counter_curr", text="Тек. показания")
        self.readings_tree.heading("volume", text="Объём (м³)")
        self.readings_tree.heading("hours", text="Часы работы")
        self.readings_tree.heading("downtime", text="Простой (ч)")
        self.readings_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
    
    def create_reports_tab(self):
        """Вкладка отчётов."""
        reports_frame = ttk.Frame(self.notebook)
        self.notebook.add(reports_frame, text="Отчёты")
        
        # Верхняя панель
        top_frame = ttk.Frame(reports_frame)
        top_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(top_frame, text="Дата:").pack(side=tk.LEFT)
        self.report_date_var = tk.StringVar()
        self.report_date_entry = ttk.Entry(top_frame, textvariable=self.report_date_var, width=12)
        self.report_date_entry.pack(side=tk.LEFT, padx=5)
        self.report_date_entry.insert(0, "2025-07-15")
        
        ttk.Button(top_frame, text="Сводка по трубопроводам", command=self.generate_pipeline_report).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_frame, text="Подключения скважин", command=self.generate_connections_report).pack(side=tk.LEFT, padx=5)
        
        # Область отчёта
        report_frame = ttk.LabelFrame(reports_frame, text="Отчёт")
        report_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Текстовое поле для отчёта
        self.report_text = tk.Text(report_frame, wrap=tk.WORD)
        scrollbar = ttk.Scrollbar(report_frame, orient=tk.VERTICAL, command=self.report_text.yview)
        self.report_text.configure(yscrollcommand=scrollbar.set)
        
        self.report_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_data(self):
        """Загрузка данных."""
        try:
            # Загружаем блоки
            with self.db.connect() as con:
                blocks = list(con.execute("SELECT id, block_no FROM blocks ORDER BY block_no"))
            
            block_names = [f"{b['block_no']} (ID: {b['id']})" for b in blocks]
            block_values = [b['id'] for b in blocks]
            
            # Обновляем комбобоксы
            self.block_combo['values'] = block_names
            self.wells_block_combo['values'] = block_names
            self.readings_block_combo['values'] = block_names
            
            if blocks:
                self.block_combo.current(0)
                self.wells_block_combo.current(0)
                self.readings_block_combo.current(0)
                self.on_block_selected()
                self.on_wells_block_selected()
            
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось загрузить данные: {e}")
    
    def on_block_selected(self):
        """Обработчик выбора блока."""
        try:
            selected = self.block_combo.get()
            if selected:
                block_id = int(selected.split("(ID: ")[1].rstrip(")"))
                self.refresh_pipeline_data(block_id)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при выборе блока: {e}")
    
    def on_wells_block_selected(self):
        """Обработчик выбора блока для скважин."""
        try:
            selected = self.wells_block_combo.get()
            if selected:
                block_id = int(selected.split("(ID: ")[1].rstrip(")"))
                self.refresh_wells_data(block_id)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при выборе блока: {e}")
    
    def refresh_pipeline_data(self, block_id=None):
        """Обновление данных трубопроводов."""
        if block_id is None:
            selected = self.block_combo.get()
            if not selected:
                return
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
        
        try:
            # Очищаем деревья
            for item in self.vr_tree.get_children():
                self.vr_tree.delete(item)
            for item in self.acid_tree.get_children():
                self.acid_tree.delete(item)
            
            # Получаем конфигурацию блока
            config = self.pipeline_service.get_block_pipeline_config(block_id)
            
            # Заполняем трубопроводы ВР
            for vr_pipe in config.vr_pipelines:
                # Подсчитываем количество подключенных скважин
                connections = self.pipeline_service.get_block_current_connections(block_id)
                vr_wells_count = sum(1 for c in connections if c.get('vr_pipeline_no') == vr_pipe.pipeline_no)
                
                self.vr_tree.insert("", "end", text=str(vr_pipe.id), values=(
                    vr_pipe.pipeline_no, vr_pipe.name, vr_wells_count
                ))
            
            # Заполняем трубопроводы кислоты
            for acid_pipe in config.acid_pipelines:
                # Находим название ВР трубопровода
                vr_name = "N/A"
                for vr_pipe in config.vr_pipelines:
                    if vr_pipe.id == acid_pipe.vr_pipeline_id:
                        vr_name = vr_pipe.name
                        break
                
                # Подсчитываем количество подключенных скважин
                connections = self.pipeline_service.get_block_current_connections(block_id)
                acid_wells_count = sum(1 for c in connections if c.get('acid_pipeline_no') == acid_pipe.pipeline_no)
                
                self.acid_tree.insert("", "end", text=str(acid_pipe.id), values=(
                    acid_pipe.pipeline_no, acid_pipe.name, vr_name, acid_wells_count
                ))
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось загрузить данные трубопроводов: {e}")
    
    def refresh_wells_data(self, block_id=None):
        """Обновление данных скважин."""
        if block_id is None:
            selected = self.wells_block_combo.get()
            if not selected:
                return
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
        
        try:
            # Очищаем дерево
            for item in self.wells_tree.get_children():
                self.wells_tree.delete(item)
            
            # Получаем подключения скважин
            connections = self.pipeline_service.get_block_current_connections(block_id)
            
            # Заполняем дерево
            for conn in connections:
                self.wells_tree.insert("", "end", text=conn['well_id'], values=(
                    conn['well_no'],
                    conn['well_type'],
                    conn.get('vr_pipeline_name', 'ПР'),
                    conn.get('acid_pipeline_name', 'Нет'),
                    conn.get('mode', 'N/A')
                ))
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось загрузить данные скважин: {e}")
    
    def load_readings_data(self):
        """Загрузка данных показаний."""
        try:
            date = self.date_var.get()
            selected = self.readings_block_combo.get()
            if not selected:
                messagebox.showwarning("Предупреждение", "Выберите блок")
                return
            
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
            
            # Очищаем дерево
            for item in self.readings_tree.get_children():
                self.readings_tree.delete(item)
            
            # Получаем показания
            readings = self.pipeline_service.get_acid_pipeline_readings(date, block_id)
            
            # Заполняем дерево
            for reading in readings:
                self.readings_tree.insert("", "end", text=str(reading.id), values=(
                    f"К-{reading.acid_pipeline_id}",
                    reading.counter_prev_eff or 0.0,
                    reading.counter_curr or 0.0,
                    reading.volume_m3 or 0.0,
                    reading.hours or 0.0,
                    reading.downtime_h or 0.0
                ))
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось загрузить показания: {e}")
    
    def save_readings_data(self):
        """Сохранение данных показаний."""
        # TODO: Реализовать сохранение показаний
        messagebox.showinfo("Информация", "Функция сохранения показаний будет реализована позже")
    
    def add_vr_pipeline(self):
        """Добавление трубопровода ВР."""
        try:
            selected = self.block_combo.get()
            if not selected:
                messagebox.showwarning("Предупреждение", "Выберите блок")
                return
            
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
            
            # Получаем существующие трубопроводы
            config = self.pipeline_service.get_block_pipeline_config(block_id)
            
            from .dialogs import AddVRPipelineDialog
            dialog = AddVRPipelineDialog(self.root, block_id, config.vr_pipelines)
            result = dialog.show()
            
            if result:
                # Создаём трубопровод
                pipeline_id = self.pipeline_service.create_vr_pipeline(
                    block_id, result["pipeline_no"], result["name"]
                )
                
                messagebox.showinfo("Успех", f"Трубопровод ВР {result['name']} создан")
                self.refresh_pipeline_data(block_id)
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось создать трубопровод: {e}")
    
    def remove_vr_pipeline(self):
        """Удаление трубопровода ВР."""
        # TODO: Реализовать удаление
        messagebox.showinfo("Информация", "Функция удаления ВР трубопровода будет реализована позже")
    
    def add_acid_pipeline(self):
        """Добавление кислотного трубопровода."""
        try:
            selected = self.block_combo.get()
            if not selected:
                messagebox.showwarning("Предупреждение", "Выберите блок")
                return
            
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
            
            # Получаем существующие трубопроводы
            config = self.pipeline_service.get_block_pipeline_config(block_id)
            
            if not config.vr_pipelines:
                messagebox.showwarning("Предупреждение", "Сначала создайте трубопровод ВР")
                return
            
            from .dialogs import AddAcidPipelineDialog
            dialog = AddAcidPipelineDialog(self.root, block_id, config.vr_pipelines, config.acid_pipelines)
            result = dialog.show()
            
            if result:
                # Создаём трубопровод
                pipeline_id = self.pipeline_service.create_acid_pipeline(
                    block_id, result["pipeline_no"], result["vr_pipeline_id"], result["name"]
                )
                
                messagebox.showinfo("Успех", f"Кислотный трубопровод {result['name']} создан")
                self.refresh_pipeline_data(block_id)
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось создать кислотный трубопровод: {e}")
    
    def remove_acid_pipeline(self):
        """Удаление кислотного трубопровода."""
        # TODO: Реализовать удаление
        messagebox.showinfo("Информация", "Функция удаления кислотного трубопровода будет реализована позже")
    
    def connect_well_to_vr(self):
        """Подключение скважины к ВР."""
        try:
            # Получаем выбранную скважину
            selection = self.wells_tree.selection()
            if not selection:
                messagebox.showwarning("Предупреждение", "Выберите скважину")
                return
            
            well_id = int(selection[0])
            
            # Получаем данные блока
            selected = self.wells_block_combo.get()
            if not selected:
                return
            
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
            
            # Получаем конфигурацию трубопроводов
            config = self.pipeline_service.get_block_pipeline_config(block_id)
            
            from .dialogs import ConnectWellDialog
            dialog = ConnectWellDialog(self.root, well_id, f"ID:{well_id}", 
                                    block_id, config.vr_pipelines, config.acid_pipelines)
            result = dialog.show()
            
            if result:
                # Подключаем скважину
                connection_id = self.pipeline_service.connect_well_to_pipeline(
                    well_id, result["vr_pipeline_id"], result["acid_pipeline_id"],
                    result["mode"], result["connection_date"], result["note"]
                )
                
                messagebox.showinfo("Успех", f"Скважина подключена в режиме {result['mode']}")
                self.refresh_wells_data(block_id)
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось подключить скважину: {e}")
    
    def connect_well_to_acid(self):
        """Подключение скважины к кислоте."""
        # Используем тот же диалог, что и для ВР
        self.connect_well_to_vr()
    
    def disconnect_well(self):
        """Отключение скважины."""
        try:
            # Получаем выбранную скважину
            selection = self.wells_tree.selection()
            if not selection:
                messagebox.showwarning("Предупреждение", "Выберите скважину")
                return
            
            well_id = int(selection[0])
            
            # Получаем данные блока
            selected = self.wells_block_combo.get()
            if not selected:
                return
            
            block_id = int(selected.split("(ID: ")[1].rstrip(")"))
            
            # Отключаем скважину
            from datetime import datetime
            disconnection_date = datetime.now().strftime("%Y-%m-%d")
            
            success = self.pipeline_service.disconnect_well(well_id, disconnection_date)
            
            if success:
                messagebox.showinfo("Успех", "Скважина отключена")
                self.refresh_wells_data(block_id)
            else:
                messagebox.showerror("Ошибка", "Не удалось отключить скважину")
                
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось отключить скважину: {e}")
    
    def generate_pipeline_report(self):
        """Генерация отчёта по трубопроводам."""
        try:
            date = self.report_date_var.get()
            summary = self.acid_service.get_acid_pipeline_summary(date)
            
            report_text = f"СВОДКА ПО ТРУБОПРОВОДАМ КИСЛОТЫ\n"
            report_text += f"Дата: {date}\n"
            report_text += f"Общее потребление: {summary['total_consumption_m3']:.2f} м³\n\n"
            
            for block in summary['blocks']:
                report_text += f"Блок {block['block_no']}:\n"
                consumption = block['consumption']
                report_text += f"  Потребление: {consumption['total_consumption_m3']:.2f} м³\n"
                
                for pipeline in consumption['pipelines']:
                    report_text += f"    {pipeline['acid_pipeline_name']} -> {pipeline['vr_pipeline_name']}: "
                    report_text += f"{pipeline['volume_m3']:.2f} м³\n"
                report_text += "\n"
            
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(1.0, report_text)
            
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сгенерировать отчёт: {e}")
    
    def generate_connections_report(self):
        """Генерация отчёта по подключениям."""
        try:
            date = self.report_date_var.get()
            
            report_text = f"ПОДКЛЮЧЕНИЯ СКВАЖИН К ТРУБОПРОВОДАМ\n"
            report_text += f"Дата: {date}\n\n"
            
            with self.db.connect() as con:
                blocks = list(con.execute("SELECT id, block_no FROM blocks ORDER BY block_no"))
            
            for block in blocks:
                report_text += f"Блок {block['block_no']}:\n"
                connections = self.pipeline_service.get_block_current_connections(block['id'])
                
                for conn in connections:
                    report_text += f"  {conn['well_no']} ({conn['well_type']}): "
                    if conn.get('vr_pipeline_name'):
                        report_text += f"ВР: {conn['vr_pipeline_name']}"
                    else:
                        report_text += "ВР: ПР"
                    
                    if conn.get('acid_pipeline_name'):
                        report_text += f", К: {conn['acid_pipeline_name']}"
                    else:
                        report_text += ", К: Нет"
                    
                    report_text += f" [{conn.get('mode', 'N/A')}]\n"
                report_text += "\n"
            
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(1.0, report_text)
            
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сгенерировать отчёт: {e}")
    
    def show_block_settings(self):
        """Показать настройки блоков."""
        # TODO: Реализовать диалог настроек
        messagebox.showinfo("Информация", "Функция настроек блоков будет реализована позже")
    
    def run_migration(self):
        """Запуск миграции БД."""
        try:
            from core.db.migrate import run_all
            run_all()
            messagebox.showinfo("Успех", "Миграция базы данных выполнена успешно")
            self.load_data()  # Перезагружаем данные
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка миграции: {e}")
    
    def show_about(self):
        """Показать информацию о программе."""
        messagebox.showinfo("О программе", 
                          "Учёт Полигон - Система управления трубопроводами\n"
                          "Версия 1.0\n\n"
                          "Система для учёта и управления трубопроводами ВР и кислоты\n"
                          "на полигоне добычи.")
    
    def run(self):
        """Запуск приложения."""
        self.root.mainloop()

if __name__ == "__main__":
    app = MainWindow()
    app.run() 
