from __future__ import annotations

import json
import math

from PyQt6.QtCore import QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QHBoxLayout, QInputDialog, QLabel,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from core.services.structure import StructureService


class MapCanvas(QWidget):
    well_selected = pyqtSignal(dict)
    annotation_finished = pyqtSignal(str, list)
    text_position_selected = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumHeight(500)
        self.features: list[dict] = []
        self.block_filter: str | None = None
        self.show_pr = True
        self.show_vr = True
        self.scale = 1.0
        self.offset = QPointF()
        self._drag_pos = None
        self._bounds = (0.0, 0.0, 1.0, 1.0)
        self._screen_wells: list[tuple[QPointF, dict]] = []
        self.annotations: list[dict] = []
        self.drawing_mode: str | None = None
        self.draft_points: list[list[float]] = []
        self.drawing_color = "#a7c7ff"

    def set_features(self, features: list[dict]):
        self.features = features
        self.fit_to_data()

    def set_annotations(self, annotations: list[dict]):
        self.annotations = annotations
        self.update()

    def visible_features(self):
        for feature in self.features:
            props = feature.get("properties", {})
            if self.block_filter and props.get("name" if props.get("entity") == "block" else "block") != self.block_filter:
                continue
            if props.get("entity") == "well":
                mode = props.get("mode")
                if mode == "PR" and not self.show_pr:
                    continue
                if mode == "VR" and not self.show_vr:
                    continue
            yield feature

    def fit_to_data(self):
        coords = []
        for feature in self.visible_features():
            geometry = feature.get("geometry", {})
            if geometry.get("type") == "Point":
                coords.append(geometry["coordinates"][:2])
            elif geometry.get("type") == "Polygon":
                coords.extend(geometry["coordinates"][0])
        if coords:
            xs, ys = zip(*coords)
            self._bounds = min(xs), min(ys), max(xs), max(ys)
        self.scale = 1.0
        self.offset = QPointF()
        self.update()

    def world_to_screen(self, x: float, y: float) -> QPointF:
        x0, y0, x1, y1 = self._bounds
        margin = 35.0
        width = max(1.0, self.width() - 2 * margin)
        height = max(1.0, self.height() - 2 * margin)
        base = min(width / max(x1 - x0, 1), height / max(y1 - y0, 1))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return QPointF(
            self.width() / 2 + (x - cx) * base * self.scale + self.offset.x(),
            self.height() / 2 - (y - cy) * base * self.scale + self.offset.y(),
        )

    def screen_to_world(self, point: QPointF) -> list[float]:
        x0, y0, x1, y1 = self._bounds
        margin = 35.0
        width = max(1.0, self.width() - 2 * margin)
        height = max(1.0, self.height() - 2 * margin)
        base = min(width / max(x1 - x0, 1), height / max(y1 - y0, 1))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        x = cx + (point.x() - self.width() / 2 - self.offset.x()) / (base * self.scale)
        y = cy - (point.y() - self.height() / 2 - self.offset.y()) / (base * self.scale)
        return [x, y]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#181a1b"))
        painter.setPen(QPen(QColor("#2c3033"), 1))
        for x in range(0, self.width(), 50):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 50):
            painter.drawLine(0, y, self.width(), y)

        block_colors: dict[str, QColor] = {}
        palette = ["#3b82f6", "#10b981", "#8b5cf6", "#f59e0b", "#ec4899", "#14b8a6"]
        polygons = [f for f in self.visible_features() if f.get("properties", {}).get("entity") == "block"]
        for index, feature in enumerate(polygons):
            props = feature["properties"]
            color = QColor(palette[index % len(palette)])
            block_colors[props["name"]] = color
            points = [self.world_to_screen(*xy[:2]) for xy in feature["geometry"]["coordinates"][0]]
            polygon = QPolygonF(points)
            fill = QColor(color); fill.setAlpha(38)
            painter.setBrush(fill)
            painter.setPen(QPen(color, 2))
            painter.drawPolygon(polygon)
            center = QPointF(sum(p.x() for p in points[:-1]) / max(len(points)-1, 1),
                             sum(p.y() for p in points[:-1]) / max(len(points)-1, 1))
            label_color = color.lighter(135)
            label_color.setAlpha(185)
            painter.setPen(label_color)
            painter.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
            painter.drawText(center + QPointF(6, -6), props["name"])

        self._draw_annotations(painter)

        self._screen_wells = []
        for feature in self.visible_features():
            props = feature.get("properties", {})
            if props.get("entity") != "well":
                continue
            point = self.world_to_screen(*feature["geometry"]["coordinates"][:2])
            self._screen_wells.append((point, props))
            if props.get("mode") == "PR":
                painter.setBrush(QColor("#38bdf8"))
                painter.setPen(QPen(QColor("#e0f2fe"), 1))
                painter.drawEllipse(point, 4.2, 4.2)
            else:
                painter.setBrush(QColor("#fb923c"))
                painter.setPen(QPen(QColor("#ffedd5"), 1))
                triangle = QPolygonF([
                    point + QPointF(0, -5), point + QPointF(-4.5, 4), point + QPointF(4.5, 4)
                ])
                painter.drawPolygon(triangle)

        painter.setPen(QColor("#d1d5db"))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(14, self.height() - 14, "ПР — голубой круг    ВР — оранжевый треугольник")

    def _draw_annotations(self, painter: QPainter):
        for annotation in self.annotations:
            geometry = annotation.get("geometry", {})
            kind = annotation.get("kind")
            coordinates = geometry.get("coordinates", [])
            color = QColor(annotation.get("color") or "#a7c7ff")
            painter.setPen(QPen(color, float(annotation.get("line_width") or 2.0)))
            if kind == "text" and coordinates:
                text_color = QColor(color); text_color.setAlpha(210)
                painter.setPen(text_color)
                painter.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
                painter.drawText(self.world_to_screen(*coordinates[0][:2]), annotation.get("text") or "")
                continue
            points = QPolygonF([self.world_to_screen(*xy[:2]) for xy in coordinates])
            if kind == "polygon" and len(points) >= 3:
                fill = QColor(color); fill.setAlpha(int(annotation.get("fill_alpha") or 0))
                painter.setBrush(fill)
                painter.drawPolygon(points)
                painter.setBrush(Qt.BrushStyle.NoBrush)
            elif kind == "polyline" and len(points) >= 2:
                painter.drawPolyline(points)

        if self.draft_points:
            color = QColor(self.drawing_color)
            painter.setPen(QPen(color, 2, Qt.PenStyle.DashLine))
            points = QPolygonF([self.world_to_screen(*xy) for xy in self.draft_points])
            if len(points) >= 2:
                painter.drawPolyline(points)
            painter.setBrush(color)
            for point in points:
                painter.drawEllipse(point, 3, 3)

    def wheelEvent(self, event):
        factor = 1.18 if event.angleDelta().y() > 0 else 1 / 1.18
        old_scale = self.scale
        self.scale = max(.2, min(30.0, old_scale * factor))
        actual_factor = self.scale / old_scale

        # Сохраняем под курсором ту же точку карты. Без этой поправки
        # масштабирование происходило относительно центра виджета.
        cursor = event.position()
        center = QPointF(self.width() / 2, self.height() / 2)
        cursor_from_map_center = cursor - center - self.offset
        self.offset = cursor - center - cursor_from_map_center * actual_factor
        self.update()
        event.accept()

    def mousePressEvent(self, event):
        if self.drawing_mode:
            if event.button() == Qt.MouseButton.RightButton:
                self.finish_drawing()
                return
            if event.button() == Qt.MouseButton.LeftButton:
                point = self.screen_to_world(event.position())
                if self.drawing_mode == "text":
                    self.text_position_selected.emit(point)
                else:
                    self.draft_points.append(point)
                    self.update()
                return
        if event.button() == Qt.MouseButton.LeftButton:
            nearest = min(self._screen_wells, key=lambda item: math.hypot(item[0].x()-event.position().x(), item[0].y()-event.position().y()), default=None)
            if nearest and math.hypot(nearest[0].x()-event.position().x(), nearest[0].y()-event.position().y()) <= 9:
                self.well_selected.emit(nearest[1])
            else:
                self._drag_pos = event.position()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None:
            delta = event.position() - self._drag_pos
            self.offset += delta
            self._drag_pos = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def mouseDoubleClickEvent(self, event):
        if self.drawing_mode in {"polyline", "polygon"}:
            # Второй щелчок уже добавлен mousePressEvent; убираем повтор точки.
            if len(self.draft_points) >= 2 and self.draft_points[-1] == self.draft_points[-2]:
                self.draft_points.pop()
            self.finish_drawing()

    def start_drawing(self, mode: str, color: str):
        self.drawing_mode = mode
        self.drawing_color = color
        self.draft_points = []
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def cancel_drawing(self):
        self.drawing_mode = None
        self.draft_points = []
        self.unsetCursor()
        self.update()

    def finish_drawing(self):
        if self.drawing_mode not in {"polyline", "polygon"}:
            return
        mode, points = self.drawing_mode, list(self.draft_points)
        minimum = 2 if mode == "polyline" else 3
        if len(points) < minimum:
            return
        self.cancel_drawing()
        self.annotation_finished.emit(mode, points)


class MapTab(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.service = StructureService(db)
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Блок:"))
        self.block_combo = QComboBox()
        self.block_combo.setMinimumWidth(180)
        toolbar.addWidget(self.block_combo)
        self.pr_check = QCheckBox("ПР")
        self.pr_check.setChecked(True)
        self.vr_check = QCheckBox("ВР")
        self.vr_check.setChecked(True)
        toolbar.addWidget(self.pr_check)
        toolbar.addWidget(self.vr_check)
        fit_button = QPushButton("Показать целиком")
        refresh_button = QPushButton("Обновить")
        toolbar.addWidget(fit_button)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch()
        self.info = QLabel("Щёлкните по скважине для просмотра данных")
        toolbar.addWidget(self.info)
        layout.addLayout(toolbar)
        drawing_toolbar = QHBoxLayout()
        drawing_toolbar.addWidget(QLabel("Добавить на карту:"))
        self.line_button = QPushButton("Полилиния")
        self.polygon_button = QPushButton("Полигон")
        self.text_button = QPushButton("Текст")
        self.color_button = QPushButton("Цвет")
        self.color_button.setFixedWidth(70)
        self.drawing_color = "#a7c7ff"
        self._show_color()
        finish_button = QPushButton("Завершить")
        cancel_button = QPushButton("Отмена")
        drawing_toolbar.addWidget(self.line_button)
        drawing_toolbar.addWidget(self.polygon_button)
        drawing_toolbar.addWidget(self.text_button)
        drawing_toolbar.addWidget(self.color_button)
        drawing_toolbar.addWidget(finish_button)
        drawing_toolbar.addWidget(cancel_button)
        drawing_toolbar.addSpacing(20)
        drawing_toolbar.addWidget(QLabel("Объекты:"))
        self.annotation_combo = QComboBox()
        self.annotation_combo.setMinimumWidth(230)
        drawing_toolbar.addWidget(self.annotation_combo)
        delete_button = QPushButton("Удалить")
        drawing_toolbar.addWidget(delete_button)
        drawing_toolbar.addStretch()
        layout.addLayout(drawing_toolbar)
        self.canvas = MapCanvas()
        layout.addWidget(self.canvas, 1)
        self.block_combo.currentIndexChanged.connect(self._filter)
        self.pr_check.toggled.connect(self._filter)
        self.vr_check.toggled.connect(self._filter)
        fit_button.clicked.connect(self.canvas.fit_to_data)
        refresh_button.clicked.connect(self.refresh)
        self.canvas.well_selected.connect(self._show_well)
        self.canvas.annotation_finished.connect(self._save_annotation)
        self.canvas.text_position_selected.connect(self._add_text)
        self.line_button.clicked.connect(lambda: self.canvas.start_drawing("polyline", self.drawing_color))
        self.polygon_button.clicked.connect(lambda: self.canvas.start_drawing("polygon", self.drawing_color))
        self.text_button.clicked.connect(lambda: self.canvas.start_drawing("text", self.drawing_color))
        self.color_button.clicked.connect(self._choose_color)
        finish_button.clicked.connect(self.canvas.finish_drawing)
        cancel_button.clicked.connect(self.canvas.cancel_drawing)
        delete_button.clicked.connect(self._delete_annotation)
        self.refresh()

    def refresh(self):
        collection = self.service.map_feature_collection()
        blocks = sorted(f["properties"]["name"] for f in collection["features"]
                        if f["properties"].get("entity") == "block")
        current = self.block_combo.currentText()
        self.block_combo.blockSignals(True)
        self.block_combo.clear()
        self.block_combo.addItem("Все блоки", None)
        for block in blocks:
            self.block_combo.addItem(block, block)
        index = self.block_combo.findText(current)
        self.block_combo.setCurrentIndex(max(0, index))
        self.block_combo.blockSignals(False)
        self.canvas.set_features(collection["features"])
        self._reload_annotations()

    def _filter(self):
        self.canvas.block_filter = self.block_combo.currentData()
        self.canvas.show_pr = self.pr_check.isChecked()
        self.canvas.show_vr = self.vr_check.isChecked()
        self.canvas.fit_to_data()

    def _show_well(self, props: dict):
        mode = "откачная ПР" if props.get("mode") == "PR" else "закачная ВР"
        self.info.setText(f"{props.get('block')} · {props.get('name')} · {mode}")

    def _show_color(self):
        self.color_button.setStyleSheet(
            f"QPushButton {{ background-color: {self.drawing_color}; color: #111; }}"
        )

    def _choose_color(self):
        color = QColorDialog.getColor(QColor(self.drawing_color), self, "Цвет объекта карты")
        if color.isValid():
            self.drawing_color = color.name()
            self._show_color()

    def _save_annotation(self, kind: str, points: list):
        try:
            self.service.add_map_annotation(kind, points, color=self.drawing_color)
            self._reload_annotations()
        except (ValueError, RuntimeError) as error:
            QMessageBox.warning(self, "Объект карты", str(error))

    def _add_text(self, point: list):
        text, accepted = QInputDialog.getText(self, "Текст на карте", "Введите текст:")
        if accepted and text.strip():
            try:
                self.service.add_map_annotation("text", [point], text=text, color=self.drawing_color)
                self._reload_annotations()
            except (ValueError, RuntimeError) as error:
                QMessageBox.warning(self, "Объект карты", str(error))
        self.canvas.cancel_drawing()

    def _reload_annotations(self):
        annotations = self.service.list_map_annotations()
        self.canvas.set_annotations(annotations)
        current_id = self.annotation_combo.currentData()
        self.annotation_combo.clear()
        names = {"polyline": "Полилиния", "polygon": "Полигон", "text": "Текст"}
        for item in annotations:
            suffix = f": {item['text']}" if item.get("text") else ""
            self.annotation_combo.addItem(f"{names.get(item['kind'], item['kind'])} #{item['id']}{suffix}", item["id"])
        index = self.annotation_combo.findData(current_id)
        if index >= 0:
            self.annotation_combo.setCurrentIndex(index)

    def _delete_annotation(self):
        annotation_id = self.annotation_combo.currentData()
        if annotation_id is None:
            return
        self.service.delete_map_annotation(int(annotation_id))
        self._reload_annotations()
