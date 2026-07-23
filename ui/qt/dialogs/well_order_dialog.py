from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout,
)

from core.services.well_order import WellOrderService


class WellOrderDialog(QDialog):
    def __init__(self, db, block_id: int, context: str, well_type: str | None = None, parent=None):
        super().__init__(parent)
        self.service = WellOrderService(db)
        self.block_id = block_id
        self.context = context
        self.well_type = well_type
        self.setWindowTitle("Порядок скважин")
        self.resize(470, 650)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"{self.service.CONTEXT_LABELS[context]}\n"
            "Перетаскивайте строки мышью. Названия скважин не изменяются."
        ))
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        layout.addWidget(self.list, 1)
        reset = QPushButton("Вернуть числовой порядок по умолчанию")
        reset.clicked.connect(self._reset)
        layout.addWidget(reset)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._load()

    def _load(self):
        self.list.clear()
        for well in self.service.list_wells(self.block_id, self.context, self.well_type):
            item = QListWidgetItem(well["well_no"])
            item.setData(Qt.ItemDataRole.UserRole, well["id"])
            self.list.addItem(item)

    def _save(self):
        try:
            self.service.save(
                self.context, self.block_id,
                [int(self.list.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.list.count())],
            )
        except Exception as error:
            QMessageBox.critical(self, "Порядок скважин", str(error))
            return
        self.accept()

    def _reset(self):
        self.service.reset(self.context, self.block_id)
        self._load()


def edit_well_order(parent, db, block_id, context, well_type=None) -> bool:
    if block_id is None:
        return False
    return WellOrderDialog(db, int(block_id), context, well_type, parent).exec() == QDialog.DialogCode.Accepted
