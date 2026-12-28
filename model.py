"""Hydrogen permeation through a flat, dense, pure-iron (alpha-Fe) membrane.

Sieverts' law sets the dissolved hydrogen at both faces, Fick's law moves it:

    c = S(T) * sqrt(p_H2)        dc/dt = D(T) * d2c/dx2
    steady state:  J = P(T) * (sqrt(p_feed) - sqrt(p_perm)) / L

SI units throughout. Concentrations and fluxes are counted as mol of H2.
"""
from dataclasses import dataclass, field

import numpy as np

R = 8.314462          # J/(mol K)
NM3_PER_MOL = 0.022414  # m3 of gas at 0 degC, 1 atm

# Pure iron, 500-900 K, 0.01-0.7 MPa. Gadgeel & Johnson, as tabulated in
# Sandia "Technical Reference on Hydrogen Compatibility of Materials", 1100,
# Table 2.1. The table is per MPa^0.5; 1 MPa^0.5 = 1000 Pa^0.5.
P0, E_P = 2.513e-5 / 1e3, 31.69e3   # mol H2/(m s Pa^0.5), J/mol
S0, E_S = 180.1 / 1e3, 23.66e3      # mol H2/(m3 Pa^0.5), J/mol
T_DATA = (500.0, 900.0)             # K
P_DATA_MAX = 0.7e6                  # Pa

GASES = ("H2", "N2", "CO2", "CO", "CH4", "H2O", "H2S")


def permeability(T):
    return P0 * np.exp(-E_P / (R * T))


def solubility(T):
    return S0 * np.exp(-E_S / (R * T))


def diffusivity(T):
    return permeability(T) / solubility(T)


@dataclass
class Conditions:
    T: float = 773.15           # K
    p_feed: float = 10e5        # Pa, total
    p_perm: float = 1e5         # Pa, pure H2
    thickness: float = 100e-6   # m
    blocked: float = 0.0        # fraction of feed surface made inactive
    feed: dict = field(default_factory=lambda: {
        "H2": 50, "N2": 20, "CO2": 10, "CO": 5, "CH4": 10, "H2O": 5, "H2S": 0})

    def fraction(self, gas):
        total = sum(self.feed.values())
        return self.feed.get(gas, 0) / total if total > 0 else 0.0

    @property
    def p_h2(self):
        return self.p_feed * self.fraction("H2")

    @property
    def c_feed(self):
        return solubility(self.T) * np.sqrt(self.p_h2)

    @property
    def c_perm(self):
        return solubility(self.T) * np.sqrt(self.p_perm)

    @property
    def time_lag(self):
        return self.thickness**2 / (6 * diffusivity(self.T))

    @property
    def steady_flux(self):
        """mol H2/(m2 s); negative means H2 flows back into the feed."""
        return ((1 - self.blocked) * permeability(self.T)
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
        dt = self.FO * k.thickness**2 / diffusivity(k.T)
        self.t += dt
        self.permeated += self.flux_out * dt

    def _flux(self, dc):
        k = self.cond
        return (1 - k.blocked) * diffusivity(k.T) * dc * self.N / k.thickness

    @property
    def flux_in(self):
        return self._flux(self.c[0] - self.c[1])

    @property
    def flux_out(self):
        return self._flux(self.c[-2] - self.c[-1])


def warnings(k):
    """Plain-language notes on where the model or the iron itself is in trouble."""
    out = []
    h2 = k.p_h2
    if h2 <= k.p_perm:
        out.append("No driving force: H2 pressure in the feed is not above the "
                   "permeate pressure, so no H2 is separated.")
    if not T_DATA[0] <= k.T <= T_DATA[1]:
        out.append("Temperature is outside the measured range (227–627 °C); "
                   "transport data are extrapolated.")
    if max(h2, k.p_perm) > P_DATA_MAX:
        out.append("H2 pressure is above the measured range (7 bar).")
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
