"""Desktop GUI for the H2 membrane model.  Run: .venv/bin/python app.py"""
import csv
import math
import random
import sys
from dataclasses import replace

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QLocale, QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import (QColor, QDoubleValidator, QFont, QLinearGradient, QPainter,
                           QPen, QValidator)
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QScrollArea, QSlider, QVBoxLayout, QWidget)

from diagram import DiagramDialog, DiagramWindow
from model import GASES, MATERIALS, Conditions, Material, Membrane, warnings
from settings import SettingsDialog
from units import FRACTION, Units, number

COLORS = {"H2": "#2f80ed", "N2": "#8a8f98", "CO2": "#c0563b", "CO": "#e39a2d",
          "CH4": "#3b9c6b", "H2O": "#38b6c9", "H2S": "#b59b00"}
LABELS = {"H2": "H₂", "N2": "N₂", "CO2": "CO₂", "CO": "CO", "CH4": "CH₄",
          "H2O": "H₂O", "H2S": "H₂S"}
FPS = 30
SECONDS_PER_LAG = 4   # screen seconds for one diffusion time lag at speed 1x


class NumberBox(QDoubleSpinBox):
    """Spin box that shows short numbers and also accepts forms like 1e-5."""

    def __init__(self, step=None):
        super().__init__(decimals=15, keyboardTracking=False)
        if step:
            self.setSingleStep(step)
        else:
            self.setStepType(QDoubleSpinBox.AdaptiveDecimalStepType)

    def textFromValue(self, v):
        return number(v, 6)

    def valueFromText(self, text):
        try:
            return float(text.replace(",", "."))
        except ValueError:
            return self.value()

    def validate(self, text, pos):
        try:
            v = float(text.replace(",", "."))
        except ValueError:
            ok = all(c in "0123456789.,eE+-" for c in text)
            return (QValidator.Intermediate if ok else QValidator.Invalid), text, pos
        inside = self.minimum() <= v <= self.maximum()
        return (QValidator.Acceptable if inside else QValidator.Intermediate), text, pos


class NumberField(QWidget):
    """Number box with its unit beside it. Holds the value in SI."""

    def __init__(self, quantity, lo, hi, value, units, on_change, step=None):
        super().__init__()
        self.quantity, self.lo, self.hi, self.si = quantity, lo, hi, value
        self.on_change = on_change
        self.box, self.label = NumberBox(step), QLabel()
        self.label.setFixedWidth(32)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.box, 1)
        row.addWidget(self.label)
        self.set_units(units)
        self.box.valueChanged.connect(self._edited)

    def set_units(self, units):
        """Show the same physical value in other units."""
        self.units = units
        lo, hi = (units.show(self.quantity, v) for v in (self.lo, self.hi))
        self.box.blockSignals(True)
        self.box.setRange(lo, hi)
        self.box.setValue(units.show(self.quantity, self.si))
        self.box.blockSignals(False)
        self.label.setText(units.name(self.quantity))
        self.box.setToolTip(f"{number(lo)} to {number(hi)} {units.name(self.quantity)}")

    def _edited(self, shown):
        # Re-reading the rounded text on screen is not an edit.
        if number(shown, 6) == number(self.units.show(self.quantity, self.si), 6):
            return
        self.si = min(max(self.units.to_si(self.quantity, shown), self.lo), self.hi)
        self.on_change()

    def value(self):
        return self.si


class MaterialBox(QGroupBox):
    """Choose a metal, or type its name and transport data."""
    CUSTOM = "Custom…"
    # Material field, label, unit type, allowed range in SI
    FIELDS = (("D0", "D₀", "Diffusivity", 1e-15, 1),
              ("E_D", "E_D", "Energy", -200e3, 200e3),
              ("S0", "S₀", "Solubility", 1e-12, 1e6),
              ("E_S", "E_S", "Energy", -200e3, 200e3))

    def __init__(self, units, on_change):
        super().__init__("Membrane material")
        self.units = units
        self.on_change = on_change
        form = QFormLayout(self)
        self.pick = QComboBox()
        self.pick.addItems([m.name for m in MATERIALS] + [self.CUSTOM])
        self.pick.activated.connect(self._picked)   # also when picked again: resets
        form.addRow("Material", self.pick)
        self.name = QLineEdit(maxLength=24)
        self.name.editingFinished.connect(self._edited)
        form.addRow("Name", self.name)
        self.edits, self.unit_labels = {}, {}
        for key, label, *_ in self.FIELDS:
            e = QLineEdit()
            e.textChanged.connect(lambda _, e=e: e.setStyleSheet(
                "" if e.hasAcceptableInput() else "border:1px solid #c0392b"))
            e.editingFinished.connect(self._edited)
            row = QHBoxLayout()
            row.addWidget(e, 1)
            unit = QLabel()
            row.addWidget(unit)
            form.addRow(label, row)
            self.edits[key], self.unit_labels[key] = e, unit
        hint = QLabel("D = D₀·exp(−E_D/RT),  S = S₀·exp(−E_S/RT)\n"
                      "Constant value: set the energy to 0.", wordWrap=True)
        hint.setStyleSheet("color:#666")
        form.addRow(hint)
        self.value = MATERIALS[0]
        self.set_units(units)

    def set_units(self, units):
        self.units = units
        for key, _, q, lo, hi in self.FIELDS:
            e = self.edits[key]
            lo, hi = units.show(q, lo), units.show(q, hi)
            v = QDoubleValidator(lo, hi, 20, e)
            v.setLocale(QLocale.c())
            e.setValidator(v)
            e.setToolTip(f"Allowed: {number(lo)} to {number(hi)}. "
                         "Numbers like 2.4e-7 also work.")
            self.unit_labels[key].setText(units.name(q))
        self._show(self.value)

    def _text(self, m, key, q):
        return f"{self.units.show(q, getattr(m, key)):.6g}"

    def _show(self, m):
        self.value = m
        self.name.setText(m.name)
        for key, _, q, *_ in self.FIELDS:
            self.edits[key].setText(self._text(m, key, q))

    def _picked(self, i):
        if i < len(MATERIALS):
            self._show(MATERIALS[i])
        else:       # start from the values on screen, without metal-specific notes
            m = self.value
            self._show(Material("Custom", m.D0, m.E_D, m.S0, m.E_S))
        self.on_change()

    def _edited(self):
        """Any edited number makes it a custom material: its source no longer applies."""
        new = {}
        for key, _, q, *_ in self.FIELDS:
            e = self.edits[key]
            if not e.hasAcceptableInput():
                return
            if e.text() != self._text(self.value, key, q):
                new[key] = self.units.to_si(q, float(e.text()))
        name = self.name.text().strip() or "Custom"
        if not new and name == self.value.name:
            return
        if new and self.pick.currentText() != self.CUSTOM and name == self.value.name:
            name = "Custom"
        self._show(replace(self.value, name=name, chemistry="", T_data=None,
                           p_max=None, **new))
        self.pick.setCurrentIndex(len(MATERIALS))
        self.on_change()


class MembraneView(QWidget):
    """Illustrative animation; positions are fractions of the widget size."""
    X0, X1 = 0.40, 0.62    # faces of the metal slab
    N_FEED = 70

    def __init__(self, sim, units):
        super().__init__()
        self.sim, self.units = sim, units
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
            hit = max(h2, key=lambda m: m[1])        # the H2 closest to the metal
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
        k, show = self.sim.cond, self.units.text
        for a, b, text in (
                (0, self.X0, f"Feed gas, {show('Pressure', k.p_feed)}"),
                (self.X0, self.X1, f"{k.material.name}, {show('Thickness', k.thickness)}"),
                (self.X1, 1, f"Pure H₂, {show('Pressure', k.p_perm)}")):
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
        self.setWindowTitle("H₂ separation through a metal membrane")
        self.sim = Membrane(Conditions())
        self.running = True
        self.diagrams = []
        self.store = QSettings("h2-membrane", "h2-membrane")
        self.units = Units({q: self.store.value(f"units/{q}")
                            for q in Units().chosen})
        self.view = MembraneView(self.sim, self.units)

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
                               "in metal &nbsp; (animation is illustrative, not to scale)"))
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

        settings = QPushButton("Settings…")
        settings.clicked.connect(self.open_settings)
        col.addWidget(settings)

        self.material = MaterialBox(self.units, ch)
        col.addWidget(self.material)

        box = QGroupBox("Operating conditions")
        form = QFormLayout(box)
        u = self.units
        self.T = NumberField("Temperature", 373.15, 1173.15, k.T, u, ch)
        self.pf = NumberField("Pressure", 1e5, 50e5, k.p_feed, u, ch)
        self.pp = NumberField("Pressure", 1e3, 10e5, k.p_perm, u, ch)
        self.L = NumberField("Thickness", 10e-6, 5e-3, k.thickness, u, ch)
        self.area = NumberField("Area", 0.01, 100, 1, u, ch)
        self.block = NumberField(FRACTION, 0, 0.99, 0, u, ch, step=5)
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
        self.speed = QSlider(Qt.Horizontal, minimum=1, maximum=10, value=1)
        speed_label = QLabel("1 ×")
        self.speed.valueChanged.connect(lambda v: speed_label.setText(f"{v} ×"))
        row = QHBoxLayout()
        row.addWidget(self.speed, 1)
        row.addWidget(speed_label)
        form.addRow("Speed", row)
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
        def plot(title):
            w = pg.PlotWidget(title=title)
            w.showGrid(x=True, y=True, alpha=0.2)
            w.getAxis("left").enableAutoSIPrefix(False)
            w.getAxis("bottom").enableAutoSIPrefix(False)
            return w

        blue, orange = pg.mkPen("#2f80ed", width=2.5), pg.mkPen("#d9730d", width=2)
        dash = pg.mkPen("#777", width=1.5, style=Qt.DashLine)
        row = QHBoxLayout()

        self.p_c = plot("H₂ dissolved in the membrane")
        self.p_c.addLegend(offset=(-5, 5))
        self.l_c = self.p_c.plot(pen=blue, name="now")
        self.l_cs = self.p_c.plot(pen=dash, name="steady state")

        self.p_j = plot("Flux over time")
        self.p_j.addLegend(offset=(-5, -5))
        self.l_in = self.p_j.plot(pen=orange, name="into membrane")
        self.l_out = self.p_j.plot(pen=blue, name="out to permeate")
        self.l_js = pg.InfiniteLine(angle=0, pen=dash)
        self.p_j.addItem(self.l_js)

        self.p_t = plot("Steady flux vs temperature")
        self.l_t = self.p_t.plot(pen=blue)
        self.dot = self.p_t.plot(pen=None, symbol="o", symbolBrush="#d9730d")
        for w in (self.p_c, self.p_j, self.p_t):
            row.addWidget(w)
        self.label_plots()
        return row

    # ---- behaviour --------------------------------------------------------
    def conditions(self):
        return Conditions(
            T=self.T.value(), p_feed=self.pf.value(), p_perm=self.pp.value(),
            thickness=self.L.value(), blocked=self.block.value(),
            feed={g: s.value() for g, s in self.gas.items()},
            material=self.material.value)

    def on_change(self, *_):
        new = self.conditions()
        restart = new != self.sim.cond or not hasattr(self, "hist")
        self.sim.cond = new
        for g, lab in self.pct.items():
            lab.setText(f"{100 * new.fraction(g):.2f} %")
        self.notes.setText("\n".join("⚠ " + w for w in warnings(new, self.units)))
        T = np.linspace(self.T.lo, self.T.hi, 81)
        flux = np.array([replace(new, T=t).steady_flux for t in T])
        show = self.units.show
        self.l_t.setData(show("Temperature", T), show("H₂ flux", flux))
        self.dot.setData([show("Temperature", new.T)], [show("H₂ flux", new.steady_flux)])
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
        speed = self.speed.value()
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
        show = self.units.show
        x = show("Thickness", np.linspace(0, k.thickness, s.N + 1))
        self.l_c.setData(x, show("Concentration", s.c))
        self.l_cs.setData([0, x[-1]], [show("Concentration", c) for c in (k.c_feed, k.c_perm)])
        js = k.steady_flux
        self.l_js.setValue(show("H₂ flux", js))
        if self.hist:
            t, jin, jout = np.array(self.hist).T
            t, lag = show("Time", t), show("Time", k.time_lag)
            self.l_in.setData(t, show("H₂ flux", jin))
            self.l_out.setData(t, show("H₂ flux", jout))
            self.p_j.setXRange(t[0], max(t[-1], t[0] + 5 * lag), padding=0.02)
        else:
            self.l_in.setData([], [])
            self.l_out.setData([], [])
        top = 3 * show("H₂ flux", js)   # the inflow spikes at t = 0; keep the steady value readable
        self.p_j.setYRange(min(0, top), max(0, top) or 1, padding=0.03)

        text = self.units.text
        reached = f"{100 * s.flux_out / js:.1f} %" if js else "–"
        rows = [
            ("H₂ partial pressure, feed", text("Pressure", k.p_h2)),
            ("Diffusivity D", text("Diffusivity", k.D)),
            ("Solubility S", text("Solubility", k.S)),
            ("Permeability D·S", text("Permeability", k.P)),
            ("Time lag L²/6D", text("Time", k.time_lag)),
            ("<b>Steady H₂ flux</b>", f"<b>{text('H₂ flux', js)}</b>"),
            ("<b>H₂ output, this area</b>",
             f"<b>{text('H₂ output', js * self.area.value())}</b>"),
            ("Simulated time", text("Time", s.t)),
            ("Flux now / steady", reached)]
        self.results.setText("<table>" + "".join(
            f"<tr><td>{a}&nbsp;&nbsp;</td><td>{b}</td></tr>" for a, b in rows) + "</table>")

    def open_settings(self):
        dialog = SettingsDialog(self.units, self)
        if dialog.exec():
            self.set_units(dialog.units())

    def set_units(self, units):
        """Change what is shown; the conditions and the running simulation stay."""
        self.units = self.view.units = units
        for q, u in units.chosen.items():
            self.store.setValue(f"units/{q}", u)
        for field in (self.T, self.pf, self.pp, self.L, self.area):
            field.set_units(units)
        self.material.set_units(units)
        self.label_plots()
        for d in self.diagrams:
            d.apply_units()
        self.on_change()
        self.view.update()

    def label_plots(self):
        unit = self.units.name
        for plot, x, xq, yq in ((self.p_c, "Depth", "Thickness", "Concentration"),
                                (self.p_j, "Time", "Time", "H₂ flux"),
                                (self.p_t, "Temperature", "Temperature", "H₂ flux")):
            plot.setLabel("bottom", f"{x} ({unit(xq)})")
            plot.setLabel("left", unit(yq))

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
