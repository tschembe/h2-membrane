"""Settings window. One tab so far: units."""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QTabWidget, QVBoxLayout, QWidget)

from units import SYSTEMS, TABLE, Units

MIXED = "Own selection"


class SettingsDialog(QDialog):
    def __init__(self, units, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        page = QWidget()
        form = QFormLayout(page)
        self.system = QComboBox()
        self.system.addItems([*SYSTEMS, MIXED])
        self.system.activated.connect(self._system_picked)
        form.addRow("Unit system", self.system)
        self.boxes = {}
        for q, options in TABLE.items():
            box = self.boxes[q] = QComboBox()
            box.addItems(options)
            box.activated.connect(self._mark_system)
            form.addRow(q, box)
        self._show(units)

        tabs = QTabWidget()
        tabs.addTab(page, "Units")
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)
        self.setMinimumWidth(400)

    def _show(self, units):
        for q, box in self.boxes.items():
            box.setCurrentText(units.name(q))
        self._mark_system()

    def _system_picked(self, _):
        name = self.system.currentText()
        if name in SYSTEMS:
            self._show(Units(SYSTEMS[name]))

    def _mark_system(self, *_):
        self.system.setCurrentText(self.units().system() or MIXED)

    def units(self):
        return Units({q: b.currentText() for q, b in self.boxes.items()})
