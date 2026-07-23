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

class SummaryReportGenerator(ReportGenerator):
    """Генератор сводных отчётов за период."""
    
    def __init__(self, db):
        super().__init__(db)
        self.readings_service = ReadingsService(db)
        self.acid_service = AcidService(db)
        self.mode_service = ModeService(db)
    
    def generate(self, start_date: str, end_date: str, **kwargs) -> bytes:
        """Генерирует сводный отчёт за период."""
        if not self._validate_date_format(start_date):
            raise ValueError(f"Неверный формат начальной даты: {start_date}")
        if not self._validate_date_format(end_date):
            raise ValueError(f"Неверный формат конечной даты: {end_date}")
        
        try:
            # Получаем данные для отчёта
            report_data = self._collect_summary_data(start_date, end_date)
            
            # Создаём Excel файл
            excel_bytes = self._create_excel_report(report_data, start_date, end_date)
            
            return excel_bytes
            
        except Exception as e:
            raise RuntimeError(f"Ошибка генерации сводного отчёта: {e}")
    
    def save_to_file(self, filepath: str | Path, **kwargs) -> bool:
        """Сохраняет сводный отчёт в Excel файл."""
        try:
            start_date = kwargs.get('start_date')
            end_date = kwargs.get('end_date')
            if not start_date or not end_date:
                raise ValueError("Не указаны даты для сводного отчёта")
            
            excel_bytes = self.generate(start_date=start_date, end_date=end_date)
            
            filepath = Path(filepath)
            self._ensure_directory(filepath)
            
            with open(filepath, 'wb') as f:
                f.write(excel_bytes)
            
            return True
            
        except Exception as e:
            print(f"Ошибка сохранения сводного отчёта: {e}")
            return False
    
    def _collect_summary_data(self, start_date: str, end_date: str) -> Dict[str, Any]:
        """Собирает данные для сводного отчёта."""
        with self.db.connect() as con:
            # Сводка по дням
            daily_summaries = list(con.execute("""
                SELECT date, 
                       COUNT(DISTINCT block_id) as blocks_count,
                       COUNT(DISTINCT well_id) as wells_count,
                       SUM(COALESCE(pr_counter_curr - pr_counter_prev_eff, 0)) as total_pr_m3,
                       SUM(COALESCE(pr_hours, 0)) as total_pr_hours,
                       SUM(COALESCE(vr_volume_m3, 0)) as total_vr_m3,
                       SUM(COALESCE(vr_hours, 0)) as total_vr_hours
                FROM daily_readings 
                WHERE date BETWEEN ? AND ?
                GROUP BY date
                ORDER BY date
            """, (start_date, end_date)))
            
            # Сводка по блокам за период
            blocks_summary = list(con.execute("""
                SELECT b.block_no, b.area_m2,
                       COUNT(DISTINCT dr.well_id) as wells_count,
                       SUM(COALESCE(dr.pr_counter_curr - dr.pr_counter_prev_eff, 0)) as total_pr_m3,
                       SUM(COALESCE(dr.pr_hours, 0)) as total_pr_hours,
                       SUM(COALESCE(dr.vr_volume_m3, 0)) as total_vr_m3,
                       SUM(COALESCE(dr.vr_hours, 0)) as total_vr_hours
                FROM blocks b
                LEFT JOIN daily_readings dr ON b.id = dr.block_id 
                    AND dr.date BETWEEN ? AND ?
                GROUP BY b.id, b.block_no, b.area_m2
                ORDER BY b.block_no
            """, (start_date, end_date)))
            
            # Статистика режимов
            mode_stats = self.mode_service.get_mode_statistics(start_date, end_date)
            
            # Данные по кислоте за период
            acid_summary = []
            current_date = start_date
            while current_date <= end_date:
                try:
                    acid_data = self.acid_service.get_acid_reconciliation_summary(current_date)
                    if acid_data['warehouse_consumption_t'] > 0:
                        acid_summary.append(acid_data)
                except:
                    pass  # Пропускаем даты без данных
                
                # Увеличиваем дату на день
                from datetime import datetime, timedelta
                dt = datetime.strptime(current_date, '%Y-%m-%d')
                dt += timedelta(days=1)
                current_date = dt.strftime('%Y-%m-%d')
            
            # Топ скважин по объёмам
            top_wells = list(con.execute("""
                SELECT w.well_no, w.type, b.block_no,
                       SUM(COALESCE(dr.pr_counter_curr - dr.pr_counter_prev_eff, 0)) as total_pr_m3,
                       SUM(COALESCE(dr.vr_volume_m3, 0)) as total_vr_m3,
                       SUM(COALESCE(dr.pr_hours, 0)) as total_pr_hours,
                       SUM(COALESCE(dr.vr_hours, 0)) as total_vr_hours
                FROM wells w
                JOIN blocks b ON w.block_id = b.id
                LEFT JOIN daily_readings dr ON w.id = dr.well_id 
                    AND dr.date BETWEEN ? AND ?
                GROUP BY w.id, w.well_no, w.type, b.block_no
                HAVING total_pr_m3 > 0 OR total_vr_m3 > 0
                ORDER BY total_pr_m3 DESC, total_vr_m3 DESC
                LIMIT 20
            """, (start_date, end_date)))
        
        return {
            'start_date': start_date,
            'end_date': end_date,
            'daily_summaries': daily_summaries,
            'blocks_summary': blocks_summary,
            'mode_stats': mode_stats,
            'acid_summary': acid_summary,
            'top_wells': top_wells
        }
    
    def _create_excel_report(self, data: Dict[str, Any], start_date: str, end_date: str) -> bytes:
        """Создаёт Excel сводный отчёт."""
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise ImportError("Для генерации Excel отчётов требуется openpyxl. Установите: pip install openpyxl")
        
        # Создаём новую книгу
        wb = openpyxl.Workbook()
        
        # Удаляем стандартный лист
        wb.remove(wb.active)
        
        # Создаём листы
        self._create_period_summary_sheet(wb, data)
        self._create_daily_trends_sheet(wb, data)
        self._create_blocks_period_sheet(wb, data)
        self._create_mode_statistics_sheet(wb, data)
        self._create_acid_period_sheet(wb, data)
        self._create_top_wells_sheet(wb, data)
        
        # Сохраняем в bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        return output.getvalue()
    
    def _create_period_summary_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист сводки за период."""
        ws = wb.create_sheet("Сводка за период")
        
        # Заголовок
        ws['A1'] = f"Сводный отчёт за период {data['start_date']} - {data['end_date']}"
        ws['A1'].font = Font(size=16, bold=True)
        ws.merge_cells('A1:F1')
        
        # Общие показатели
        row = 3
        ws[f'A{row}'] = "Общие показатели за период"
        ws[f'A{row}'].font = Font(bold=True, size=14)
        row += 1
        
        # Вычисляем общие суммы
        total_pr_m3 = sum(d['total_pr_m3'] for d in data['daily_summaries'])
        total_vr_m3 = sum(d['total_vr_m3'] for d in data['daily_summaries'])
        total_pr_hours = sum(d['total_pr_hours'] for d in data['daily_summaries'])
        total_vr_hours = sum(d['total_vr_hours'] for d in data['daily_summaries'])
        
        ws[f'A{row}'] = "Общий объём PR (м³):"
        ws[f'B{row}'] = total_pr_m3
        row += 1
        ws[f'A{row}'] = "Общий объём VR (м³):"
        ws[f'B{row}'] = total_vr_m3
        row += 1
        ws[f'A{row}'] = "Общие часы работы PR:"
        ws[f'B{row}'] = total_pr_hours
        row += 1
        ws[f'A{row}'] = "Общие часы работы VR:"
        ws[f'B{row}'] = total_vr_hours
        row += 1
        
        if total_pr_hours > 0:
            ws[f'A{row}'] = "Средний дебит PR (м³/ч):"
            ws[f'B{row}'] = round(total_pr_m3 / total_pr_hours, 3)
            row += 1
        
        if total_vr_hours > 0:
            ws[f'A{row}'] = "Средняя инжективность VR (м³/ч):"
            ws[f'B{row}'] = round(total_vr_m3 / total_vr_hours, 3)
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
    
    def _create_daily_trends_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист ежедневных трендов."""
        ws = wb.create_sheet("Ежедневные тренды")
        
        # Заголовки
        headers = ['Дата', 'Блоков', 'Скважин', 'PR (м³)', 'PR (ч)', 'VR (м³)', 'VR (ч)']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        # Данные
        for row_idx, daily in enumerate(data['daily_summaries'], 2):
            ws[f'A{row_idx}'] = daily['date']
            ws[f'B{row_idx}'] = daily['blocks_count']
            ws[f'C{row_idx}'] = daily['wells_count']
            ws[f'D{row_idx}'] = daily['total_pr_m3']
            ws[f'E{row_idx}'] = daily['total_pr_hours']
            ws[f'F{row_idx}'] = daily['total_vr_m3']
            ws[f'G{row_idx}'] = daily['total_vr_hours']
        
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
    
    def _create_blocks_period_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист сводки по блокам за период."""
        ws = wb.create_sheet("Блоки за период")
        
        # Заголовки
        headers = ['Блок', 'Площадь (м²)', 'Скважин', 'PR (м³)', 'PR (ч)', 'VR (м³)', 'VR (ч)', 'Ср. дебит', 'Ср. инжективность']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        # Данные
        for row_idx, block in enumerate(data['blocks_summary'], 2):
            ws[f'A{row_idx}'] = block['block_no']
            ws[f'B{row_idx}'] = block['area_m2']
            ws[f'C{row_idx}'] = block['wells_count']
            ws[f'D{row_idx}'] = block['total_pr_m3']
            ws[f'E{row_idx}'] = block['total_pr_hours']
            ws[f'F{row_idx}'] = block['total_vr_m3']
            ws[f'G{row_idx}'] = block['total_vr_hours']
            
            # Средние показатели
            if block['total_pr_hours'] > 0:
                ws[f'H{row_idx}'] = round(block['total_pr_m3'] / block['total_pr_hours'], 3)
            if block['total_vr_hours'] > 0:
                ws[f'I{row_idx}'] = round(block['total_vr_m3'] / block['total_vr_hours'], 3)
        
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
    
    def _create_mode_statistics_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист статистики режимов."""
        ws = wb.create_sheet("Статистика режимов")
        
        mode_stats = data['mode_stats']
        
        # Заголовок
        ws['A1'] = f"Статистика режимов за период {mode_stats['period']['start']} - {mode_stats['period']['end']}"
        ws['A1'].font = Font(size=14, bold=True)
        ws.merge_cells('A1:D1')
        
        # Режимы скважин
        row = 3
        ws[f'A{row}'] = "Режимы скважин"
        ws[f'A{row}'].font = Font(bold=True)
        row += 1
        
        headers = ['Режим', 'Количество скважин', 'Количество интервалов']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        row += 1
        for mode_stat in mode_stats['well_modes']:
            ws[f'A{row}'] = mode_stat['mode']
            ws[f'B{row}'] = mode_stat['wells_count']
            ws[f'C{row}'] = mode_stat['intervals_count']
            row += 1
        
        # Режимы блоков
        row += 2
        ws[f'A{row}'] = "Режимы блоков"
        ws[f'A{row}'].font = Font(bold=True)
        row += 1
        
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        row += 1
        for mode_stat in mode_stats['block_modes']:
            ws[f'A{row}'] = mode_stat['mode']
            ws[f'B{row}'] = mode_stat['blocks_count']
            ws[f'C{row}'] = mode_stat['intervals_count']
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
    
    def _create_acid_period_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист по кислоте за период."""
        ws = wb.create_sheet("Кислота за период")
        
        # Заголовок
        ws['A1'] = f"Сводка по кислоте за период {data['start_date']} - {data['end_date']}"
        ws['A1'].font = Font(size=14, bold=True)
        ws.merge_cells('A1:F1')
        
        if not data['acid_summary']:
            ws['A3'] = "Данных по кислоте за период не найдено"
            return
        
        # Заголовки
        row = 3
        headers = ['Дата', 'Расход склада (т)', 'Распределено (т)', 'Разница (т)', 'KPI (%)', 'Статус']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        # Данные
        row += 1
        for acid_data in data['acid_summary']:
            ws[f'A{row}'] = acid_data['date']
            ws[f'B{row}'] = acid_data['warehouse_consumption_t']
            ws[f'C{row}'] = acid_data['distributed_t']
            ws[f'D{row}'] = acid_data['delta_t']
            ws[f'E{row}'] = acid_data['kpi_delta_pct']
            ws[f'F{row}'] = acid_data['status']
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
    
    def _create_top_wells_sheet(self, wb, data: Dict[str, Any]):
        """Создаёт лист топ скважин."""
        ws = wb.create_sheet("Топ скважин")
        
        # Заголовок
        ws['A1'] = f"Топ-20 скважин по объёмам за период {data['start_date']} - {data['end_date']}"
        ws['A1'].font = Font(size=14, bold=True)
        ws.merge_cells('A1:I1')
        
        # Заголовки
        row = 3
        headers = ['Скважина', 'Тип', 'Блок', 'PR (м³)', 'VR (м³)', 'PR (ч)', 'VR (ч)', 'Ср. дебит', 'Ср. инжективность']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
        
        # Данные
        row += 1
        for well in data['top_wells']:
            ws[f'A{row}'] = well['well_no']
            ws[f'B{row}'] = well['type']
            ws[f'C{row}'] = well['block_no']
            ws[f'D{row}'] = well['total_pr_m3']
            ws[f'E{row}'] = well['total_vr_m3']
            ws[f'F{row}'] = well['total_pr_hours']
            ws[f'G{row}'] = well['total_vr_hours']
            
            # Средние показатели
            if well['total_pr_hours'] > 0:
                ws[f'H{row}'] = round(well['total_pr_m3'] / well['total_pr_hours'], 3)
            if well['total_vr_hours'] > 0:
                ws[f'I{row}'] = round(well['total_vr_m3'] / well['total_vr_hours'], 3)
            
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