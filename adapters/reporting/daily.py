from __future__ import annotations
from typing import Dict, Any, List, Optional
from pathlib import Path
import io
from .base import ReportGenerator
from core.services import ReadingsService, AcidService, ModeService

# Импорты для Excel
try:
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    Font = PatternFill = Alignment = Border = Side = get_column_letter = None

class DailyReportGenerator(ReportGenerator):
    """Генератор ежедневных отчётов в Excel."""
    
    def __init__(self, db):
        super().__init__(db)
        self.readings_service = ReadingsService(db)
        self.acid_service = AcidService(db)
        self.mode_service = ModeService(db)
    
    def generate(self, date: str, **kwargs) -> bytes:
        """Генерирует ежедневный отчёт за дату."""
        if not self._validate_date_format(date):
            raise ValueError(f"Неверный формат даты: {date}")
        
        try:
            # Получаем данные для отчёта
            report_data = self._collect_daily_data(date)
            
            # Создаём Excel файл
            excel_bytes = self._create_excel_report(report_data, date)
            
            return excel_bytes
            
        except Exception as e:
            raise RuntimeError(f"Ошибка генерации отчёта: {e}")
    
    def save_to_file(self, filepath: str | Path, **kwargs) -> bool:
        """Сохраняет отчёт в Excel файл."""
        try:
            date = kwargs.get('date')
            if not date:
                raise ValueError("Не указана дата для отчёта")
            
            excel_bytes = self.generate(date=date)
            
            filepath = Path(filepath)
            self._ensure_directory(filepath)
            
            with open(filepath, 'wb') as f:
                f.write(excel_bytes)
            
            return True
            
        except Exception as e:
            print(f"Ошибка сохранения отчёта: {e}")
            return False
    
    def _collect_daily_data(self, date: str) -> Dict[str, Any]:
        """Собирает данные для ежедневного отчёта."""
        with self.db.connect() as con:
            # Основные показания
            readings = list(con.execute("""
                SELECT dr.*, w.well_no, w.type as well_type, b.block_no, b.area_m2
                FROM daily_readings dr
                JOIN wells w ON dr.well_id = w.id
                JOIN blocks b ON dr.block_id = b.id
                WHERE dr.date = ?
                ORDER BY b.block_no, w.well_no
            """, (date,)))
            
            # Сводка по блокам
            blocks_summary = []
            for reading in readings:
                block_id = reading['block_id']
                if not any(b['block_id'] == block_id for b in blocks_summary):
                    summary = self.readings_service.calculate_block_summary(date, block_id)
                    blocks_summary.append(summary)
            
            # Режимы скважин на дату
            well_modes = {}
            for reading in readings:
                well_id = reading['well_id']
                if well_id not in well_modes:
                    mode = self.mode_service.get_well_mode_on_date(well_id, date)
                    well_modes[well_id] = mode
            
            # Данные по кислоте
            acid_data = self.acid_service.calculate_vr_share_allocation(date)
            
            # Валидация показаний
            validation_results = []
            for reading in readings:
                from core.models.readings import DailyReading
                # Убираем поля, которые не входят в DailyReading
                reading_data = {k: v for k, v in reading.items() 
                               if k in DailyReading.__annotations__}
                reading_obj = DailyReading(**reading_data)
                validation = self.readings_service.validate_reading(reading_obj)
                if not validation['is_valid']:
                    validation_results.append({
                        'well_id': reading['well_id'],
                        'well_no': reading['well_no'],
                        'errors': validation['errors'],
                        'warnings': validation['warnings']
                    })
        
        return {
            'date': date,
            'readings': readings,
            'blocks_summary': blocks_summary,
            'well_modes': well_modes,
            'acid_data': acid_data,
            'validation_results': validation_results
        }
    
    def _create_excel_report(self, data: Dict[str, Any], date: str) -> bytes:
        """Создаёт Excel отчёт."""
        try:
            import openpyxl
        except ImportError:
            raise ImportError("Для генерации Excel отчётов требуется openpyxl. Установите: pip install openpyxl")
        
        # Создаём новую книгу
        wb = openpyxl.Workbook()
        
        # Удаляем стандартный лист
        wb.remove(wb.active)
        
        # Создаём листы
        self._create_summary_sheet(wb, data)
        self._create_readings_sheet(wb, data)
        self._create_acid_sheet(wb, data)
        self._create_validation_sheet(wb, data)
        
        # Сохраняем в bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        return output.getvalue()
    
    def _create_summary_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист сводки."""
        ws = wb.create_sheet("Сводка")
        
        # Заголовок
        ws['A1'] = f"Ежедневный отчёт за {data['date']}"
        ws['A1'].font = Font(size=16, bold=True)
        ws.merge_cells('A1:F1')
        
        # Сводка по блокам
        row = 3
        ws[f'A{row}'] = "Сводка по блокам"
        ws[f'A{row}'].font = Font(bold=True)
        row += 1
        
        headers = ['Блок', 'Скважин', 'PR (м³)', 'PR (ч)', 'Дебит (м³/ч)', 'VR (м³)', 'VR (ч)', 'Инжективность (м³/ч)']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        row += 1
        for summary in data['blocks_summary']:
            ws[f'A{row}'] = summary['block_id']
            ws[f'B{row}'] = summary['wells_count']
            ws[f'C{row}'] = summary['pr_m3']
            ws[f'D{row}'] = summary['pr_hours']
            ws[f'E{row}'] = summary['pr_rate_m3ph']
            ws[f'F{row}'] = summary['vr_m3']
            ws[f'G{row}'] = summary['vr_hours']
            ws[f'H{row}'] = summary['injectivity_m3ph']
            row += 1
        
        # Автоподбор ширины колонок
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
    
    def _create_readings_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист показаний."""
        ws = wb.create_sheet("Показания")
        
        # Заголовки
        headers = ['Блок', 'Скважина', 'Тип', 'PR пред', 'PR тек', 'PR объём', 'PR часы', 'PR простой', 
                  'VR объём', 'VR часы', 'VR простой', 'Режим']
        
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        # Данные
        for row_idx, reading in enumerate(data['readings'], 2):
            ws[f'A{row_idx}'] = reading['block_no']
            ws[f'B{row_idx}'] = reading['well_no']
            ws[f'C{row_idx}'] = reading['well_type']
            ws[f'D{row_idx}'] = reading['pr_counter_prev_eff']
            ws[f'E{row_idx}'] = reading['pr_counter_curr']
            
            # Создаём объект DailyReading для расчётов
            from core.models.readings import DailyReading
            reading_data = {k: v for k, v in reading.items() 
                           if k in DailyReading.__annotations__}
            reading_obj = DailyReading(**reading_data)
            ws[f'F{row_idx}'] = self.readings_service.calculate_pr_volume(reading_obj)
            
            ws[f'G{row_idx}'] = reading['pr_hours']
            ws[f'H{row_idx}'] = reading['pr_downtime_h']
            ws[f'I{row_idx}'] = reading['vr_volume_m3']
            ws[f'J{row_idx}'] = reading['vr_hours']
            ws[f'K{row_idx}'] = reading['vr_downtime_h']
            ws[f'L{row_idx}'] = data['well_modes'].get(reading['well_id'], 'N/A')
        
        # Автоподбор ширины колонок
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
    
    def _create_acid_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист по кислоте."""
        ws = wb.create_sheet("Кислота")
        
        acid_data = data['acid_data']
        
        # Заголовок
        ws['A1'] = f"Распределение кислоты за {data['date']}"
        ws['A1'].font = Font(size=14, bold=True)
        ws.merge_cells('A1:D1')
        
        # Общие данные
        row = 3
        ws[f'A{row}'] = "Расход склада (т):"
        ws[f'B{row}'] = acid_data.get('warehouse_consumption_t', 0)
        row += 1
        ws[f'A{row}'] = "Общий VR (м³):"
        ws[f'B{row}'] = acid_data.get('total_vr_m3', 0)
        row += 1
        ws[f'A{row}'] = "Статус:"
        ws[f'B{row}'] = acid_data.get('status', 'N/A')
        
        # Детализация по блокам
        row += 2
        ws[f'A{row}'] = "Распределение по блокам"
        ws[f'A{row}'].font = Font(bold=True)
        row += 1
        
        headers = ['Блок', 'VR (м³)', 'Доля', 'Кислота (т)']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        row += 1
        for block_data in acid_data.get('blocks', []):
            ws[f'A{row}'] = block_data['block_id']
            ws[f'B{row}'] = block_data['vr_m3']
            ws[f'C{row}'] = f"{block_data['share']:.1%}"
            ws[f'D{row}'] = block_data['acid_tons']
            row += 1
        
        # Автоподбор ширины колонок
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
    
    def _create_validation_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист валидации."""
        ws = wb.create_sheet("Валидация")
        
        # Заголовок
        ws['A1'] = "Результаты валидации показаний"
        ws['A1'].font = Font(size=14, bold=True)
        ws.merge_cells('A1:C1')
        
        if not data['validation_results']:
            ws['A3'] = "Ошибок и предупреждений не найдено"
            return
        
        # Заголовки
        row = 3
        headers = ['Скважина', 'Ошибки', 'Предупреждения']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        # Данные
        row += 1
        for validation in data['validation_results']:
            ws[f'A{row}'] = validation['well_no']
            ws[f'B{row}'] = '; '.join(validation['errors'])
            ws[f'C{row}'] = '; '.join(validation['warnings'])
            row += 1
        
        # Автоподбор ширины колонок
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width 