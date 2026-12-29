import os

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402
import diagram  # noqa: E402
from units import SYSTEMS, Units  # noqa: E402


@pytest.fixture
def win(tmp_path):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path))
    QApplication.instance() or QApplication([])
    w = app.Window()
    w.timer.stop()
    yield w
    w.close()


def type_into(widget, text):
    widget.selectAll()
    QTest.keyClicks(widget, text)
    QTest.keyClick(widget, Qt.Key_Return)


def test_changing_units_keeps_physics_and_simulation(win):
    for x in [*diagram.SWEEPS, diagram.TIME, diagram.DEPTH]:
        for kind in diagram.TYPES:
            win.add_diagram(x, diagram.y_choices(x)[0], kind)
    for _ in range(5):
        win.tick()
    before, steps = win.sim.cond, len(win.hist)
    for chosen in SYSTEMS.values():
        win.set_units(Units(chosen))
        for f in (win.T, win.pf, win.pp, win.L, win.area, win.block):
            QTest.keyClick(f.box, Qt.Key_Return)      # leaving a field changes nothing
        for e in win.material.edits.values():
            e.editingFinished.emit()
        assert win.sim.cond == before and len(win.hist) == steps


def test_typing_in_other_units(win):
    win.set_units(Units(SYSTEMS["SI (K, Pa, m)"]))
    type_into(win.L.box, "2e-5")
    type_into(win.T.box, "800")
    assert win.sim.cond.thickness == pytest.approx(2e-5)
    assert win.sim.cond.T == pytest.approx(800)
    win.set_units(Units(SYSTEMS["US (°F, psi, mil)"]))
    type_into(win.pf.box, "300")
    assert win.sim.cond.p_feed == pytest.approx(300 * 6894.757)


def test_units_are_remembered(win):
    win.set_units(Units({"Pressure": "psi"}))
    again = app.Window()
    again.timer.stop()
    assert again.units.name("Pressure") == "psi"
