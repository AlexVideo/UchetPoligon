import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional, Tuple

class AddVRPipelineDialog:
    """Диалог добавления трубопровода ВР."""
    
    def __init__(self, parent, block_id: int, existing_pipelines: list):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Добавить трубопровод ВР")
        self.dialog.geometry("400x200")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        self.block_id = block_id
        self.existing_pipelines = existing_pipelines
        self.result = None
        
        self.setup_ui()
        self.center_on_parent(parent)
    
    def setup_ui(self):
        """Настройка интерфейса."""
        # Основной фрейм
        main_frame = ttk.Frame(self.dialog, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Номер трубопровода
        ttk.Label(main_frame, text="Номер трубопровода:").pack(anchor=tk.W, pady=(0, 5))
        
        # Находим следующий доступный номер
        existing_numbers = [p.pipeline_no for p in self.existing_pipelines]
        next_number = 1
        while next_number in existing_numbers:
            next_number += 1
        
        self.pipeline_no_var = tk.IntVar(value=next_number)
        self.pipeline_no_spinbox = ttk.Spinbox(main_frame, from_=1, to=10, 
                                              textvariable=self.pipeline_no_var, width=10)
        self.pipeline_no_spinbox.pack(anchor=tk.W, pady=(0, 10))
        
        # Название трубопровода
        ttk.Label(main_frame, text="Название:").pack(anchor=tk.W, pady=(0, 5))
        self.name_var = tk.StringVar(value=f"ВР-{next_number}")
        self.name_entry = ttk.Entry(main_frame, textvariable=self.name_var, width=20)
        self.name_entry.pack(anchor=tk.W, pady=(0, 20))
        
        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        ttk.Button(btn_frame, text="Отмена", command=self.cancel).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(btn_frame, text="Добавить", command=self.confirm).pack(side=tk.RIGHT)
        
        # Привязываем Enter к подтверждению
        self.dialog.bind("<Return>", lambda e: self.confirm())
        self.dialog.bind("<Escape>", lambda e: self.cancel())
        
        # Фокус на поле названия
        self.name_entry.focus_set()
    
    def center_on_parent(self, parent):
        """Центрирует диалог относительно родительского окна."""
        self.dialog.update_idletasks()
        
        parent_x = parent.winfo_rootx()
        parent_y = parent.winfo_rooty()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        
        dialog_width = self.dialog.winfo_width()
        dialog_height = self.dialog.winfo_height()
        
        x = parent_x + (parent_width - dialog_width) // 2
        y = parent_y + (parent_height - dialog_height) // 2
        
        self.dialog.geometry(f"+{x}+{y}")
    
    def confirm(self):
        """Подтверждение добавления."""
        pipeline_no = self.pipeline_no_var.get()
        name = self.name_var.get().strip()
        
        if not name:
            messagebox.showwarning("Предупреждение", "Введите название трубопровода")
            return
        
        if pipeline_no in [p.pipeline_no for p in self.existing_pipelines]:
            messagebox.showerror("Ошибка", f"Трубопровод с номером {pipeline_no} уже существует")
            return
        
        self.result = {
            "pipeline_no": pipeline_no,
            "name": name
        }
        self.dialog.destroy()
    
    def cancel(self):
        """Отмена."""
        self.dialog.destroy()
    
    def show(self) -> Optional[dict]:
        """Показывает диалог и возвращает результат."""
        self.dialog.wait_window()
        return self.result

class AddAcidPipelineDialog:
    """Диалог добавления кислотного трубопровода."""
    
    def __init__(self, parent, block_id: int, vr_pipelines: list, existing_pipelines: list):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Добавить кислотный трубопровод")
        self.dialog.geometry("450x250")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        self.block_id = block_id
        self.vr_pipelines = vr_pipelines
        self.existing_pipelines = existing_pipelines
        self.result = None
        
        self.setup_ui()
        self.center_on_parent(parent)
    
    def setup_ui(self):
        """Настройка интерфейса."""
        # Основной фрейм
        main_frame = ttk.Frame(self.dialog, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Номер трубопровода
        ttk.Label(main_frame, text="Номер трубопровода:").pack(anchor=tk.W, pady=(0, 5))
        
        # Находим следующий доступный номер
        existing_numbers = [p.pipeline_no for p in self.existing_pipelines]
        next_number = 1
        while next_number in existing_numbers:
            next_number += 1
        
        self.pipeline_no_var = tk.IntVar(value=next_number)
        self.pipeline_no_spinbox = ttk.Spinbox(main_frame, from_=1, to=10, 
                                              textvariable=self.pipeline_no_var, width=10)
        self.pipeline_no_spinbox.pack(anchor=tk.W, pady=(0, 10))
        
        # ВР трубопровод
        ttk.Label(main_frame, text="Подключить к ВР трубопроводу:").pack(anchor=tk.W, pady=(0, 5))
        
        if not self.vr_pipelines:
            ttk.Label(main_frame, text="Нет доступных ВР трубопроводов", 
                     foreground="red").pack(anchor=tk.W, pady=(0, 10))
            self.vr_combo = None
        else:
            vr_names = [f"{p.name} (ID: {p.id})" for p in self.vr_pipelines]
            self.vr_pipeline_var = tk.StringVar(value=vr_names[0])
            self.vr_combo = ttk.Combobox(main_frame, textvariable=self.vr_pipeline_var, 
                                        values=vr_names, state="readonly", width=30)
            self.vr_combo.pack(anchor=tk.W, pady=(0, 10))
        
        # Название трубопровода
        ttk.Label(main_frame, text="Название:").pack(anchor=tk.W, pady=(0, 5))
        self.name_var = tk.StringVar(value=f"К-{next_number}")
        self.name_entry = ttk.Entry(main_frame, textvariable=self.name_var, width=20)
        self.name_entry.pack(anchor=tk.W, pady=(0, 20))
        
        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        ttk.Button(btn_frame, text="Отмена", command=self.cancel).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(btn_frame, text="Добавить", command=self.confirm).pack(side=tk.RIGHT)
        
        # Привязываем Enter к подтверждению
        self.dialog.bind("<Return>", lambda e: self.confirm())
        self.dialog.bind("<Escape>", lambda e: self.cancel())
        
        # Фокус на поле названия
        self.name_entry.focus_set()
    
    def center_on_parent(self, parent):
        """Центрирует диалог относительно родительского окна."""
        self.dialog.update_idletasks()
        
        parent_x = parent.winfo_rootx()
        parent_y = parent.winfo_rooty()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        
        dialog_width = self.dialog.winfo_width()
        dialog_height = self.dialog.winfo_height()
        
        x = parent_x + (parent_width - dialog_width) // 2
        y = parent_y + (parent_height - dialog_height) // 2
        
        self.dialog.geometry(f"+{x}+{y}")
    
    def confirm(self):
        """Подтверждение добавления."""
        if not self.vr_pipelines:
            messagebox.showerror("Ошибка", "Нет доступных ВР трубопроводов")
            return
        
        pipeline_no = self.pipeline_no_var.get()
        name = self.name_var.get().strip()
        
        if not name:
            messagebox.showwarning("Предупреждение", "Введите название трубопровода")
            return
        
        if pipeline_no in [p.pipeline_no for p in self.existing_pipelines]:
            messagebox.showerror("Ошибка", f"Трубопровод с номером {pipeline_no} уже существует")
            return
        
        # Получаем выбранный ВР трубопровод
        selected_vr = self.vr_pipeline_var.get()
        vr_pipeline_id = int(selected_vr.split("(ID: ")[1].rstrip(")"))
        
        self.result = {
            "pipeline_no": pipeline_no,
            "name": name,
            "vr_pipeline_id": vr_pipeline_id
        }
        self.dialog.destroy()
    
    def cancel(self):
        """Отмена."""
        self.dialog.destroy()
    
    def show(self) -> Optional[dict]:
        """Показывает диалог и возвращает результат."""
        self.dialog.wait_window()
        return self.result

class ConnectWellDialog:
    """Диалог подключения скважины к трубопроводу."""
    
    def __init__(self, parent, well_id: int, well_no: str, block_id: int, 
                 vr_pipelines: list, acid_pipelines: list):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(f"Подключение скважины {well_no}")
        self.dialog.geometry("500x350")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        self.well_id = well_id
        self.well_no = well_no
        self.block_id = block_id
        self.vr_pipelines = vr_pipelines
        self.acid_pipelines = acid_pipelines
        self.result = None
        
        self.setup_ui()
        self.center_on_parent(parent)
    
    def setup_ui(self):
        """Настройка интерфейса."""
        # Основной фрейм
        main_frame = ttk.Frame(self.dialog, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Заголовок
        ttk.Label(main_frame, text=f"Скважина: {self.well_no}", 
                 font=("Arial", 12, "bold")).pack(pady=(0, 20))
        
        # ВР трубопровод
        vr_frame = ttk.LabelFrame(main_frame, text="ВР трубопровод", padding="10")
        vr_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.vr_var = tk.StringVar(value="ПР")
        ttk.Radiobutton(vr_frame, text="Подключить к ПР", 
                       variable=self.vr_var, value="ПР").pack(anchor=tk.W)
        
        for vr_pipe in self.vr_pipelines:
            ttk.Radiobutton(vr_frame, text=f"Подключить к {vr_pipe.name}", 
                           variable=self.vr_var, value=str(vr_pipe.id)).pack(anchor=tk.W)
        
        # Кислотный трубопровод
        acid_frame = ttk.LabelFrame(main_frame, text="Кислотный трубопровод", padding="10")
        acid_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.acid_var = tk.StringVar(value="Нет")
        ttk.Radiobutton(acid_frame, text="Не подключать к кислоте", 
                       variable=self.acid_var, value="Нет").pack(anchor=tk.W)
        
        for acid_pipe in self.acid_pipelines:
            ttk.Radiobutton(acid_frame, text=f"Подключить к {acid_pipe.name}", 
                           variable=self.acid_var, value=str(acid_pipe.id)).pack(anchor=tk.W)
        
        # Дата подключения
        date_frame = ttk.Frame(main_frame)
        date_frame.pack(fill=tk.X, pady=(10, 0))
        
        ttk.Label(date_frame, text="Дата подключения:").pack(side=tk.LEFT)
        self.date_var = tk.StringVar(value="2025-07-15")
        self.date_entry = ttk.Entry(date_frame, textvariable=self.date_var, width=12)
        self.date_entry.pack(side=tk.LEFT, padx=(5, 0))
        
        # Примечание
        note_frame = ttk.Frame(main_frame)
        note_frame.pack(fill=tk.X, pady=(10, 0))
        
        ttk.Label(note_frame, text="Примечание:").pack(anchor=tk.W)
        self.note_var = tk.StringVar()
        self.note_entry = ttk.Entry(note_frame, textvariable=self.note_var, width=40)
        self.note_entry.pack(fill=tk.X, pady=(5, 0))
        
        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(20, 0))
        
        ttk.Button(btn_frame, text="Отмена", command=self.cancel).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(btn_frame, text="Подключить", command=self.confirm).pack(side=tk.RIGHT)
        
        # Привязываем Enter к подтверждению
        self.dialog.bind("<Return>", lambda e: self.confirm())
        self.dialog.bind("<Escape>", lambda e: self.cancel())
        
        # Фокус на поле даты
        self.date_entry.focus_set()
    
    def center_on_parent(self, parent):
        """Центрирует диалог относительно родительского окна."""
        self.dialog.update_idletasks()
        
        parent_x = parent.winfo_rootx()
        parent_y = parent.winfo_rooty()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        
        dialog_width = self.dialog.winfo_width()
        dialog_height = self.dialog.winfo_height()
        
        x = parent_x + (parent_width - dialog_width) // 2
        y = parent_y + (parent_height - dialog_height) // 2
        
        self.dialog.geometry(f"+{x}+{y}")
    
    def confirm(self):
        """Подтверждение подключения."""
        date = self.date_var.get().strip()
        if not date:
            messagebox.showwarning("Предупреждение", "Введите дату подключения")
            return
        
        # Определяем режим подключения
        vr_pipeline_id = None
        acid_pipeline_id = None
        
        if self.vr_var.get() != "ПР":
            vr_pipeline_id = int(self.vr_var.get())
        
        if self.acid_var.get() != "Нет":
            acid_pipeline_id = int(self.acid_var.get())
        
        # Определяем режим
        if vr_pipeline_id and acid_pipeline_id:
            mode = "VR+ACID"
        elif vr_pipeline_id:
            mode = "VR"
        elif acid_pipeline_id:
            mode = "PR+ACID"
        else:
            mode = "PR"
        
        self.result = {
            "vr_pipeline_id": vr_pipeline_id,
            "acid_pipeline_id": acid_pipeline_id,
            "mode": mode,
            "connection_date": date,
            "note": self.note_var.get().strip()
        }
        self.dialog.destroy()
    
    def cancel(self):
        """Отмена."""
        self.dialog.destroy()
    
    def show(self) -> Optional[dict]:
        """Показывает диалог и возвращает результат."""
        self.dialog.wait_window()
        return self.result 
