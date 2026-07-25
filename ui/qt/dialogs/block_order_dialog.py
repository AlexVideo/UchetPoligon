from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)


class BlockOrderDialog(QDialog):
    """Настройка ручного порядка блоков перетаскиванием строк."""

    def __init__(self, dashboard_service, parent=None):
        super().__init__(parent)
        self.service = dashboard_service
        self.setWindowTitle("Настройка порядка строк")
        self.resize(520, 720)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Перетаскивайте блоки мышью. Скрытые блоки также остаются в общем "
            "порядке и помечены отдельно."
        ))
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        for row in self.service.dashboard_order_rows():
            suffix = "  — скрыт" if row["hidden"] else ""
            item = QListWidgetItem(f"{row['block_no']}{suffix}")
            item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            self.list.addItem(item)
        layout.addWidget(self.list, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self) -> None:
        self.service.save_dashboard_order(
            [
                int(self.list.item(row).data(Qt.ItemDataRole.UserRole))
                for row in range(self.list.count())
            ]
        )
        self.accept()
