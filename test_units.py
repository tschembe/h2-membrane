import pytest

from units import SYSTEMS, TABLE, Units, number


@pytest.mark.parametrize("system", SYSTEMS)
def test_round_trip_and_system_name(system):
    u = Units(SYSTEMS[system])
    assert u.system() == system
    for q in TABLE:
        assert u.to_si(q, u.show(q, 500.0)) == pytest.approx(500.0)


@pytest.mark.parametrize("q, unit, si, shown", [
    ("Temperature", "°F", 373.15, 212), ("Temperature", "°C", 273.15, 0),
    ("Pressure", "psi", 101325, 14.696), ("Thickness", "mil", 25.4e-6, 1),
    ("H₂ flux", "Nm³/(m²·h)", 7.100262894730869e-4, 0.0572923),
    ("H₂ flux", "mL(STP)/(cm²·min)", 1.0, 134.484),
    ("H₂ flux", "scfh/ft²", 1.0, 279.8),
    ("H₂ output", "kg/h", 1.0, 7.25717),
    ("Solubility", "mol H₂/(m³·√MPa)", 0.1801, 180.1),
    ("Solubility", "mol H₂/(cm³·√atm)", 1.0, 3.18315e-4),
    ("Permeability", "mol/(cm·s·√atm)", 1.0, 3.18315)])
def test_known_values(q, unit, si, shown):
    assert Units({q: unit}).show(q, si) == pytest.approx(shown, rel=1e-3)


def test_bad_saved_units_are_ignored():
    assert Units({"Pressure": "furlong", "Nope": "x", "Area": None}).chosen == Units().chosen


def test_number():
    assert [number(v) for v in (0, 500, 14.50377, 0.04166, 1e-5, 5e6, -7.79)] == [
        "0", "500", "14.5", "0.04166", "1e-05", "5e+06", "-7.79"]
