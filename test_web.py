import json
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parent / "web"))
from bridge import Bridge  # noqa: E402
from model import Conditions, Membrane  # noqa: E402
from units import SYSTEMS, TABLE, Units  # noqa: E402


def state(**change):
    k = Conditions()
    return json.dumps({"T": k.T, "p_feed": k.p_feed, "p_perm": k.p_perm, "area": 1,
                       "thickness": k.thickness, "blocked": 0, "feed": k.feed,
                       "material": {"preset": 0}, **change})


def test_same_numbers_as_the_model():
    b, m = Bridge(), Membrane(Conditions())
    assert not json.loads(b.update(state()))["restarted"]
    rows = json.loads(b.frame(50))["rows"]
    for _ in range(50):
        m.step()
    assert rows[-1] == [m.t, m.flux_in, m.flux_out]


def test_only_physics_changes_restart():
    b = Bridge()
    b.frame(5)
    assert not json.loads(b.update(state(area=3)))["restarted"]
    assert len(b.hist) == 5
    assert json.loads(b.update(state(T=800)))["restarted"]
    assert b.hist == []


@pytest.mark.parametrize("system", SYSTEMS)
def test_scales_match_units(system):
    scales = json.loads(Bridge().set_units(json.dumps(SYSTEMS[system])))["scales"]
    for q in TABLE:
        s = scales[q]
        assert (500 - s["offset"]) / s["factor"] == pytest.approx(
            Units(SYSTEMS[system]).show(q, 500))


def test_every_diagram_is_valid_json():
    b = Bridge()
    b.frame(20)
    for x, ys in json.loads(b.setup())["diagram_x"].items():
        for y in ys:
            d = json.loads(b.diagram(x, y, 12))
            assert len(d["x"]) == len(d["y"]) == 12
