"""User-defined diagrams: a dialog asking for x, y and type, and the plot window."""
from dataclasses import replace

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QVBoxLayout, QWidget)

from units import FRACTION


def with_h2(k, percent):
    """Same conditions with another H2 share; the other gases keep their ratios."""
    others = {g: v for g, v in k.feed.items() if g != "H2" and v > 0} or {"N2": 1}
    scale = (100 - percent) / sum(others.values())
    return replace(k, feed={"H2": percent, **{g: v * scale for g, v in others.items()}})


# All values are SI; the window converts them to the chosen units.
# x quantities that are swept: name -> (unit type, low, high, log axis, conditions at value)
SWEEPS = {
    "Temperature": ("Temperature", 373.15, 1173.15, False, lambda k, v: replace(k, T=v)),
    "Feed pressure": ("Pressure", 1e5, 50e5, False, lambda k, v: replace(k, p_feed=v)),
    "Permeate pressure": ("Pressure", 1e3, 10e5, False, lambda k, v: replace(k, p_perm=v)),
    "Thickness": ("Thickness", 10e-6, 5e-3, True, lambda k, v: replace(k, thickness=v)),
    "H₂ in feed": (FRACTION, 0, 1, False, lambda k, v: with_h2(k, 100 * v)),
    "Blocked surface": (FRACTION, 0, 0.99, False, lambda k, v: replace(k, blocked=v)),
}
# y quantities for a sweep: name -> (unit type, f(conditions, area))
SWEEP_Y = {
    "Steady H₂ flux": ("H₂ flux", lambda k, a: k.steady_flux),
    "H₂ output": ("H₂ output", lambda k, a: k.steady_flux * a),
    "Time lag": ("Time", lambda k, a: k.time_lag),
    "Diffusivity": ("Diffusivity", lambda k, a: k.D),
    "Permeability": ("Permeability", lambda k, a: k.P),
    "Solubility": ("Solubility", lambda k, a: k.S),
    "H₂ pressure in feed": ("Pressure", lambda k, a: k.p_h2),
    "H₂ in membrane, feed side": ("Concentration", lambda k, a: k.c_feed),
}
# y quantities from the running simulation: name -> (unit type, history column)
TIME = "Time"
TIME_Y = {"Flux out to permeate": ("H₂ flux", 2), "Flux into membrane": ("H₂ flux", 1)}
DEPTH = "Depth in membrane"
DEPTH_Y = {"H₂ in membrane": ("Concentration", None)}
TYPES = ("Line", "Points", "Line + points", "Bars")


def _y_table(x):
    return {TIME: TIME_Y, DEPTH: DEPTH_Y}.get(x, SWEEP_Y)


def y_choices(x):
    return list(_y_table(x))


def quantities(x, y):
    """Unit types of the two axes."""
    x_type = {TIME: "Time", DEPTH: "Thickness"}.get(x) or SWEEPS[x][0]
    return x_type, _y_table(x)[y][0]


def data(x, y, sim, hist, area, n):
    """Return n (or fewer) x and y values in SI for the chosen quantities."""
    k = sim.cond
    if x == TIME:
        if not hist:
            return np.array([]), np.array([])
        h = np.array(hist)
        h = h[np.unique(np.linspace(0, len(h) - 1, n).astype(int))]
        return h[:, 0], h[:, TIME_Y[y][1]]
    if x == DEPTH:
        i = np.unique(np.linspace(0, sim.N, n).astype(int))
        return i / sim.N * k.thickness, sim.c[i]
    _, lo, hi, log, change = SWEEPS[x]
    xs = np.geomspace(lo, hi, n) if log else np.linspace(lo, hi, n)
    return xs, np.array([SWEEP_Y[y][1](change(k, v), area) for v in xs])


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
