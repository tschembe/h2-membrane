# Model and mathematics

Hydrogen passes through a flat, dense metal sheet. Other gases cannot. The text uses
iron (α-Fe), the default; palladium and custom materials use the same equations.
The code is in `model.py`.

## 1. What happens physically

1. H₂ molecules hit the hot iron on the feed side and split: H₂ → 2 H.
2. H atoms dissolve in the iron and diffuse to the side with less hydrogen.
3. On the permeate side, the atoms recombine: 2 H → H₂.

Splitting and recombining are assumed to be fast, so diffusion through the iron
controls the speed.

## 2. Symbols

| Symbol | Meaning | Unit |
|---|---|---|
| $x$, $t$ | depth in the iron, time | m, s |
| $L$ | thickness | m |
| $T$ | temperature | K |
| $c$ | dissolved hydrogen, counted as H₂ | mol/m³ |
| $p_f$, $p_p$ | H₂ pressure on the feed and permeate side | Pa |
| $D$ | diffusivity | m²/s |
| $S$ | solubility (Sieverts constant) | mol/(m³·Pa^0.5) |
| $P$ | permeability, $P = D S$ | mol/(m·s·Pa^0.5) |
| $J$ | H₂ flux | mol/(m²·s) |
| $\theta$ | blocked share of the feed surface, 0 to 1 | – |
| $R$ | gas constant, 8.314 | J/(mol·K) |

## 3. Equations

**Feed pressure of H₂.** The other gases only dilute it. With mole fraction $y_{H_2}$:

$$p_f = y_{H_2} \, p_{total}$$

The permeate is pure H₂, so $p_p$ is the whole permeate pressure.

**Concentration at the surfaces (Sieverts' law).** The square root appears because
each H₂ molecule splits into two atoms.

$$c(0,t) = S\sqrt{p_f} \qquad c(L,t) = S\sqrt{p_p}$$

**Diffusion inside the iron (Fick's second law).**

$$\frac{\partial c}{\partial t} = D \frac{\partial^2 c}{\partial x^2}$$

**Start.** The iron is in equilibrium with the permeate, and the feed opens at $t=0$:

$$c(x,0) = S\sqrt{p_p}$$

**Flux (Fick's first law).** A blocked surface lowers it in proportion. This is a
simple assumption, not a poisoning model.

$$J = -(1-\theta)\, D \frac{\partial c}{\partial x}$$

**Steady state (Richardson equation).** After some time the profile is a straight line:

$$J_{steady} = (1-\theta)\,\frac{P}{L}\left(\sqrt{p_f}-\sqrt{p_p}\right)$$

**Time lag.** This is the typical delay before H₂ comes out. The outflow is about
99.4 % of steady after 3.5 time lags.

$$t_{lag} = \frac{L^2}{6D}$$

So double thickness gives half the flux and four times the delay.

## 4. Iron data

$$P = P_0\, e^{-E_P/RT} \qquad S = S_0\, e^{-E_S/RT} \qquad D = P/S$$

| | Pre-factor | Energy |
|---|---|---|
| $P$ | 2.513 × 10⁻⁸ mol/(m·s·Pa^0.5) | 31.69 kJ/mol |
| $S$ | 0.1801 mol/(m³·Pa^0.5) | 23.66 kJ/mol |
| $D$ (from $P/S$) | 1.395 × 10⁻⁷ m²/s | 8.03 kJ/mol |

Measured for pure iron at 500–900 K (227–627 °C) and 0.01–0.7 MPa. Source: Gadgeel
and Johnson, listed in the
[Sandia Technical Reference 1100, Table 2.1](https://www.sandia.gov/app/uploads/sites/158/2021/12/1100TechRef_FeCMn.pdf).
The table uses MPa^0.5; values here are divided by 1000 to get Pa^0.5.

**Palladium.** $P_0$ = 1.92 × 10⁻⁷ mol/(m·s·Pa^0.5), $E_P$ = 13.81 kJ/mol, measured at
623–1173 K and up to 27.6 bar (Morreale et al., J. Membr. Sci., 2003, fit with exponent
0.5). $D_0$ = 2.40 × 10⁻⁷ m²/s, $E_D$ = 21.6 kJ/mol (Hagi, Mater. Trans. JIM 31, 1990,
842), measured at 278–333 K and extrapolated. $S = P/D$ gives $S_0$ = 0.8 and
$E_S$ = −7.79 kJ/mol. The steady flux depends only on $P$; the time lag depends on $D$.

**Custom material.** Enter $D_0$, $E_D$, $S_0$ and $E_S$. For a constant value, set the
energy to 0. $S$ counts H₂ molecules: if your source counts H atoms, divide by 2.

## 5. Numerical solution

The thickness is cut into $N = 100$ equal steps, $\Delta x = L/N$. Time uses the
implicit (backward Euler) method, which is stable for any step size. For each inner
point $i$, going from time $n$ to $n+1$:

$$-a\,c_{i-1}^{n+1} + (1+2a)\,c_i^{n+1} - a\,c_{i+1}^{n+1} = c_i^{n},
\qquad a = \frac{D\,\Delta t}{\Delta x^2}$$

The time step is $\Delta t = t_{lag}/120$. This keeps $a$ constant, so the matrix is
inverted only once. The outgoing flux is

$$J_{out} = (1-\theta)\,D\,\frac{c_{N-1}-c_N}{\Delta x}$$

**Checks** in `test_model.py`: the steady flux, the time lag, and the exact solution

$$\frac{J_{out}}{J_{steady}} = 1 + 2\sum_{n=1}^{\infty} (-1)^n
\exp\left(-\frac{n^2\pi^2 D t}{L^2}\right)$$

## 6. Worked example

500 °C (773.15 K), $L$ = 100 µm, feed 10 bar with 50 % H₂, permeate 1 bar, $\theta = 0$.

- $p_f$ = 5 bar = 500 000 Pa, $p_p$ = 100 000 Pa
- $P$ = 1.82 × 10⁻¹⁰, $S$ = 4.54 × 10⁻³, $D$ = 4.00 × 10⁻⁸ (units as above)
- Surface concentrations: 3.21 and 1.44 mol/m³
- $J_{steady}$ = 1.82 × 10⁻¹⁰ × (707.1 − 316.2) / 10⁻⁴ = **7.1 × 10⁻⁴ mol/(m²·s)**
- In gas volume: 7.1 × 10⁻⁴ × 0.022414 × 3600 = **0.057 Nm³/(m²·h)**
- $t_{lag}$ = (10⁻⁴)² / (6 × 4.00 × 10⁻⁸) = **0.042 s**

## 7. Limits

- No leaks or pinholes, so the permeate is always 100 % H₂.
- The feed composition stays constant; H₂ is not used up along the sheet.
- Uniform temperature and ideal gases.
- No slow surface reactions. Very thin sheets or dirty surfaces give less flux than calculated.
- No trapping of H at defects. This matters mostly at low temperature, where the real
  delay is longer.
- The effect of CO, CO₂, CH₄, H₂O and H₂S on the iron is not calculated. The oxidation
  and sulfide warnings use approximate thermodynamics and do not change the flux.
- Outside the data range in section 4, results are extrapolated.
