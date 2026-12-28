"""Desktop GUI for the iron H2 membrane model.  Run: .venv/bin/python app.py"""
import csv
import math
import random
import sys

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton,
    QScrollArea, QSlider, QVBoxLayout, QWidget)

from diagram import DiagramDialog, DiagramWindow
from model import (GASES, NM3_PER_MOL, Conditions, Membrane, diffusivity,
                   permeability, warnings)

COLORS = {"H2": "#2f80ed", "N2": "#8a8f98", "CO2": "#c0563b", "CO": "#e39a2d",
          "CH4": "#3b9c6b", "H2O": "#38b6c9", "H2S": "#b59b00"}
LABELS = {"H2": "H₂", "N2": "N₂", "CO2": "CO₂", "CO": "CO", "CH4": "CH₄",
          "H2O": "H₂O", "H2S": "H₂S"}
FPS = 30
SECONDS_PER_LAG = 4   # screen seconds for one diffusion time lag at speed 1x


def fmt_time(s):
    if s < 1:
        return f"{s * 1e3:.3g} ms"
    if s < 120:
        return f"{s:.3g} s"
    return f"{s / 60:.3g} min" if s < 7200 else f"{s / 3600:.3g} h"


class Slider(QWidget):
    """Slider and number box kept in step; optionally logarithmic."""

    def __init__(self, lo, hi, value, decimals, suffix, on_change, log=False):
        super().__init__()
        self.lo, self.hi, self.log = lo, hi, log
        self.box = QDoubleSpinBox(minimum=lo, maximum=hi, decimals=decimals,
                                  suffix=suffix, keyboardTracking=False)
        self.box.setSingleStep(10**-decimals * (10 if hi > 50 else 1))
        self.bar = QSlider(Qt.Horizontal, minimum=0, maximum=1000)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.bar, 1)
        row.addWidget(self.box)
        self.bar.valueChanged.connect(self._from_bar)
        self.box.valueChanged.connect(self._from_box)
        self.box.setValue(value)
        self._from_box(value)
        self.box.valueChanged.connect(lambda _: on_change())

    def value(self):
        return self.box.value()

    def _from_bar(self, i):
        f = i / 1000
        self.box.setValue(self.lo * (self.hi / self.lo) ** f if self.log
                          else self.lo + f * (self.hi - self.lo))

    def _from_box(self, v):
        f = (math.log(v / self.lo) / math.log(self.hi / self.lo) if self.log
             else (v - self.lo) / (self.hi - self.lo))
        self.bar.blockSignals(True)
        self.bar.setValue(round(f * 1000))
        self.bar.blockSignals(False)


class MembraneView(QWidget):
    """Illustrative animation; positions are fractions of the widget size."""
    X0, X1 = 0.40, 0.62    # faces of the iron slab
    N_FEED = 70

    def __init__(self, sim):
        super().__init__()
        self.sim = sim
        self.setMinimumHeight(270)
        self.reset()

    def reset(self):
        self.feed, self.atoms, self.perm = [], [], []
        self.pending, self.arrived = 0.0, []
        self.sync_feed()

    def _molecule(self, gas, x=None, y=None, vx=None):
        return [gas, random.uniform(0.02, self.X0 - 0.03) if x is None else x,
                random.uniform(0.14, 0.92) if y is None else y,
                random.choice((-1, 1)) * random.uniform(0.04, 0.12) if vx is None else vx,
                random.uniform(-0.12, 0.12)]

    def sync_feed(self):
        k = self.sim.cond
        for gas in GASES:
            f = k.fraction(gas)
            want = max(1, round(f * self.N_FEED)) if f > 0 else 0
            have = [m for m in self.feed if m[0] == gas]
            for m in have[want:]:
                self.feed.remove(m)
            for _ in range(want - len(have)):
                self.feed.append(self._molecule(gas))

    def advance(self, dt, speed):
        for m in self.feed + self.perm:
            m[1] += m[3] * dt
            m[2] += m[4] * dt
            if not 0.14 < m[2] < 0.92:
                m[2] = min(max(m[2], 0.14), 0.92)
                m[4] = -m[4]
        for m in self.feed:
            if not 0.02 < m[1] < self.X0 - 0.02:
                m[1] = min(max(m[1], 0.02), self.X0 - 0.02)
                m[3] = -m[3]
        self.perm = [m for m in self.perm if m[1] < 1.02]

        steady = self.sim.cond.steady_flux
        if steady > 0:
            ratio = min(max(self.sim.flux_in / steady, 0), 3)
            self.pending += 3.0 * ratio * speed * dt
        while self.pending >= 1:
            self.pending -= 1
            h2 = [m for m in self.feed if m[0] == "H2"]
            if not h2 or len(self.atoms) > 200:
                continue
            hit = max(h2, key=lambda m: m[1])        # the H2 closest to the iron
            self.atoms += [[self.X0, hit[2] - 0.012], [self.X0, hit[2] + 0.012]]
            self.feed.remove(hit)
            self.feed.append(self._molecule("H2", x=0.02, vx=0.1))

        drift = (self.X1 - self.X0) / SECONDS_PER_LAG * speed
        jitter = 0.03 * math.sqrt(speed * dt)
        inside = []
        for x, y in self.atoms:
            x = max(self.X0, x + drift * dt + random.gauss(0, jitter))
            y = min(max(y + random.gauss(0, jitter), 0.14), 0.92)
            if x >= self.X1:
                self.arrived.append(y)
            else:
                inside.append([x, y])
        self.atoms = inside
        while len(self.arrived) >= 2:                # two H atoms recombine
            y = (self.arrived.pop() + self.arrived.pop()) / 2
            self.perm.append(self._molecule("H2", self.X1 + 0.02, y,
                                            random.uniform(0.06, 0.12)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#ffffff"))
        x0, x1 = self.X0 * w, self.X1 * w
        slab = QRectF(x0, 0.11 * h, x1 - x0, 0.84 * h)

        c = self.sim.c
        top = max(c.max(), 1e-12)
        g = QLinearGradient(x0, 0, x1, 0)
        for i in range(0, len(c), 5):
            f = float(c[i] / top)
            g.setColorAt(i / (len(c) - 1), QColor(
                int(214 - 150 * f), int(218 - 90 * f), int(224 + 6 * f)))
        p.fillRect(slab, g)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(60, 66, 76, 70))
        step = 20
        for j in range(int(slab.height() // step)):
            for i in range(int(slab.width() // step)):
                p.drawEllipse(QPointF(x0 + (i + .5) * step + (j % 2) * step / 2 - step / 4,
                                      slab.top() + (j + .5) * step), 4.5, 4.5)

        for gas, x, y, *_ in self.feed + self.perm:
            self._draw(p, gas, x * w, y * h)
        p.setPen(QPen(QColor("white"), 1))
        p.setBrush(QColor("#123f86"))
        for x, y in self.atoms:
            p.drawEllipse(QPointF(x * w, y * h), 3.6, 3.6)

        p.setPen(QColor("#222831"))
        p.setFont(QFont(self.font().family(), 10, QFont.Bold))
        k = self.sim.cond
        for a, b, text in (
                (0, self.X0, f"Feed gas, {k.p_feed / 1e5:.3g} bar"),
                (self.X0, self.X1, f"Iron, {k.thickness * 1e6:.4g} µm"),
                (self.X1, 1, f"Pure H₂, {k.p_perm / 1e5:.3g} bar")):
            p.drawText(QRectF(a * w, 0, (b - a) * w, 0.1 * h), Qt.AlignCenter, text)

    @staticmethod
    def _draw(p, gas, x, y):
        p.setPen(QPen(QColor("white"), 1))
        p.setBrush(QColor(COLORS[gas]))
        if gas == "H2":
            p.drawEllipse(QPointF(x - 3, y), 4, 4)
            p.drawEllipse(QPointF(x + 3, y), 4, 4)
        else:
            p.drawEllipse(QPointF(x, y), 7, 7)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("H₂ separation through an iron membrane")
        self.sim = Membrane(Conditions())
        self.running = True
        self.diagrams = []
        self.view = MembraneView(self.sim)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.addWidget(self._controls())
        right = QVBoxLayout()
        layout.addLayout(right, 1)
        right.addWidget(self.view, 3)
        legend = "   ".join(f"<span style='color:{COLORS[g]}'>⬤</span> {LABELS[g]}"
                            for g in GASES)
        right.addWidget(QLabel(legend + "   <span style='color:#123f86'>●</span> H atom "
                               "in iron &nbsp; (animation is illustrative, not to scale)"))
        right.addLayout(self._plots(), 4)
        self.on_change()
        self.resize(1320, 860)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000 // FPS)

    # ---- layout -----------------------------------------------------------
    def _controls(self):
        k, ch = self.sim.cond, self.on_change
        panel = QWidget()
        col = QVBoxLayout(panel)

        box = QGroupBox("Operating conditions")
        form = QFormLayout(box)
        self.T = Slider(100, 900, k.T - 273.15, 0, " °C", ch)
        self.pf = Slider(1, 50, k.p_feed / 1e5, 1, " bar", ch)
        self.pp = Slider(0.01, 10, k.p_perm / 1e5, 2, " bar", ch)
        self.L = Slider(10, 5000, k.thickness * 1e6, 0, " µm", ch, log=True)
        self.area = Slider(0.01, 100, 1, 2, " m²", ch, log=True)
        self.block = Slider(0, 99, 0, 0, " %", ch)
        self.block.setToolTip("Your own assumption for CO, H₂S, H₂O or oxide covering "
                              "part of the feed surface. Lowers the flux in proportion.")
        for name, wid in (("Temperature", self.T), ("Feed pressure", self.pf),
                          ("Permeate pressure", self.pp), ("Thickness", self.L),
                          ("Membrane area", self.area), ("Blocked surface", self.block)):
            form.addRow(name, wid)
        col.addWidget(box)

        box = QGroupBox("Feed gas (parts, scaled to 100 %)")
        grid = QGridLayout(box)
        self.gas, self.pct = {}, {}
        for i, g in enumerate(GASES):
            s = QDoubleSpinBox(maximum=100, decimals=2, value=k.feed[g],
                               keyboardTracking=False)
            s.valueChanged.connect(ch)
            self.gas[g], self.pct[g] = s, QLabel()
            grid.addWidget(QLabel(LABELS[g]), i, 0)
            grid.addWidget(s, i, 1)
            grid.addWidget(self.pct[g], i, 2)
        col.addWidget(box)

        box = QGroupBox("Simulation")
        form = QFormLayout(box)
        self.speed = Slider(1, 10, 1, 0, " ×", lambda: None)
        form.addRow("Speed", self.speed)
        row = QHBoxLayout()
        self.play = QPushButton("Pause")
        self.play.clicked.connect(self.toggle)
        restart = QPushButton("Restart")
        restart.clicked.connect(self.restart)
        export = QPushButton("Export CSV…")
        export.clicked.connect(self.export)
        for b in (self.play, restart, export):
            row.addWidget(b)
        form.addRow(row)
        new = QPushButton("New diagram…")
        new.clicked.connect(self.new_diagram)
        form.addRow(new)
        col.addWidget(box)

        box = QGroupBox("Results")
        v = QVBoxLayout(box)
        self.results = QLabel()
        self.results.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.notes = QLabel(wordWrap=True)
        self.notes.setStyleSheet("color:#a33b12")
        v.addWidget(self.results)
        v.addWidget(self.notes)
        col.addWidget(box)
        col.addStretch()

        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)
        scroll.setFixedWidth(400)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        return scroll

    def _plots(self):
        def plot(title, x, y):
            w = pg.PlotWidget(title=title)
            w.setLabel("bottom", x)
            w.setLabel("left", y)
            w.showGrid(x=True, y=True, alpha=0.2)
            w.getAxis("left").enableAutoSIPrefix(False)
            w.getAxis("bottom").enableAutoSIPrefix(False)
            return w

        blue, orange = pg.mkPen("#2f80ed", width=2.5), pg.mkPen("#d9730d", width=2)
        dash = pg.mkPen("#777", width=1.5, style=Qt.DashLine)
        row = QHBoxLayout()

        self.p_c = plot("H₂ dissolved in the iron", "Depth (µm)", "mol H₂ / m³")
        self.p_c.addLegend(offset=(-5, 5))
        self.l_c = self.p_c.plot(pen=blue, name="now")
        self.l_cs = self.p_c.plot(pen=dash, name="steady state")

        self.p_j = plot("Flux over time", "Time (s)", "mmol H₂ / (m² s)")
        self.p_j.addLegend(offset=(-5, -5))
        self.l_in = self.p_j.plot(pen=orange, name="into iron")
        self.l_out = self.p_j.plot(pen=blue, name="out to permeate")
        self.l_js = pg.InfiniteLine(angle=0, pen=dash)
        self.p_j.addItem(self.l_js)

        self.p_t = plot("Steady flux vs temperature", "Temperature (°C)",
                        "mmol H₂ / (m² s)")
        self.l_t = self.p_t.plot(pen=blue)
        self.dot = self.p_t.plot(pen=None, symbol="o", symbolBrush="#d9730d")
        for w in (self.p_c, self.p_j, self.p_t):
            row.addWidget(w)
        return row

    # ---- behaviour --------------------------------------------------------
    def conditions(self, T=None):
        return Conditions(
            T=self.T.value() + 273.15 if T is None else T,
            p_feed=self.pf.value() * 1e5, p_perm=self.pp.value() * 1e5,
            thickness=self.L.value() * 1e-6, blocked=self.block.value() / 100,
            feed={g: s.value() for g, s in self.gas.items()})

    def on_change(self, *_):
        new = self.conditions()
        restart = new != self.sim.cond or not hasattr(self, "hist")
        self.sim.cond = new
        for g, lab in self.pct.items():
            lab.setText(f"{100 * new.fraction(g):.2f} %")
        self.notes.setText("\n".join("⚠ " + w for w in warnings(new)))
        Tc = np.linspace(100, 900, 81)
        self.l_t.setData(Tc, [self.conditions(t + 273.15).steady_flux * 1e3 for t in Tc])
        self.dot.setData([self.T.value()], [new.steady_flux * 1e3])
        if restart:
            self.restart()
        else:
            self.refresh()
        for d in self.diagrams:
            d.refresh()

    def restart(self):
        self.sim.reset()
        self.hist = []
        self.view.reset()
        self.refresh()
        self.refresh_live_diagrams()

    def toggle(self):
        self.running = not self.running
        self.play.setText("Pause" if self.running else "Continue")

    def tick(self):
        if not self.running:
            return
        speed = int(self.speed.value())
        for _ in range(speed * Membrane.STEPS_PER_LAG // (FPS * SECONDS_PER_LAG)):
            self.sim.step()
            self.hist.append((self.sim.t, self.sim.flux_in, self.sim.flux_out))
        # Show a sliding window of the most recent 15 time lags.
        del self.hist[:-15 * Membrane.STEPS_PER_LAG]
        self.view.advance(1 / FPS, speed)
        self.refresh()
        self.refresh_live_diagrams()

    def refresh(self):
        s, k = self.sim, self.sim.cond
        x = np.linspace(0, k.thickness * 1e6, s.N + 1)
        self.l_c.setData(x, s.c)
        self.l_cs.setData([0, x[-1]], [k.c_feed, k.c_perm])
        js = k.steady_flux
        self.l_js.setValue(js * 1e3)
        if self.hist:
            t, jin, jout = np.array(self.hist).T
            self.l_in.setData(t, jin * 1e3)
            self.l_out.setData(t, jout * 1e3)
            self.p_j.setXRange(t[0], max(t[-1], t[0] + 5 * k.time_lag), padding=0.02)
        else:
            self.l_in.setData([], [])
            self.l_out.setData([], [])
        top = 3e3 * js   # the inflow spikes at t = 0; keep the steady value readable
        self.p_j.setYRange(min(0, top), max(0, top) or 1, padding=0.03)

        nm3h = NM3_PER_MOL * 3600
        reached = f"{100 * s.flux_out / js:.1f} %" if js else "–"
        rows = [
            ("H₂ partial pressure, feed", f"{k.p_h2 / 1e5:.3g} bar"),
            ("Diffusivity D", f"{diffusivity(k.T):.3g} m²/s"),
            ("Permeability", f"{permeability(k.T):.3g} mol/(m·s·√Pa)"),
            ("Diffusion time lag L²/6D", fmt_time(k.time_lag)),
            ("<b>Steady H₂ flux</b>", f"<b>{js * 1e3:.4g} mmol/(m²·s)</b>"),
            ("", f"{js * nm3h:.4g} Nm³/(m²·h)"),
            ("<b>H₂ output for this area</b>",
             f"<b>{js * nm3h * self.area.value():.4g} Nm³/h</b>"),
            ("Simulated time", fmt_time(s.t)),
            ("Flux now / steady", reached)]
        self.results.setText("<table>" + "".join(
            f"<tr><td>{a}&nbsp;&nbsp;</td><td>{b}</td></tr>" for a, b in rows) + "</table>")

    def new_diagram(self):
        dialog = DiagramDialog(self)
        if dialog.exec():
            self.add_diagram(*dialog.choice())

    def add_diagram(self, x, y, kind):
        d = DiagramWindow(x, y, kind, self)
        self.diagrams.append(d)
        d.destroyed.connect(lambda *_: self.diagrams.remove(d))
        d.show()
        return d

    def refresh_live_diagrams(self):
        for d in self.diagrams:
            if d.live:
                d.refresh()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export", "flux.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["time_s", "flux_in_mol_m2_s", "flux_out_mol_m2_s"])
                w.writerows(self.hist)
        except OSError as e:
            QMessageBox.warning(self, "Export failed", str(e))


def main():
    pg.setConfigOptions(antialias=True, background="w", foreground="#333")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    win = Window()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
