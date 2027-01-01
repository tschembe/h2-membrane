"""User-defined diagrams: a dialog asking for x, y and type, and the plot window."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QVBoxLayout, QWidget)

from sweeps import DEPTH, SWEEPS, TIME, data, quantities, y_choices

TYPES = ("Line", "Points", "Line + points", "Bars")


class DiagramDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New diagram")
        self.x, self.y, self.kind = QComboBox(), QComboBox(), QComboBox()
        self.x.addItems([*SWEEPS, TIME, DEPTH])
        self.kind.addItems(TYPES)
        self.x.currentTextChanged.connect(self._fill_y)
        self._fill_y(self.x.currentText())
        self.y.setMinimumWidth(280)
        form = QFormLayout(self)
        form.addRow("X axis", self.x)
        form.addRow("Y axis", self.y)
        form.addRow("Type of graph", self.kind)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Create")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _fill_y(self, x):
        old = self.y.currentText()
        self.y.clear()
        self.y.addItems(y_choices(x))
        self.y.setCurrentIndex(max(0, self.y.findText(old)))

    def choice(self):
        return self.x.currentText(), self.y.currentText(), self.kind.currentText()


class DiagramWindow(QWidget):
    """Follows the main window: other conditions stay at their current values."""

    def __init__(self, x, y, kind, main):
        super().__init__(main, Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.x, self.y, self.kind, self.main = x, y, kind, main
        self.live = x in (TIME, DEPTH)
        self.log = x in SWEEPS and SWEEPS[x][3]
        self.setWindowTitle(f"{y} vs {x}")
        self.resize(680, 460)
        self.plot = pg.PlotWidget()
        self.plot.showGrid(x=True, y=True, alpha=0.2)
        for side in ("left", "bottom"):
            self.plot.getAxis(side).enableAutoSIPrefix(False)
        QVBoxLayout(self).addWidget(self.plot)
        if kind == "Bars":
            self.item = pg.BarGraphItem(x=[], height=[], width=0.7, brush="#2f80ed")
            self.plot.addItem(self.item)
        else:
            pen = None if kind == "Points" else pg.mkPen("#2f80ed", width=2.5)
            symbol = None if kind == "Line" else "o"
            self.item = self.plot.plot(pen=pen, symbol=symbol, symbolSize=7,
                                       symbolBrush="#d9730d", symbolPen="w")
            if self.log:
                self.plot.setLogMode(x=True)
        self.apply_units()

    def apply_units(self):
        units = self.main.units
        self.x_type, self.y_type = quantities(self.x, self.y)
        self.plot.setLabel("bottom", f"{self.x} ({units.name(self.x_type)})")
        self.plot.setLabel("left", f"{self.y} ({units.name(self.y_type)})")
        if self.log and self.kind != "Bars":
            lo, hi = (units.show(self.x_type, v) for v in SWEEPS[self.x][1:3])
            ticks = [m * 10.0**e for e in range(-9, 9) for m in (1, 2, 5)]
            self.plot.getAxis("bottom").setTicks(
                [[(np.log10(v), f"{v:g}") for v in ticks
                  if lo * 0.999 <= v <= hi * 1.001]])
        self.refresh()

    def refresh(self):
        n = {"Line": 200, "Bars": 12}.get(self.kind, 30)
        m = self.main
        xs, ys = data(self.x, self.y, m.sim, m.hist, m.area.value(), n)
        xs, ys = m.units.show(self.x_type, xs), m.units.show(self.y_type, ys)
        if self.kind == "Bars":      # evenly spaced bars labelled with their x value
            pos = np.arange(len(xs))
            self.item.setOpts(x=pos, height=ys, width=0.7)
            self.plot.getAxis("bottom").setTicks(
                [[(i, f"{v:.3g}") for i, v in zip(pos, xs)]])
        else:
            self.item.setData(xs, ys)
