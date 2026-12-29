"""Display units. The model always works in SI; only inputs and outputs convert."""
import math

MOL_PER_NM3 = 1 / 0.022414     # 0 degC, 1 atm
MOL_PER_SCF = 1.19527          # 60 degF, 1 atm
FT2 = 0.09290304               # m2
SQRT_ATM = math.sqrt(101325)

# quantity -> {unit: (factor, offset)} with  SI = shown * factor + offset
TABLE = {
    "Temperature": {"°C": (1, 273.15), "K": (1, 0), "°F": (5 / 9, 459.67 * 5 / 9)},
    "Pressure": {"bar": 1e5, "Pa": 1, "kPa": 1e3, "MPa": 1e6, "atm": 101325,
                 "psi": 6894.757},
    "Thickness": {"µm": 1e-6, "mm": 1e-3, "m": 1, "mil": 25.4e-6},
    "Area": {"m²": 1, "cm²": 1e-4, "ft²": FT2},
    "Time": {"s": 1, "ms": 1e-3, "min": 60, "h": 3600},
    "H₂ flux": {"mmol/(m²·s)": 1e-3, "mol/(m²·s)": 1,
                "Nm³/(m²·h)": MOL_PER_NM3 / 3600,
                "mL(STP)/(cm²·min)": MOL_PER_NM3 * 1e-2 / 60,
                "scfh/ft²": MOL_PER_SCF / 3600 / FT2},
    "H₂ output": {"Nm³/h": MOL_PER_NM3 / 3600, "mol/s": 1,
                  "mL(STP)/min": MOL_PER_NM3 * 1e-6 / 60,
                  "kg/h": 1 / 2.01588e-3 / 3600, "scfh": MOL_PER_SCF / 3600},
    "Concentration": {"mol H₂/m³": 1, "mol H₂/L": 1e3, "mol H₂/cm³": 1e6},
    "Diffusivity": {"m²/s": 1, "cm²/s": 1e-4},
    "Solubility": {"mol H₂/(m³·√Pa)": 1, "mol H₂/(m³·√bar)": 1 / math.sqrt(1e5),
                   "mol H₂/(m³·√MPa)": 1e-3, "mol H₂/(cm³·√atm)": 1e6 / SQRT_ATM},
    "Permeability": {"mol/(m·s·√Pa)": 1, "mol/(m·s·√bar)": 1 / math.sqrt(1e5),
                     "mol/(m·s·√MPa)": 1e-3, "mol/(cm·s·√atm)": 100 / SQRT_ATM},
    "Energy": {"kJ/mol": 1e3, "J/mol": 1, "kcal/mol": 4184},
}
FRACTION = "Fraction"          # always shown in %, not a setting

_FIRST = {q: next(iter(u)) for q, u in TABLE.items()}
SYSTEMS = {
    "Engineering (°C, bar, µm)": _FIRST,
    "SI (K, Pa, m)": _FIRST | {
        "Temperature": "K", "Pressure": "Pa", "Thickness": "m",
        "H₂ flux": "mol/(m²·s)", "H₂ output": "mol/s", "Energy": "J/mol"},
    "Laboratory (°C, atm, cm²)": _FIRST | {
        "Pressure": "atm", "Area": "cm²", "H₂ flux": "mL(STP)/(cm²·min)",
        "H₂ output": "mL(STP)/min", "Concentration": "mol H₂/cm³",
        "Diffusivity": "cm²/s", "Solubility": "mol H₂/(cm³·√atm)",
        "Permeability": "mol/(cm·s·√atm)"},
    "US (°F, psi, mil)": _FIRST | {
        "Temperature": "°F", "Pressure": "psi", "Thickness": "mil", "Area": "ft²",
        "H₂ flux": "scfh/ft²", "H₂ output": "scfh", "Energy": "kcal/mol"},
}


def number(v, digits=4):
    """Short text for a number, in scientific form only when very large or small."""
    if v and not 1e-3 <= abs(v) < 1e6:
        return f"{v:.{digits}g}"
    places = max(0, digits - 1 - math.floor(math.log10(abs(v)))) if v else 0
    text = f"{v:.{places}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


class Units:
    def __init__(self, chosen=None):
        """Unknown names (for example from an old settings file) are ignored."""
        self.chosen = dict(_FIRST)
        for q, u in (chosen or {}).items():
            if u in TABLE.get(q, ()):
                self.chosen[q] = u

    def _scale(self, q):
        if q == FRACTION:
            return 0.01, 0
        f = TABLE[q][self.chosen[q]]
        return f if isinstance(f, tuple) else (f, 0)

    def name(self, q):
        return "%" if q == FRACTION else self.chosen[q]

    def show(self, q, si):
        factor, offset = self._scale(q)
        return (si - offset) / factor

    def to_si(self, q, shown):
        factor, offset = self._scale(q)
        return shown * factor + offset

    def text(self, q, si, digits=4):
        return f"{number(self.show(q, si), digits)} {self.name(q)}"

    def system(self):
        """Name of the matching unit system, or None if units are mixed."""
        return next((n for n, s in SYSTEMS.items() if s == self.chosen), None)
