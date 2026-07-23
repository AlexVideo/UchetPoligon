from __future__ import annotations

from datetime import date, timedelta

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import (
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from adapters.reporting import DailyReportGenerator, SummaryReportGenerator
from core.db.dao import Database
from core.services.daily_workflow import DailyWorkflowService


class ReportsTab(QWidget):
    """Просмотр и экспорт подтверждаемых производственных отчётов."""

    def __init__(self, db=None):
        super().__init__()
        self.db = db or Database()
        self.workflow = DailyWorkflowService(self.db)
        self.daily_generator = DailyReportGenerator(self.db)
        self.summary_generator = SummaryReportGenerator(self.db)
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        title = QLabel("Отчёты")
        title.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout.addWidget(title)
        filters = QHBoxLayout()
        filters.addWidget(QLabel("С:"))
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        filters.addWidget(self.start_date)
        filters.addWidget(QLabel("По:"))
        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        yesterday = date.today() - timedelta(days=1)
        q_yesterday = QDate(yesterday.year, yesterday.month, yesterday.day)
        self.start_date.setDate(q_yesterday)
        self.end_date.setDate(q_yesterday)
        self.end_date.dateChanged.connect(self.refresh)
        filters.addWidget(self.end_date)
        preview = QPushButton("Показать сутки")
        preview.clicked.connect(self.refresh)
        filters.addWidget(preview)
        filters.addStretch()
        export_day = QPushButton("Экспорт суток XLSX")
        export_day.clicked.connect(self.export_daily)
        export_period = QPushButton("Экспорт периода XLSX")
        export_period.clicked.connect(self.export_period)
        filters.addWidget(export_day)
        filters.addWidget(export_period)
        layout.addLayout(filters)
        self.status_label = QLabel()
        layout.addWidget(self.status_label)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ("Блок", "ПР, м³", "ВР, м³", "Кислота, т", "Проверено")
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

    def report_date(self) -> str:
        return self.end_date.date().toString("yyyy-MM-dd")

    def refresh(self) -> None:
        day = self.report_date()
        rows = self.workflow.get_block_day_rows(day)
        status = self.workflow.get_workflow_status(day)
        summary = status.get("summary") or {}
        self.status_label.setText(
            f"Сутки {day} | статус: {summary.get('status', 'нет данных')} | "
            f"готовность показаний: {status['progress']['readings_percent']:.1f}%"
        )
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (
                row["block_no"],
                f"{row['pr_volume_m3']:.3f}",
                f"{row['vr_volume_m3']:.3f}",
                f"{row['acid_tons']:.3f}",
                f"{row['checked_count'] or 0}/{row['readings_count']}",
            )
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(str(value)))

    def export_daily(self) -> None:
        default = f"daily_report_{self.report_date()}.xlsx"
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить отчёт", default, "Excel (*.xlsx)")
        if not path:
            return
        try:
            self.daily_generator.save_to_file(path, date=self.report_date())
            QMessageBox.information(self, "Готово", "Суточный отчёт сохранён")
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сформировать отчёт: {exc}")

    def export_period(self) -> None:
        start = self.start_date.date().toString("yyyy-MM-dd")
        end = self.end_date.date().toString("yyyy-MM-dd")
        default = f"summary_report_{start}_to_{end}.xlsx"
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить отчёт", default, "Excel (*.xlsx)")
        if not path:
            return
        try:
            self.summary_generator.save_to_file(path, start_date=start, end_date=end)
            QMessageBox.information(self, "Готово", "Отчёт за период сохранён")
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сформировать отчёт: {exc}")
