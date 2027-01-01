# H₂ separation through a metal membrane

    .venv/bin/python app.py            # start the GUI
    .venv/bin/python -m pytest -q      # check the model

`model.py` holds the physics, `app.py` the main window, `diagram.py` the
"New diagram…" button (choose x, y and graph type). The equations are explained in [MODEL.md](MODEL.md).

## Web version

    web/build.sh                                  # collect the static site in dist/
    python3 -m http.server -d dist 8000           # try it on http://localhost:8000

The page runs the same `model.py`, `units.py` and `sweeps.py` in the visitor's browser
with [Pyodide](https://pyodide.org), loaded from the jsDelivr CDN. The server only
delivers files, so copy `dist/` to any web server, in any folder.

## Model

**Model:** flat metal sheet, Sieverts' law at both faces, 1D Fick diffusion inside.
The sheet starts in equilibrium with the permeate; the feed opens at t = 0.

**Units:** choose a unit system or single units under "Settings…" (`units.py`,
`settings.py`). The choice is remembered. The model and the CSV export stay in SI.

**Material:** iron, palladium, or your own D₀, E_D, S₀ and E_S.

**Iron data:** pure iron, 500–900 K, 0.01–0.7 MPa (Gadgeel & Johnson, tabulated in
[Sandia Technical Reference 1100, Table 2.1](https://www.sandia.gov/app/uploads/sites/158/2021/12/1100TechRef_FeCMn.pdf)).

**Assumptions**
- Only H₂ passes; the metal is dense and has no pinholes or leaks.
- Other gases only dilute H₂. Surface poisoning is the manual "Blocked surface" setting.
- Feed composition is constant (large feed flow, no depletion along the sheet).
- Ideal gases, no hydrogen trapping, no slow surface reactions.
- Oxidation and sulfide warnings use approximate thermodynamics: indicators only.
