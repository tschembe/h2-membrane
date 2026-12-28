"""User-defined diagrams: a dialog asking for x, y and type, and the plot window."""
from dataclasses import replace

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QVBoxLayout, QWidget)

from model import NM3_PER_MOL, diffusivity, permeability, solubility


def with_h2(k, percent):
    """Same conditions with another H2 share; the other gases keep their ratios."""
    others = {g: v for g, v in k.feed.items() if g != "H2" and v > 0} or {"N2": 1}
    scale = (100 - percent) / sum(others.values())
    return replace(k, feed={"H2": percent, **{g: v * scale for g, v in others.items()}})


# x quantities that are swept: label -> (low, high, log axis, conditions at value)
SWEEPS = {
    "Temperature (°C)": (100, 900, False, lambda k, v: replace(k, T=v + 273.15)),
    "Feed pressure (bar)": (1, 50, False, lambda k, v: replace(k, p_feed=v * 1e5)),
    "Permeate pressure (bar)": (0.01, 10, False, lambda k, v: replace(k, p_perm=v * 1e5)),
    "Thickness (µm)": (10, 5000, True, lambda k, v: replace(k, thickness=v * 1e-6)),
    "H₂ in feed (%)": (0, 100, False, with_h2),
    "Blocked surface (%)": (0, 99, False, lambda k, v: replace(k, blocked=v / 100)),
}
# y quantities for a sweep: label -> f(conditions, area in m2)
SWEEP_Y = {
    "Steady H₂ flux (mmol/(m² s))": lambda k, a: k.steady_flux * 1e3,
    "Steady H₂ flux (Nm³/(m² h))": lambda k, a: k.steady_flux * NM3_PER_MOL * 3600,
    "H₂ output (Nm³/h)": lambda k, a: k.steady_flux * NM3_PER_MOL * 3600 * a,
    "Time lag (s)": lambda k, a: k.time_lag,
    "Diffusivity (m²/s)": lambda k, a: diffusivity(k.T),
    "Permeability (mol/(m s Pa^0.5))": lambda k, a: permeability(k.T),
    "Solubility (mol/(m³ Pa^0.5))": lambda k, a: solubility(k.T),
    "H₂ pressure in feed (bar)": lambda k, a: k.p_h2 / 1e5,
    "H₂ in iron, feed side (mol/m³)": lambda k, a: k.c_feed,
}
# y quantities from the running simulation: label -> f(history array, conditions)
TIME = "Time (s)"
TIME_Y = {
    "Flux out to permeate (mmol/(m² s))": lambda h, k: h[:, 2] * 1e3,
    "Flux into iron (mmol/(m² s))": lambda h, k: h[:, 1] * 1e3,
}
DEPTH = "Depth in iron (µm)"
DEPTH_Y = ("H₂ in iron (mol/m³)",)
TYPES = ("Line", "Points", "Line + points", "Bars")


def y_choices(x):
    return list({TIME: TIME_Y, DEPTH: DEPTH_Y}.get(x, SWEEP_Y))


def data(x, y, sim, hist, area, n):
    """Return n (or fewer) x and y values for the chosen quantities."""
    k = sim.cond
    if x == TIME:
        if not hist:
            return np.array([]), np.array([])
        h = np.array(hist)
        h = h[np.unique(np.linspace(0, len(h) - 1, n).astype(int))]
        return h[:, 0], TIME_Y[y](h, k)
    if x == DEPTH:
        i = np.unique(np.linspace(0, sim.N, n).astype(int))
        return i / sim.N * k.thickness * 1e6, sim.c[i]
    lo, hi, log, change = SWEEPS[x]
    xs = np.geomspace(lo, hi, n) if log else np.linspace(lo, hi, n)
    return xs, np.array([SWEEP_Y[y](change(k, v), area) for v in xs])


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
        self.setWindowTitle(f"{y} vs {x}")
        self.resize(680, 460)
        self.plot = pg.PlotWidget()
        self.plot.setLabel("bottom", x)
        self.plot.setLabel("left", y)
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
            if x in SWEEPS and SWEEPS[x][2]:
                self.plot.setLogMode(x=True)
                lo, hi = SWEEPS[x][:2]
                ticks = [m * 10**e for e in range(-3, 6) for m in (1, 2, 5)]
                self.plot.getAxis("bottom").setTicks(
                    [[(np.log10(v), f"{v:g}") for v in ticks if lo <= v <= hi]])
        self.refresh()

    def refresh(self):
        n = {"Line": 200, "Bars": 12}.get(self.kind, 30)
        m = self.main
        xs, ys = data(self.x, self.y, m.sim, m.hist, m.area.value(), n)
        if self.kind == "Bars":      # evenly spaced bars labelled with their x value
            pos = np.arange(len(xs))
            self.item.setOpts(x=pos, height=ys, width=0.7)
            self.plot.getAxis("bottom").setTicks(
                [[(i, f"{v:.3g}") for i, v in zip(pos, xs)]])
        else:
            self.item.setData(xs, ys)
