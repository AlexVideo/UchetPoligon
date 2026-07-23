from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from PyQt6.QtCore import QDate, QTime, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.db.dao import Database
from core.services.acid import AcidService
from core.services.daily_workflow import DailyWorkflowService
from core.services.regulations import RegulationService
from core.services.well_order import WellOrderService
from ui.qt.dialogs.well_order_dialog import edit_well_order
from ui.qt.widgets.mechanical_time import TimePickerField


class DailyInputTab(QWidget):
    """Оперативный ввод показаний одного блока за выбранные сутки."""

    data_changed = pyqtSignal()
    back_requested = pyqtSignal()

    VR_COLUMNS = (
        "Скважина ВР",
        "Коллектор ВР",
        "Регламент ВР, м³/ч",
        "Вчера, м³/ч",
        "Приёмистость, м³/ч",
        "Интервал, ч",
        "Объём за период, м³",
        "Комментарий",
    )
    PR_COLUMNS = (
        "Скважина ПР",
        "Регламент ПР, м³/ч",
        "Вчерашний счётчик, м³",
        "Текущий счётчик, м³",
        "Разница, м³",
        "Интервал, ч",
        "Дебит, м³/ч",
        "Комментарий",
    )
    ACID_COLUMNS = (
        "Кислотный коллектор",
        "Коллектор ВР",
        "Регламент, г/л",
        "Вчерашний счётчик, м³",
        "Текущий счётчик, м³",
        "Предв. объём, м³",
        "Плотность ССК, кг/м³",
        "Предв. расход, т",
        "Объём раствора ВР, м³",
        "Предв. кислотность, г/л",
    )

    def __init__(self, db: Database | None = None):
        super().__init__()
        self.db = db or Database()
        self.workflow = DailyWorkflowService(self.db)
        self.acid = AcidService(self.db)
        self.regulations = RegulationService(self.db)
        self.well_order = WellOrderService(self.db)
        self._vr_wells: list[dict] = []
        self._pr_wells: list[dict] = []
        self._collectors: list[dict] = []
        self._loading = False
        self._approved = False
        self._dirty = False
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(600)
        self._autosave_timer.timeout.connect(self._autosave)
        self._build_ui()
        self.load_blocks()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        heading = QHBoxLayout()
        back = QPushButton("← На главную")
        back.clicked.connect(self._go_back)
        heading.addWidget(back)
        title = QLabel("Оперативный ввод по блоку")
        title.setStyleSheet("font-size: 20px; font-weight: 650;")
        heading.addWidget(title)
        heading.addStretch()
        root.addLayout(heading)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Дата суток:"))
        self.day_edit = QDateEdit()
        self.day_edit.setCalendarPopup(True)
        self.day_edit.setDisplayFormat("dd.MM.yyyy")
        today = date.today()
        self.day_edit.setDate(QDate(today.year, today.month, today.day))
        self.day_edit.dateChanged.connect(self.refresh)
        controls.addWidget(self.day_edit)

        today_button = QPushButton("Сегодня")
        today_button.clicked.connect(self.select_today)
        controls.addWidget(today_button)
        yesterday_button = QPushButton("Вчера")
        yesterday_button.clicked.connect(self.select_yesterday)
        controls.addWidget(yesterday_button)

        controls.addWidget(QLabel("Время съёма:"))
        self.reading_time_edit = TimePickerField(initial="21:00")
        self.reading_time_edit.timeChanged.connect(self._time_changed)
        controls.addWidget(self.reading_time_edit)
        self.previous_time_label = QLabel("Предыдущий съём: —")
        self.previous_time_label.setStyleSheet("color: #BFC7D5;")
        controls.addWidget(self.previous_time_label)

        controls.addWidget(QLabel("Блок:"))
        self.block_combo = QComboBox()
        self.block_combo.currentIndexChanged.connect(self._block_selection_changed)
        controls.addWidget(self.block_combo, 1)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        controls.addWidget(refresh_button)
        order_button = QPushButton("Порядок скважин")
        order_button.clicked.connect(self._edit_well_order)
        controls.addWidget(order_button)
        root.addLayout(controls)

        self.status_label = QLabel()
        self.status_label.setStyleSheet(
            "padding: 8px; background: #252526; border: 1px solid #454545;"
        )
        root.addWidget(self.status_label)

        self.input_tabs = QTabWidget()
        self.vr_table = self._table(self.VR_COLUMNS)
        self.pr_table = self._table(self.PR_COLUMNS)
        self.acid_table = self._table(self.ACID_COLUMNS)
        self.vr_table.itemChanged.connect(self._vr_changed)
        self.pr_table.itemChanged.connect(self._pr_changed)
        self.acid_table.itemChanged.connect(self._acid_changed)

        vr_page = QWidget()
        vr_layout = QVBoxLayout(vr_page)
        self.vr_summary = QLabel()
        self.vr_summary.setStyleSheet("font-weight: 650; padding: 6px;")
        vr_layout.addWidget(self.vr_summary)
        vr_layout.addWidget(self.vr_table)

        pr_page = QWidget()
        pr_layout = QVBoxLayout(pr_page)
        self.pr_summary = QLabel()
        self.pr_summary.setStyleSheet("font-weight: 650; padding: 6px;")
        pr_layout.addWidget(self.pr_summary)
        pr_layout.addWidget(self.pr_table)

        acid_page = QWidget()
        acid_layout = QVBoxLayout(acid_page)
        self.acid_summary = QLabel()
        self.acid_summary.setStyleSheet("font-weight: 650; padding: 6px;")
        acid_layout.addWidget(self.acid_summary)
        acid_layout.addWidget(self.acid_table)

        self.input_tabs.addTab(vr_page, "ВР — приёмистость")
        self.input_tabs.addTab(pr_page, "ПР — счётчики")
        self.input_tabs.addTab(acid_page, "Кислотные коллекторы")
        root.addWidget(self.input_tabs, 1)


    @staticmethod
    def _table(columns: tuple[str, ...]) -> QTableWidget:
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(115)
        for column in range(len(columns)):
            table.setColumnWidth(column, 175)
        return table

    def selected_date(self) -> str:
        return self.day_edit.date().toString("yyyy-MM-dd")

    def selected_block_id(self) -> int | None:
        value = self.block_combo.currentData()
        return int(value) if value is not None else None

    def _block_selection_changed(self) -> None:
        if self._dirty and not self._approved:
            self.save_draft(notify=False, refresh_after=False)
        self.refresh()

    def select_today(self) -> None:
        value = date.today()
        self.day_edit.setDate(QDate(value.year, value.month, value.day))

    def select_yesterday(self) -> None:
        value = date.today() - timedelta(days=1)
        self.day_edit.setDate(QDate(value.year, value.month, value.day))

    def set_context(self, block_id: int, day: str) -> None:
        parsed = date.fromisoformat(day)
        self.day_edit.setDate(QDate(parsed.year, parsed.month, parsed.day))
        index = self.block_combo.findData(block_id)
        if index >= 0:
            self.block_combo.setCurrentIndex(index)
        self.refresh()

    def load_blocks(self) -> None:
        current = self.block_combo.currentData()
        self.block_combo.blockSignals(True)
        self.block_combo.clear()
        with self.db.connect() as con:
            blocks = list(
                con.execute(
                    "SELECT id, block_no FROM blocks WHERE COALESCE(status,'active')='active' "
                    "ORDER BY dashboard_order, block_no"
                )
            )
        for block in blocks:
            self.block_combo.addItem(block["block_no"], block["id"])
        if current is not None:
            index = self.block_combo.findData(current)
            if index >= 0:
                self.block_combo.setCurrentIndex(index)
        self.block_combo.blockSignals(False)
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        block_id = self.selected_block_id()
        if block_id is None:
            for table in (self.vr_table, self.pr_table, self.acid_table):
                table.setRowCount(0)
            self.status_label.setText("Нет активных блоков")
            return

        self._loading = True
        try:
            day = self.selected_date()
            summary = self.workflow.get_daily_summary(day)
            self._approved = bool(summary and summary.status == "approved")
            self._load_rows(block_id, day)
            self._set_time_from_data()
            self._fill_vr_table()
            self._fill_pr_table()
            self._fill_acid_table()
            self._loading = False
            self._recalculate_all()
            workflow = self.workflow.get_workflow_status(day)
            status = (workflow.get("summary") or {}).get("status", "draft")
            suffix = " — только просмотр" if self._approved else ""
            self.status_label.setText(
                f"Статус суток: {status}{suffix}  |  "
                "Изменения сохраняются автоматически  |  "
                "ВР: ввод средней приёмистости; ПР и кислота: ввод текущих счётчиков"
            )
            self.reading_time_edit.setEnabled(not self._approved)
        finally:
            self._loading = False

    def _load_rows(self, block_id: int, day: str) -> None:
        self.regulations.ensure_day(day, block_id)
        with self.db.connect() as con:
            wells = [
                dict(row)
                for row in con.execute(
                    """
                    SELECT w.id AS well_id, w.well_no,
                           COALESCE(NULLIF(w.current_mode,''),w.type) AS mode,
                           c.vr_pipeline_id, vp.name AS vr_pipeline_name,
                           dwr.target_m3h AS regulation_target_m3h,
                           dr.id AS reading_id, dr.reading_time,
                           dr.reading_time_prev, dr.pr_counter_prev_eff,
                           dr.pr_counter_curr, dr.daily_pr_debit_m3h,
                           dr.daily_vr_injectivity_m3h, dr.comment
                    FROM wells w
                    LEFT JOIN well_pipeline_connections c
                      ON c.well_id=w.id AND c.disconnection_date IS NULL
                    LEFT JOIN vr_pipelines vp ON vp.id=c.vr_pipeline_id
                    LEFT JOIN daily_well_regulations dwr
                      ON dwr.well_id=w.id AND dwr.date=?
                    LEFT JOIN daily_readings dr ON dr.well_id=w.id AND dr.date=?
                    WHERE w.block_id=? AND w.status='active'
                    ORDER BY w.well_no
                    """,
                    (day, day, block_id),
                )
            ]
            for well in wells:
                previous = con.execute(
                    """
                    SELECT date, reading_time, pr_counter_curr,
                           daily_vr_injectivity_m3h
                    FROM daily_readings
                    WHERE well_id=? AND date<?
                    ORDER BY date DESC, id DESC LIMIT 1
                    """,
                    (well["well_id"], day),
                ).fetchone()
                well["previous_date"] = previous["date"] if previous else None
                well["previous_time"] = (
                    well["reading_time_prev"]
                    if well["reading_id"] and well["reading_time_prev"]
                    else (previous["reading_time"] if previous else None)
                )
                well["previous_counter"] = (
                    well["pr_counter_prev_eff"]
                    if well["reading_id"] and well["pr_counter_prev_eff"] is not None
                    else (previous["pr_counter_curr"] if previous else 0.0)
                )
                well["previous_vr_rate"] = (
                    previous["daily_vr_injectivity_m3h"] if previous else None
                )

            self._vr_wells = self.well_order.sort_rows(
                [row for row in wells if row["mode"] == "VR"], "input_vr", block_id
            )
            self._pr_wells = self.well_order.sort_rows(
                [row for row in wells if row["mode"] == "PR"], "input_pr", block_id
            )
            self._collectors = [
                dict(row)
                for row in con.execute(
                    """
                    SELECT ap.id AS acid_pipeline_id, ap.name,
                           b.acid_warehouse_id AS warehouse_id,
                           ap.vr_pipeline_id, vp.name AS vr_pipeline_name,
                           COALESCE(dcr.target_gpl, ap.regulation_acidity_gpl)
                             AS regulation_acidity_gpl,
                           apr.id AS reading_id, apr.counter_prev_eff,
                           apr.counter_curr, apr.reading_time,
                           apr.reading_time_prev
                    FROM acid_pipelines ap
                    JOIN blocks b ON b.id=ap.block_id
                    JOIN vr_pipelines vp ON vp.id=ap.vr_pipeline_id
                    LEFT JOIN daily_collector_regulations dcr
                      ON dcr.acid_pipeline_id=ap.id AND dcr.date=?
                    LEFT JOIN acid_pipeline_readings apr
                      ON apr.acid_pipeline_id=ap.id AND apr.date=?
                    WHERE ap.block_id=? AND ap.is_active=1
                    ORDER BY ap.pipeline_no
                    """,
                    (day, day, block_id),
                )
            ]
            effective_densities = self.acid.warehouse_effective_densities(day)
            for collector in self._collectors:
                collector["acid_density_kg_m3"] = effective_densities.get(
                    collector["warehouse_id"], 1820.0
                )
                previous = con.execute(
                    """
                    SELECT date, reading_time, counter_curr
                    FROM acid_pipeline_readings
                    WHERE acid_pipeline_id=? AND date<?
                    ORDER BY date DESC, id DESC LIMIT 1
                    """,
                    (collector["acid_pipeline_id"], day),
                ).fetchone()
                collector["previous_date"] = previous["date"] if previous else None
                collector["previous_time"] = (
                    collector["reading_time_prev"]
                    if collector["reading_id"] and collector["reading_time_prev"]
                    else (previous["reading_time"] if previous else None)
                )
                collector["previous_counter"] = (
                    collector["counter_prev_eff"]
                    if collector["reading_id"] and collector["counter_prev_eff"] is not None
                    else (previous["counter_curr"] if previous else 0.0)
                )

    def _edit_well_order(self) -> None:
        block_id = self.selected_block_id()
        tab_index = self.input_tabs.currentIndex()
        if tab_index == 0:
            context, well_type = "input_vr", "VR"
        elif tab_index == 1:
            context, well_type = "input_pr", "PR"
        else:
            QMessageBox.information(
                self, "Порядок скважин",
                "Для кислотных коллекторов порядок задаётся их номерами.",
            )
            return
        if edit_well_order(self, self.db, block_id, context, well_type):
            self.refresh()

    def _set_time_from_data(self) -> None:
        rows = [*self._vr_wells, *self._pr_wells]
        current_time = next((row["reading_time"] for row in rows if row["reading_time"]), None)
        self.reading_time_edit.blockSignals(True)
        if current_time:
            parsed = QTime.fromString(current_time, "HH:mm")
            if parsed.isValid():
                self.reading_time_edit.setTime(parsed)
        else:
            self.reading_time_edit.setTime(QTime(21, 0))
        self.reading_time_edit.blockSignals(False)
        previous = next(
            (
                (row["previous_date"], row["previous_time"])
                for row in rows
                if row.get("previous_date") and row.get("previous_time")
            ),
            None,
        )
        if previous:
            self.previous_time_label.setText(
                f"Предыдущий съём: {previous[0]} {previous[1]}"
            )
        else:
            self.previous_time_label.setText("Предыдущий съём: нет, интервал принят 24 ч")

    def _fill_vr_table(self) -> None:
        self.vr_table.blockSignals(True)
        self.vr_table.setRowCount(len(self._vr_wells))
        for row_index, well in enumerate(self._vr_wells):
            values = (
                well["well_no"],
                well["vr_pipeline_name"] or "—",
                f"{float(well['regulation_target_m3h']):.1f}",
                well["previous_vr_rate"],
                well["daily_vr_injectivity_m3h"] if well["reading_id"] else None,
                None,
                None,
                well["comment"] or "",
            )
            for column, value in enumerate(values):
                self._put(self.vr_table, row_index, column, value, column in (4, 7))
        self.vr_table.blockSignals(False)

    def _fill_pr_table(self) -> None:
        self.pr_table.blockSignals(True)
        self.pr_table.setRowCount(len(self._pr_wells))
        for row_index, well in enumerate(self._pr_wells):
            values = (
                well["well_no"],
                f"{float(well['regulation_target_m3h']):.1f}",
                well["previous_counter"],
                well["pr_counter_curr"] if well["reading_id"] else None,
                None,
                None,
                None,
                well["comment"] or "",
            )
            for column, value in enumerate(values):
                self._put(self.pr_table, row_index, column, value, column in (3, 7))
        self.pr_table.blockSignals(False)

    def _fill_acid_table(self) -> None:
        self.acid_table.blockSignals(True)
        self.acid_table.setRowCount(len(self._collectors))
        for row_index, collector in enumerate(self._collectors):
            values = (
                collector["name"],
                collector["vr_pipeline_name"],
                f"{float(collector['regulation_acidity_gpl']):.1f}",
                collector["previous_counter"],
                collector["counter_curr"] if collector["reading_id"] else None,
                None,
                f"{float(collector['acid_density_kg_m3']):.1f}",
                None,
                None,
                None,
            )
            for column, value in enumerate(values):
                self._put(self.acid_table, row_index, column, value, column == 4)
        self.acid_table.blockSignals(False)

    def _put(
        self,
        table: QTableWidget,
        row: int,
        column: int,
        value,
        editable: bool,
    ) -> None:
        if isinstance(value, float):
            text = f"{value:.3f}"
        else:
            text = "" if value is None else str(value)
        item = QTableWidgetItem(text)
        if not editable or self._approved:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            item.setBackground(QColor("#303035"))
        table.setItem(row, column, item)

    @staticmethod
    def _optional_number(table: QTableWidget, row: int, column: int) -> float | None:
        item = table.item(row, column)
        text = item.text().strip().replace(",", ".") if item else ""
        return float(text) if text else None

    def _current_time(self) -> str:
        return self.reading_time_edit.time().toString("HH:mm")

    def _interval(self, previous_date: str | None, previous_time: str | None) -> float:
        if not previous_date or not previous_time:
            return 24.0
        try:
            previous = datetime.combine(
                date.fromisoformat(previous_date), time.fromisoformat(previous_time)
            )
            current = datetime.combine(
                date.fromisoformat(self.selected_date()),
                time.fromisoformat(self._current_time()),
            )
            hours = (current - previous).total_seconds() / 3600.0
            return hours if hours > 0 else 0.0
        except ValueError:
            return 24.0

    def _set_calc(self, table: QTableWidget, row: int, column: int, value: float | None) -> None:
        item = table.item(row, column)
        if item:
            item.setText("" if value is None else f"{value:.3f}")

    def _vr_changed(self, _item: QTableWidgetItem) -> None:
        if not self._loading:
            self._recalculate_all()
            self._mark_dirty()

    def _pr_changed(self, _item: QTableWidgetItem) -> None:
        if not self._loading:
            self._recalculate_all()
            self._mark_dirty()

    def _acid_changed(self, _item: QTableWidgetItem) -> None:
        if not self._loading:
            self._recalculate_all()
            self._mark_dirty()

    def _time_changed(self, _value=None) -> None:
        if not self._loading:
            self._recalculate_all()
            self._mark_dirty()

    def _mark_dirty(self) -> None:
        if self._loading or self._approved:
            return
        self._dirty = True
        self._autosave_timer.start()

    def _autosave(self) -> None:
        if not self._dirty or self._approved:
            return
        if self.save_draft(notify=False, refresh_after=False):
            self.status_label.setText(
                f"Автосохранено в {datetime.now():%H:%M:%S}  |  "
                "Сводка на главной странице пересчитана"
            )

    def _go_back(self) -> None:
        self._autosave_timer.stop()
        if self._dirty and not self.save_draft(notify=False, refresh_after=False):
            return
        self.back_requested.emit()

    def _recalculate_all(self) -> None:
        if self._loading:
            return
        self._loading = True
        try:
            vr_rates: dict[int, float] = {}
            vr_volumes: dict[int, float] = defaultdict(float)
            self.vr_table.blockSignals(True)
            for row, well in enumerate(self._vr_wells):
                interval = self._interval(well["previous_date"], well["previous_time"])
                rate = self._optional_number(self.vr_table, row, 4)
                volume = rate * interval if rate is not None and interval > 0 else None
                self._set_calc(self.vr_table, row, 5, interval)
                self._set_calc(self.vr_table, row, 6, volume)
                if rate is not None:
                    vr_rates[well["vr_pipeline_id"]] = (
                        vr_rates.get(well["vr_pipeline_id"], 0.0) + rate
                    )
                if volume is not None:
                    vr_volumes[well["vr_pipeline_id"]] += volume
            self.vr_table.blockSignals(False)

            total_debit = 0.0
            self.pr_table.blockSignals(True)
            for row, well in enumerate(self._pr_wells):
                interval = self._interval(well["previous_date"], well["previous_time"])
                previous = float(well["previous_counter"] or 0.0)
                current = self._optional_number(self.pr_table, row, 3)
                difference = max(current - previous, 0.0) if current is not None else None
                debit = difference / interval if difference is not None and interval > 0 else None
                self._set_calc(self.pr_table, row, 4, difference)
                self._set_calc(self.pr_table, row, 5, interval)
                self._set_calc(self.pr_table, row, 6, debit)
                total_debit += debit or 0.0
            self.pr_table.blockSignals(False)

            total_acid_t = 0.0
            self.acid_table.blockSignals(True)
            for row, collector in enumerate(self._collectors):
                previous = float(collector["previous_counter"] or 0.0)
                current = self._optional_number(self.acid_table, row, 4)
                difference = max(current - previous, 0.0) if current is not None else None
                solution = vr_volumes.get(collector["vr_pipeline_id"], 0.0)
                density_kg_m3 = float(collector["acid_density_kg_m3"] or 1820.0)
                preliminary_t = (
                    difference * density_kg_m3 / 1000.0
                    if difference is not None else None
                )
                acidity = (
                    preliminary_t * 1000.0 / solution
                    if preliminary_t is not None and solution > 0
                    else None
                )
                self._set_calc(self.acid_table, row, 5, difference)
                self._set_calc(self.acid_table, row, 7, preliminary_t)
                self._set_calc(self.acid_table, row, 8, solution if solution else None)
                self._set_calc(self.acid_table, row, 9, acidity)
                total_acid_t += preliminary_t or 0.0
            self.acid_table.blockSignals(False)

            collector_parts = []
            for collector in self._collectors:
                collector_parts.append(
                    f"{collector['vr_pipeline_name']}: "
                    f"{vr_rates.get(collector['vr_pipeline_id'], 0.0):.3f} м³/ч"
                )
            self.vr_summary.setText(
                "Приёмистость блока: "
                f"{sum(vr_rates.values()):.3f} м³/ч  |  " + "  |  ".join(collector_parts)
            )
            self.pr_summary.setText(f"Дебит блока: {total_debit:.3f} м³/ч")
            self.acid_summary.setText(
                f"Предварительный расход кислоты по счётчикам: {total_acid_t:.3f} т"
            )
        except ValueError:
            self.status_label.setText("Проверьте числовые значения: допустимы цифры и десятичная запятая")
        finally:
            self._loading = False

    def _validate_input(self) -> list[str]:
        errors: list[str] = []
        for row, well in enumerate(self._vr_wells):
            rate = self._optional_number(self.vr_table, row, 4)
            if rate is None or rate < 0:
                errors.append(f"{well['well_no']}: не заполнена приёмистость")
        for row, well in enumerate(self._pr_wells):
            current = self._optional_number(self.pr_table, row, 3)
            previous = float(well["previous_counter"] or 0.0)
            if current is None:
                errors.append(f"{well['well_no']}: не заполнен текущий счётчик")
            elif current < previous:
                errors.append(f"{well['well_no']}: счётчик меньше вчерашнего")
        for row, collector in enumerate(self._collectors):
            current = self._optional_number(self.acid_table, row, 4)
            previous = float(collector["previous_counter"] or 0.0)
            if current is None:
                errors.append(f"{collector['name']}: не заполнен текущий счётчик кислоты")
            elif current < previous:
                errors.append(f"{collector['name']}: счётчик меньше вчерашнего")
        return errors

    def save_draft(self, notify: bool = True, refresh_after: bool = True) -> bool:
        block_id = self.selected_block_id()
        if block_id is None or self._approved:
            return False
        day = self.selected_date()
        reading_time = self._current_time()
        try:
            self.workflow.create_daily_summary(day)
            for row, well in enumerate(self._vr_wells):
                interval = self._interval(well["previous_date"], well["previous_time"])
                rate = self._optional_number(self.vr_table, row, 4)
                volume = rate * interval if rate is not None else None
                self.db.upsert_daily_reading(
                    {
                        "date": day,
                        "block_id": block_id,
                        "well_id": well["well_id"],
                        "reading_time": reading_time,
                        "reading_time_prev": well["previous_time"],
                        "pr_counter_prev_eff": 0.0,
                        "pr_counter_curr": 0.0,
                        "pr_hours": 0.0,
                        "pr_downtime_h": 0.0,
                        "vr_volume_m3": volume,
                        "vr_hours": min(interval, 24.0),
                        "vr_downtime_h": 0.0,
                        "daily_pr_debit_m3h": None,
                        "daily_vr_injectivity_m3h": rate,
                        "rvr_type_id": None,
                        "comment": self.vr_table.item(row, 7).text(),
                        "status": "draft",
                        "created_by": "dispatcher",
                    }
                )
            for row, well in enumerate(self._pr_wells):
                interval = self._interval(well["previous_date"], well["previous_time"])
                previous = float(well["previous_counter"] or 0.0)
                current = self._optional_number(self.pr_table, row, 3)
                debit = (
                    max(current - previous, 0.0) / interval
                    if current is not None and interval > 0
                    else None
                )
                self.db.upsert_daily_reading(
                    {
                        "date": day,
                        "block_id": block_id,
                        "well_id": well["well_id"],
                        "reading_time": reading_time,
                        "reading_time_prev": well["previous_time"],
                        "pr_counter_prev_eff": previous,
                        "pr_counter_curr": current,
                        "pr_hours": min(interval, 24.0),
                        "pr_downtime_h": 0.0,
                        "vr_volume_m3": 0.0,
                        "vr_hours": 0.0,
                        "vr_downtime_h": 0.0,
                        "daily_pr_debit_m3h": debit,
                        "daily_vr_injectivity_m3h": None,
                        "rvr_type_id": None,
                        "comment": self.pr_table.item(row, 7).text(),
                        "status": "draft",
                        "created_by": "dispatcher",
                    }
                )

            with self.db.connect() as con:
                for row, collector in enumerate(self._collectors):
                    previous = float(collector["previous_counter"] or 0.0)
                    current = self._optional_number(self.acid_table, row, 4)
                    volume = max(current - previous, 0.0) if current is not None else None
                    interval = self._interval(
                        collector["previous_date"], collector["previous_time"]
                    )
                    con.execute(
                        """
                        INSERT INTO acid_pipeline_readings(
                            date, acid_pipeline_id, counter_prev_eff, counter_curr,
                            volume_m3, hours, downtime_h, note, reading_time,
                            reading_time_prev, density_t_per_m3
                        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                        ON CONFLICT(date, acid_pipeline_id) DO UPDATE SET
                            counter_prev_eff=excluded.counter_prev_eff,
                            counter_curr=excluded.counter_curr,
                            volume_m3=excluded.volume_m3,
                            hours=excluded.hours,
                            downtime_h=0,
                            note=excluded.note,
                            reading_time=excluded.reading_time,
                            reading_time_prev=excluded.reading_time_prev,
                            density_t_per_m3=excluded.density_t_per_m3
                        """,
                        (
                            day,
                            collector["acid_pipeline_id"],
                            previous,
                            current,
                            volume,
                            min(interval, 24.0),
                            "Введено диспетчером",
                            reading_time,
                            collector["previous_time"],
                            float(collector["acid_density_kg_m3"] or 1820.0) / 1000.0,
                        ),
                    )
            self.acid.recalculate_and_store(day)
            self.workflow.update_daily_summary_calculations(day)
            self._dirty = False
            self._autosave_timer.stop()
            self.data_changed.emit()
            if refresh_after:
                self.refresh()
            if notify:
                QMessageBox.information(self, "Сохранено", "Черновик блока сохранён")
            return True
        except (ValueError, TypeError) as exc:
            if notify:
                QMessageBox.warning(self, "Проверьте ввод", str(exc))
            else:
                self.status_label.setText(f"Автосохранение: проверьте ввод — {exc}")
            return False
        except Exception as exc:
            if notify:
                QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить данные: {exc}")
            else:
                self.status_label.setText(f"Ошибка автосохранения: {exc}")
            return False

    def validate_block(self) -> None:
        try:
            errors = self._validate_input()
        except ValueError as exc:
            QMessageBox.warning(self, "Проверьте ввод", str(exc))
            return
        if errors:
            QMessageBox.warning(self, "Не всё заполнено", "\n".join(errors[:20]))
            return
        if not self.save_draft(notify=False):
            return
        result = self.workflow.validate_block_readings(
            self.selected_date(), self.selected_block_id(), "dispatcher"
        )
        if result["is_valid"]:
            QMessageBox.information(self, "Проверка", "Данные блока проверены")
            self.refresh()
        else:
            QMessageBox.warning(self, "Ошибки", "\n".join(result["errors"]))

    def close_day(self) -> None:
        ok = self.workflow.approve_daily_summary(
            self.selected_date(), "technologist", "Закрыто из рабочего места"
        )
        if ok:
            QMessageBox.information(self, "Сутки закрыты", "Данные отправлены в архив")
            self.data_changed.emit()
            self.refresh()
        else:
            QMessageBox.warning(
                self,
                "Нельзя закрыть сутки",
                "Сначала проверьте все блоки и выполните сверку складов кислоты.",
            )
