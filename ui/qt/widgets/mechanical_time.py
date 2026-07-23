"""Mechanical time picker with hour/minute drums and mouse-wheel control."""

from __future__ import annotations

import math
import struct
import tempfile
import wave
from pathlib import Path

from PyQt6.QtCore import QPoint, Qt, QTime, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QWheelEvent
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


_DRUM_WIDTH = 72
_COLON_WIDTH = 16
_TIME_ROW_WIDTH = _DRUM_WIDTH * 2 + _COLON_WIDTH
_POPUP_WIDTH = 240
_TICK_PATH = Path(tempfile.gettempdir()) / "uchet_poligon_mechanical_tick.wav"


def _ensure_tick_wav() -> Path:
    if _TICK_PATH.exists():
        return _TICK_PATH
    rate = 11025
    duration = 0.018
    frequency = 1400.0
    samples = int(rate * duration)
    with wave.open(str(_TICK_PATH), "w") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        for index in range(samples):
            moment = index / rate
            envelope = 1.0 - moment / duration
            sample = int(
                9000
                * math.sin(2 * math.pi * frequency * moment)
                * envelope
                * envelope
            )
            output.writeframes(struct.pack("<h", sample))
    return _TICK_PATH


def play_mechanical_tick() -> None:
    try:
        import winsound

        winsound.PlaySound(
            str(_ensure_tick_wav()), winsound.SND_ASYNC | winsound.SND_FILENAME
        )
    except Exception:
        pass


class DrumColumn(QWidget):
    """One endlessly scrolling hour or minute drum."""

    valueChanged = pyqtSignal(int)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        minimum: int = 0,
        maximum: int = 23,
        value: int = 0,
        wrap: bool = True,
        ctrl_step: int = 1,
    ) -> None:
        super().__init__(parent)
        self._minimum = minimum
        self._maximum = maximum
        self._wrap = wrap
        self._ctrl_step = max(1, int(ctrl_step))
        self._value = self._bounded(value)
        self.setFixedSize(_DRUM_WIDTH, 108)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.WheelFocus)

    def value(self) -> int:
        return self._value

    def set_value(self, value: int, *, play_sound: bool = False) -> None:
        bounded = self._bounded(value)
        if bounded == self._value:
            return
        self._value = bounded
        self.update()
        self.valueChanged.emit(self._value)
        if play_sound:
            play_mechanical_tick()

    def _bounded(self, value: int) -> int:
        if self._wrap:
            span = self._maximum - self._minimum + 1
            return (value - self._minimum) % span + self._minimum
        return max(self._minimum, min(self._maximum, value))

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            event.ignore()
            return
        steps = delta // 120
        if steps == 0:
            steps = 1 if delta > 0 else -1
        logical_steps = -int(steps)
        modifiers = QGuiApplication.keyboardModifiers()
        if modifiers & Qt.KeyboardModifier.ControlModifier and self._ctrl_step > 1:
            self._step_ctrl_quantized(logical_steps)
        else:
            self.set_value(self._value + logical_steps, play_sound=True)
        event.accept()

    def _step_ctrl_quantized(self, logical_steps: int) -> None:
        direction = 1 if logical_steps > 0 else -1
        for _ in range(abs(logical_steps)):
            remainder = self._value % self._ctrl_step
            if direction > 0:
                increment = self._ctrl_step - remainder if remainder else self._ctrl_step
                next_value = self._value + increment
            else:
                decrement = remainder if remainder else self._ctrl_step
                next_value = self._value - decrement
            self.set_value(next_value, play_sound=True)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#3A4049"))
        painter.setPen(QColor("#59616D"))
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 8, 8)

        row_height = self.height() // 3
        main_font = QFont("Segoe UI", 22, QFont.Weight.Bold)
        side_font = QFont("Segoe UI", 16, QFont.Weight.Normal)
        rows = (
            (self._value - 1, side_font, QColor("#8A919C")),
            (self._value, main_font, QColor("#F3F4F6")),
            (self._value + 1, side_font, QColor("#8A919C")),
        )
        for index, (value, font, color) in enumerate(rows):
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(
                0,
                index * row_height + row_height // 2 - 14,
                self.width(),
                28,
                Qt.AlignmentFlag.AlignCenter,
                f"{self._bounded(value):02d}",
            )

        painter.setPen(QColor("#59616D"))
        painter.drawLine(4, row_height, self.width() - 4, row_height)
        painter.drawLine(4, row_height * 2, self.width() - 4, row_height * 2)


class MechanicalTimeWidget(QWidget):
    """Two drums plus optional direct keyboard entry."""

    timeChanged = pyqtSignal()

    def __init__(self, parent: QWidget | None = None, *, initial: str = "06:00"):
        super().__init__(parent)
        hour, minute = _parse_hhmm(initial)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)
        root.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self.hour_drum = DrumColumn(minimum=0, maximum=23, value=hour)
        self.minute_drum = DrumColumn(
            minimum=0, maximum=59, value=minute, ctrl_step=5
        )
        root.addWidget(
            self._time_row(
                self.hour_drum, self._colon_label(108), self.minute_drum
            ),
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )

        self.hour_edit = self._edit(hour)
        self.minute_edit = self._edit(minute)
        root.addWidget(
            self._time_row(
                self.hour_edit, self._colon_label(32), self.minute_edit
            ),
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )

        self.hour_drum.valueChanged.connect(lambda _value: self._sync_edits())
        self.minute_drum.valueChanged.connect(lambda _value: self._sync_edits())
        self.hour_edit.editingFinished.connect(self._from_hour_edit)
        self.minute_edit.editingFinished.connect(self._from_minute_edit)

    @staticmethod
    def _edit(value: int) -> QLineEdit:
        edit = QLineEdit(f"{value:02d}")
        edit.setObjectName("MechanicalTimeEdit")
        edit.setMaxLength(2)
        edit.setFixedSize(_DRUM_WIDTH, 32)
        edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return edit

    @staticmethod
    def _colon_label(height: int) -> QLabel:
        colon = QLabel(":")
        colon.setObjectName("MechanicalTimeColon")
        colon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        colon.setFixedSize(_COLON_WIDTH, height)
        return colon

    @staticmethod
    def _time_row(left: QWidget, colon: QLabel, right: QWidget) -> QWidget:
        row_widget = QWidget()
        row_widget.setObjectName("MechanicalTimeRow")
        row_widget.setFixedWidth(_TIME_ROW_WIDTH)
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(left)
        row.addWidget(colon)
        row.addWidget(right)
        return row_widget

    def time_str(self) -> str:
        return f"{self.hour_drum.value():02d}:{self.minute_drum.value():02d}"

    def set_time_str(self, value: str) -> None:
        hour, minute = _parse_hhmm(value)
        self.hour_drum.set_value(hour)
        self.minute_drum.set_value(minute)
        self._sync_edits(emit=False)

    def _sync_edits(self, *, emit: bool = True) -> None:
        self.hour_edit.setText(f"{self.hour_drum.value():02d}")
        self.minute_edit.setText(f"{self.minute_drum.value():02d}")
        if emit:
            self.timeChanged.emit()

    def _from_hour_edit(self) -> None:
        try:
            value = int(self.hour_edit.text().strip() or "0")
        except ValueError:
            value = self.hour_drum.value()
        self.hour_drum.set_value(max(0, min(23, value)))
        self._sync_edits()

    def _from_minute_edit(self) -> None:
        try:
            value = int(self.minute_edit.text().strip() or "0")
        except ValueError:
            value = self.minute_drum.value()
        self.minute_drum.set_value(max(0, min(59, value)))
        self._sync_edits()


class MechanicalTimePopup(QDialog):
    """Frameless popup containing the mechanical time control."""

    timeChanged = pyqtSignal(str)

    def __init__(self, parent: QWidget | None, *, initial: str = "06:00"):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setObjectName("MechanicalTimePopup")
        self.setFixedWidth(_POPUP_WIDTH)
        self._cancel_clicked = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(12)
        self.picker = MechanicalTimeWidget(initial=initial)
        self.picker.timeChanged.connect(
            lambda: self.timeChanged.emit(self.picker.time_str())
        )
        layout.addWidget(self.picker, 0, Qt.AlignmentFlag.AlignHCenter)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("MechanicalTimeButton")
        cancel.clicked.connect(self._cancel)
        layout.addWidget(cancel, 0, Qt.AlignmentFlag.AlignHCenter)

    def _cancel(self) -> None:
        self._cancel_clicked = True
        self.reject()

    def was_cancel_clicked(self) -> bool:
        return self._cancel_clicked


class TimePickerField(QWidget):
    """Compact HH:mm field opening the mechanical popup on click."""

    timeChanged = pyqtSignal()

    def __init__(self, parent: QWidget | None = None, *, initial: str = "06:00"):
        super().__init__(parent)
        self._time = _normalize_hhmm(initial)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.button = QPushButton(self._time)
        self.button.setObjectName("TimePickerButton")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self._open_popup)
        layout.addWidget(self.button)

    def _open_popup(self) -> None:
        if not self.isEnabled():
            return
        previous = self._time
        popup = MechanicalTimePopup(self.window(), initial=self._time)
        popup.timeChanged.connect(self._from_popup)
        position = self.button.mapToGlobal(QPoint(0, self.button.height() + 4))
        popup.move(position)
        popup.exec()
        if popup.was_cancel_clicked() and self._time != previous:
            self.set_time_silent(previous)
            self.timeChanged.emit()

    def _from_popup(self, value: str) -> None:
        self.set_time_silent(value)
        self.timeChanged.emit()

    def time_str(self) -> str:
        return self._time

    def set_time_str(self, value: str) -> None:
        normalized = _normalize_hhmm(value)
        if normalized == self._time:
            return
        self.set_time_silent(normalized)
        self.timeChanged.emit()

    def set_time_silent(self, value: str) -> None:
        self._time = _normalize_hhmm(value)
        self.button.setText(self._time)

    def time(self) -> QTime:
        parsed = QTime.fromString(self._time, "HH:mm")
        return parsed if parsed.isValid() else QTime(6, 0)

    def setTime(self, value: QTime) -> None:
        self.set_time_str(value.toString("HH:mm"))

    def setEnabled(self, enabled: bool) -> None:
        self.button.setEnabled(enabled)
        super().setEnabled(enabled)


def _normalize_hhmm(value: str) -> str:
    text = (value or "06:00").strip()
    try:
        hour_text, minute_text = text.split(":", 1)
        hour = max(0, min(23, int(hour_text)))
        minute = max(0, min(59, int(minute_text)))
        return f"{hour:02d}:{minute:02d}"
    except (TypeError, ValueError):
        return "06:00"


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour, minute = _normalize_hhmm(value).split(":")
    return int(hour), int(minute)
