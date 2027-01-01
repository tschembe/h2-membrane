"""Connects the web page to the model. Runs in the browser (Pyodide); talks JSON."""
import json

import numpy as np

import sweeps
from model import GASES, MATERIALS, Conditions, Material, Membrane, warnings
from units import FRACTION, SYSTEMS, TABLE, Units, number

T_RANGE = (373.15, 1173.15)
MAX_HISTORY = 15 * Membrane.STEPS_PER_LAG     # sliding window of 15 time lags


def _numbers(a):
    return [float(v) for v in a]


class Bridge:
    def __init__(self):
        self.sim = Membrane(Conditions())
        self.units = Units()
        self.area = 1.0
        self.hist = []

    def setup(self):
        """Everything the page needs once, to build its controls."""
        k = Conditions()
        return json.dumps({
            "gases": GASES, "feed": k.feed,
            "materials": [{"name": m.name, "D0": m.D0, "E_D": m.E_D,
                           "S0": m.S0, "E_S": m.E_S} for m in MATERIALS],
            "defaults": {"T": k.T, "p_feed": k.p_feed, "p_perm": k.p_perm,
                         "thickness": k.thickness, "blocked": k.blocked},
            "table": {q: list(u) for q, u in TABLE.items()},
            "systems": SYSTEMS, "max_history": MAX_HISTORY,
            "diagram_x": {x: sweeps.y_choices(x)
                          for x in (*sweeps.SWEEPS, sweeps.TIME, sweeps.DEPTH)}})

    def set_units(self, chosen):
        """Returns name, factor and offset per quantity: SI = shown * factor + offset."""
        self.units = u = Units(json.loads(chosen))
        out = {}
        for q in (*TABLE, FRACTION):
            zero = u.to_si(q, 0)
            out[q] = {"name": u.name(q), "factor": u.to_si(q, 1) - zero, "offset": zero}
            if q != "Temperature":      # exact, without the subtraction
                out[q]["factor"] = u.to_si(q, 1)
        return json.dumps({"scales": out, "chosen": u.chosen, "system": u.system()})

    def update(self, state):
        """Apply the inputs (SI). The simulation restarts only if the physics changed."""
        s = json.loads(state)
        m = s["material"]
        material = (MATERIALS[m["preset"]] if m.get("preset") is not None else
                    Material(m["name"], m["D0"], m["E_D"], m["S0"], m["E_S"]))
        self.area = s["area"]
        k = Conditions(T=s["T"], p_feed=s["p_feed"], p_perm=s["p_perm"],
                       thickness=s["thickness"], blocked=s["blocked"],
                       feed=s["feed"], material=material)
        restarted = k != self.sim.cond
        self.sim.cond = k
        if restarted:
            self._reset()
        T = np.linspace(*T_RANGE, 81)
        flux = [sweeps.replace(k, T=t).steady_flux for t in T]
        return json.dumps({
            "restarted": restarted,
            "percent": {g: f"{100 * k.fraction(g):.2f} %" for g in GASES},
            "fraction": {g: k.fraction(g) for g in GASES},
            "warnings": warnings(k, self.units),
            "curve_T": _numbers(T), "curve_J": _numbers(flux),
            "steady": float(k.steady_flux), "time_lag": float(k.time_lag),
            "c_feed": float(k.c_feed), "c_perm": float(k.c_perm)})

    def _reset(self):
        self.sim.reset()
        self.hist = []

    def restart(self):
        self._reset()

    def frame(self, steps):
        """Advance the simulation and return what changes on screen."""
        s, new = self.sim, []
        for _ in range(steps):
            s.step()
            new.append((float(s.t), float(s.flux_in), float(s.flux_out)))
        self.hist += new
        del self.hist[:-MAX_HISTORY]
        k, text, js = s.cond, self.units.text, s.cond.steady_flux
        return json.dumps({
            "rows": new, "c": _numbers(s.c), "flux_in": float(s.flux_in),
            "results": [
                ("H₂ partial pressure, feed", text("Pressure", k.p_h2)),
                ("Diffusivity D", text("Diffusivity", k.D)),
                ("Solubility S", text("Solubility", k.S)),
                ("Permeability D·S", text("Permeability", k.P)),
                ("Time lag L²/6D", text("Time", k.time_lag)),
                ("Steady H₂ flux", text("H₂ flux", js)),
                ("H₂ output, this area", text("H₂ output", js * self.area)),
                ("Simulated time", text("Time", s.t)),
                ("Flux now / steady", f"{100 * s.flux_out / js:.1f} %" if js else "–")]})

    def diagram(self, x, y, n):
        x_type, y_type = sweeps.quantities(x, y)
        xs, ys = sweeps.data(x, y, self.sim, self.hist, self.area, n)
        return json.dumps({"x_type": x_type, "y_type": y_type,
                           "log": x in sweeps.SWEEPS and sweeps.SWEEPS[x][3],
                           "x": _numbers(xs), "y": _numbers(ys)})

    def number(self, v, digits):
        return number(v, digits)

    def text(self, q, si):
        return self.units.text(q, si)


bridge = Bridge()
