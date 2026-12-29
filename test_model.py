import numpy as np
import pytest

from model import IRON, PALLADIUM, Conditions, Material, Membrane, warnings


def test_palladium_matches_morreale_and_beats_iron():
    T = 773.15
    assert PALLADIUM.permeability(T) == pytest.approx(
        1.92e-7 * np.exp(-13.81e3 / (8.314462 * T)))
    assert Conditions(material=PALLADIUM).steady_flux > 50 * Conditions().steady_flux
    assert not any("iron" in w for w in warnings(Conditions(material=PALLADIUM)))


def test_custom_constant_material():
    k = Conditions(material=Material("X", 1e-8, 0, 2.0, 0))
    m = Membrane(k)
    run(m, 15)
    expected = 1e-8 * 2.0 * (np.sqrt(5e5) - np.sqrt(1e5)) / 100e-6
    assert m.flux_out == pytest.approx(expected, rel=1e-4)
    assert k.time_lag == pytest.approx((100e-6) ** 2 / 6e-8)


def run(m, lags):
    for _ in range(round(lags * m.STEPS_PER_LAG)):
        m.step()


def test_reaches_richardson_flux():
    k = Conditions()
    m = Membrane(k)
    run(m, 15)
    assert m.flux_out == pytest.approx(k.steady_flux, rel=1e-4)
    assert m.flux_in == pytest.approx(k.steady_flux, rel=1e-4)


def test_time_lag():
    k = Conditions()
    m = Membrane(k)
    run(m, 15)
    assert m.t - m.permeated / k.steady_flux == pytest.approx(k.time_lag, rel=0.02)


@pytest.mark.parametrize("lags", [0.5, 1, 2, 4])
def test_transient_matches_analytical_series(lags):
    k = Conditions()
    m = Membrane(k)
    run(m, lags)
    n = np.arange(1, 60)
    exact = 1 + 2 * np.sum((-1.0) ** n * np.exp(-(n * np.pi) ** 2 * lags / 6))
    assert m.flux_out / k.steady_flux == pytest.approx(exact, abs=0.01)


def test_scaling():
    a, b = Conditions(), Conditions(thickness=200e-6)
    assert a.steady_flux == pytest.approx(2 * b.steady_flux)
    assert b.time_lag == pytest.approx(4 * a.time_lag)


def test_literature_magnitude():
    assert 1e-8 < IRON.diffusivity(773.15) < 1e-7
    assert IRON.permeability(773.15) * 1e3 == pytest.approx(1.82e-7, rel=0.01)


def test_no_h2_or_low_h2_reverses_and_warns():
    k = Conditions(feed={"N2": 100})
    assert k.steady_flux < 0
    assert "No driving force" in warnings(k)[0]
    assert Conditions(feed={}).p_h2 == 0


def test_h2s_and_steam_warnings():
    assert any("sulfide" in w for w in warnings(Conditions(feed={"H2": 50, "H2S": 5})))
    assert any("oxidises" in w for w in warnings(Conditions(feed={"H2": 10, "H2O": 90})))
    assert not any("oxidises" in w for w in warnings(Conditions()))
