"""Hydrogen permeation through a flat, dense metal membrane.

Sieverts' law sets the dissolved hydrogen at both faces, Fick's law moves it:

    c = S(T) * sqrt(p_H2)        dc/dt = D(T) * d2c/dx2
    steady state:  J = P(T) * (sqrt(p_feed) - sqrt(p_perm)) / L

SI units throughout. Concentrations and fluxes are counted as mol of H2.
"""
from dataclasses import dataclass, field

import numpy as np

from units import Units

R = 8.314462          # J/(mol K)


@dataclass(frozen=True)
class Material:
    """Arrhenius data: D = D0 exp(-E_D/RT), S = S0 exp(-E_S/RT), P = D S.

    E_S is negative for metals that dissolve H2 exothermically, such as Pd.
    """
    name: str
    D0: float                # m2/s
    E_D: float               # J/mol
    S0: float                # mol H2/(m3 Pa^0.5)
    E_S: float               # J/mol
    chemistry: str = ""      # "Fe" or "Pd": which reaction warnings apply
    T_data: tuple = None     # K, measured range of the permeability
    p_max: float = None      # Pa, highest H2 pressure in the data

    def diffusivity(self, T):
        return self.D0 * np.exp(-self.E_D / (R * T))

    def solubility(self, T):
        return self.S0 * np.exp(-self.E_S / (R * T))

    def permeability(self, T):
        return self.diffusivity(T) * self.solubility(T)


# Iron: Gadgeel & Johnson, in Sandia "Technical Reference on Hydrogen
# Compatibility of Materials", 1100, Table 2.1. The table gives P and S per
# MPa^0.5 (1 MPa^0.5 = 1000 Pa^0.5); D = P/S.
IRON = Material("Iron (Fe)", 2.513e-5 / 180.1, 31.69e3 - 23.66e3,
                180.1 / 1e3, 23.66e3, "Fe", (500.0, 900.0), 0.7e6)
# Palladium: P = 1.92e-7 exp(-13.81 kJ/RT), Morreale et al., J. Membr. Sci. (2003).
# D from Hagi, Mater. Trans. JIM 31 (1990) 842, measured at 278-333 K and
# extrapolated here; S = P/D.
PALLADIUM = Material("Palladium (Pd)", 2.40e-7, 21.6e3,
                     1.92e-7 / 2.40e-7, 13.81e3 - 21.6e3, "Pd",
                     (623.0, 1173.0), 2.76e6)
MATERIALS = (IRON, PALLADIUM)

GASES = ("H2", "N2", "CO2", "CO", "CH4", "H2O", "H2S")


@dataclass
class Conditions:
    T: float = 773.15           # K
    p_feed: float = 10e5        # Pa, total
    p_perm: float = 1e5         # Pa, pure H2
    thickness: float = 100e-6   # m
    blocked: float = 0.0        # fraction of feed surface made inactive
    feed: dict = field(default_factory=lambda: {
        "H2": 50, "N2": 20, "CO2": 10, "CO": 5, "CH4": 10, "H2O": 5, "H2S": 0})
    material: Material = IRON

    def fraction(self, gas):
        total = sum(self.feed.values())
        return self.feed.get(gas, 0) / total if total > 0 else 0.0

    @property
    def p_h2(self):
        return self.p_feed * self.fraction("H2")

    @property
    def D(self):
        return self.material.diffusivity(self.T)

    @property
    def S(self):
        return self.material.solubility(self.T)

    @property
    def P(self):
        return self.material.permeability(self.T)

    @property
    def c_feed(self):
        return self.S * np.sqrt(self.p_h2)

    @property
    def c_perm(self):
        return self.S * np.sqrt(self.p_perm)

    @property
    def time_lag(self):
        return self.thickness**2 / (6 * self.D)

    @property
    def steady_flux(self):
        """mol H2/(m2 s); negative means H2 flows back into the feed."""
        return ((1 - self.blocked) * self.P
                * (np.sqrt(self.p_h2) - np.sqrt(self.p_perm)) / self.thickness)


class Membrane:
    """Transient 1D diffusion, implicit (backward Euler) finite differences.

    The time step is a fixed fraction of L^2/D, so one pre-inverted matrix
    serves every temperature and thickness. The membrane starts in equilibrium
    with the permeate side; the feed is opened at t = 0.
    """
    N = 100                  # intervals through the thickness
    STEPS_PER_LAG = 120
    FO = 1 / (6 * STEPS_PER_LAG)   # D dt / L^2

    def __init__(self, cond):
        self.cond = cond
        n = self.N - 1
        a = self.FO * self.N**2
        A = np.eye(n) * (1 + 2 * a)
        A -= a * (np.eye(n, k=1) + np.eye(n, k=-1))
        self._inv, self._a = np.linalg.inv(A), a
        self.reset()

    def reset(self):
        self.t = 0.0
        self.permeated = 0.0   # mol H2/m2
        self.c = np.full(self.N + 1, self.cond.c_perm)
        self.c[0] = self.cond.c_feed

    def step(self):
        k, c = self.cond, self.c
        c[0], c[-1] = k.c_feed, k.c_perm
        rhs = c[1:-1].copy()
        rhs[0] += self._a * c[0]
        rhs[-1] += self._a * c[-1]
        c[1:-1] = self._inv @ rhs
        dt = self.FO * k.thickness**2 / k.D
        self.t += dt
        self.permeated += self.flux_out * dt

    def _flux(self, dc):
        k = self.cond
        return (1 - k.blocked) * k.D * dc * self.N / k.thickness

    @property
    def flux_in(self):
        return self._flux(self.c[0] - self.c[1])

    @property
    def flux_out(self):
        return self._flux(self.c[-2] - self.c[-1])


def warnings(k, units=Units()):
    """Plain-language notes on where the model or the metal itself is in trouble."""
    out = []
    h2 = k.p_h2
    if h2 <= k.p_perm:
        out.append("No driving force: H2 pressure in the feed is not above the "
                   "permeate pressure, so no H2 is separated.")
    m = k.material
    if m.T_data and not m.T_data[0] <= k.T <= m.T_data[1]:
        lo, hi = (units.text("Temperature", t, 3) for t in m.T_data)
        out.append(f"Temperature is outside the measured range ({lo} to {hi}); "
                   "transport data are extrapolated.")
    if m.p_max and max(h2, k.p_perm) > m.p_max:
        out.append("H2 pressure is above the measured range "
                   f"({units.text('Pressure', m.p_max)}).")
    if m.chemistry == "Pd":
        if k.T < 573.15:
            out.append(f"Below about {units.text('Temperature', 573.15, 3)} palladium can form a hydride, which makes "
                       "it brittle; Sieverts' law then no longer holds.")
        if k.fraction("H2S") > 0:
            out.append("H2S poisons palladium and can form a sulfide.")
        if k.fraction("CO") > 0:
            out.append("CO can block the palladium surface, mostly at lower "
                       "temperature; not included in the flux.")
    if m.chemistry != "Fe":
        return out
    # Approximate Ellingham-type free energies, only good as an indicator.
    if k.fraction("H2O") > 0:
        dG = min(-17400 + 9.15 * k.T, -28050 + 21.0 * k.T)  # FeO, Fe3O4 per H2
        if h2 < k.fraction("H2O") * k.p_feed * np.exp(-dG / (R * k.T)):
            out.append("Steam likely oxidises the iron here (H2/H2O too low).")
    if k.fraction("H2S") > 0:
        dG = -59900 + 3.1 * k.T                             # Fe + H2S = FeS + H2
        if h2 < k.fraction("H2S") * k.p_feed * np.exp(-dG / (R * k.T)):
            out.append("H2S likely forms iron sulfide (FeS) here.")
        else:
            out.append("H2S can poison the iron surface even without bulk FeS.")
    if k.fraction("CO") + k.fraction("CH4") > 0 and k.T > 673:
        out.append("CO / CH4 can carburise hot iron or deposit carbon; "
                   "not included in the flux.")
    return out
