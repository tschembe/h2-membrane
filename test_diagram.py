import numpy as np
import pytest

import diagram as d
from model import Conditions, Membrane


@pytest.mark.parametrize("x", [*d.SWEEPS, d.TIME, d.DEPTH])
def test_every_x_y_pair_gives_finite_data(x):
    m = Membrane(Conditions())
    hist = []
    for _ in range(50):
        m.step()
        hist.append((m.t, m.flux_in, m.flux_out))
    for y in d.y_choices(x):
        xs, ys = d.data(x, y, m, hist, 1.0, 12)
        assert len(xs) == len(ys) == 12
        assert np.isfinite(ys).all()


def test_h2_sweep_keeps_ratios_of_other_gases():
    k = d.with_h2(Conditions(), 80)
    assert k.fraction("H2") == pytest.approx(0.8)
    assert k.fraction("N2") / k.fraction("CO2") == pytest.approx(2)
    assert d.with_h2(Conditions(feed={"H2": 100}), 30).fraction("H2") == pytest.approx(0.3)
