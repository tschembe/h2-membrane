// Web front end. All physics and unit conversion data come from the Python files
// (model.py, units.py, sweeps.py), which Pyodide runs in the browser.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";
import { Plot } from "./plot.js";
import { COLORS, MembraneView } from "./view.js";

const LABELS = { H2: "H₂", N2: "N₂", CO2: "CO₂", CO: "CO", CH4: "CH₄", H2O: "H₂O", H2S: "H₂S" };
const TICK = 1 / 30, STORE = "h2-membrane-units", CUSTOM = "Custom…", MIXED = "Own selection";
const BLUE = "#2f80ed", ORANGE = "#d9730d", GREY = "#777";
const $ = id => document.getElementById(id);

async function start() {
  const py = await loadPyodide();
  await py.loadPackage("numpy");
  await Promise.all(["units.py", "model.py", "sweeps.py", "bridge.py"].map(async f => {
    const r = await fetch(f, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${f}: HTTP ${r.status}`);
    py.FS.writeFile(f, await r.text());
  }));
  run(py.runPython("from bridge import bridge; bridge"));
}

function run(py) {
  const info = JSON.parse(py.setup());
  let units, out, frame, hist = [], running = true;
  const diagrams = new Set();
  const state = { ...info.defaults, area: 1, feed: { ...info.feed }, material: { ...info.materials[0], preset: 0 } };

  const show = (q, si) => (si - units[q].offset) / units[q].factor;
  const toSI = (q, v) => v * units[q].factor + units[q].offset;
  const unit = q => units[q].name;
  const parse = t => t.trim() === "" ? NaN : Number(t.trim().replace(",", "."));

  function applyUnits(chosen) {
    const r = JSON.parse(py.set_units(JSON.stringify(chosen)));
    units = r.scales;
    return r;
  }
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE)) || {}; } catch { /* unreadable: use defaults */ }
  let chosen = applyUnits(saved).chosen;

  // ---- inputs ------------------------------------------------------------
  function row(parent, label, control, unitLabel) {
    const el = document.createElement("label"), name = document.createElement("span");
    el.className = "row"; name.textContent = label;
    el.append(name, control);
    if (unitLabel) { unitLabel.className = "unit"; el.append(unitLabel); }
    parent.append(el);
  }
  function options(select, names) { select.replaceChildren(...names.map(n => new Option(n, n))); }

  const fields = [["Temperature", "T", "Temperature", 373.15, 1173.15],
    ["Feed pressure", "p_feed", "Pressure", 1e5, 50e5],
    ["Permeate pressure", "p_perm", "Pressure", 1e3, 10e5],
    ["Thickness", "thickness", "Thickness", 10e-6, 5e-3],
    ["Membrane area", "area", "Area", 0.01, 100],
    ["Blocked surface", "blocked", "Fraction", 0, 0.99, 5]].map(([label, key, q, lo, hi, step]) => {
    const box = document.createElement("input"), u = document.createElement("span");
    box.inputMode = "decimal"; box.id = "in-" + key;
    row($("conditions"), label, box, u);
    const text = () => py.number(show(q, state[key]), 6);
    const render = () => {
      box.value = text(); u.textContent = unit(q);
      box.title = `${py.number(show(q, lo), 4)} to ${py.number(show(q, hi), 4)} ${unit(q)}`
        + (key === "blocked" ? ". Your own assumption for CO, H₂S, H₂O or oxide covering part of the feed surface. Lowers the flux in proportion." : "");
    };
    const commit = v => {
      if (Number.isFinite(v) && py.number(v, 6) !== text()) {
        state[key] = Math.min(Math.max(toSI(q, v), lo), hi);
        update();
      }
      render();
    };
    box.addEventListener("change", () => commit(parse(box.value)));
    box.addEventListener("keydown", e => {
      const dir = { ArrowUp: 1, ArrowDown: -1 }[e.key];
      if (!dir) return;
      e.preventDefault();
      const v = parse(box.value);
      if (Number.isFinite(v)) commit(v + dir * (step || 10 ** (v ? Math.floor(Math.log10(Math.abs(v))) - 1 : -1)));
    });
    return render;
  });

  const matInputs = [["D₀", "D0", "Diffusivity", 1e-15, 1], ["E_D", "E_D", "Energy", -200e3, 200e3],
    ["S₀", "S0", "Solubility", 1e-12, 1e6], ["E_S", "E_S", "Energy", -200e3, 200e3]].map(([label, key, q, lo, hi]) => {
    const box = document.createElement("input"), u = document.createElement("span");
    box.inputMode = "text"; box.id = "mat-" + key;
    row($("material-fields"), label, box, u);
    const text = () => String(Number(show(q, state.material[key]).toPrecision(6)));
    const valid = () => {
      const v = parse(box.value), a = show(q, lo), b = show(q, hi), tol = 1e-9;
      return v >= a - Math.abs(a) * tol && v <= b + Math.abs(b) * tol;
    };
    box.addEventListener("input", () => box.classList.toggle("bad", !valid()));
    box.addEventListener("change", () => {
      if (!valid() || parse(box.value) === Number(text())) return;
      custom({ [key]: toSI(q, parse(box.value)) });
    });
    return () => {
      box.value = text(); u.textContent = unit(q); box.classList.remove("bad");
      box.title = `Allowed: ${py.number(show(q, lo), 4)} to ${py.number(show(q, hi), 4)}. Numbers like 2.4e-7 also work.`;
    };
  });
  // Any edit makes it a custom material: the measured ranges and notes no longer apply.
  function custom(change) {
    const { preset, ...m } = state.material;
    if (preset != null && !change.name) m.name = "Custom";
    state.material = { ...m, ...change };
    renderMaterial(); update();
  }
  function renderMaterial() {
    $("material").value = state.material.preset != null ? state.material.name : CUSTOM;
    $("material-name").value = state.material.name;
    matInputs.forEach(f => f());
  }
  options($("material"), [...info.materials.map(m => m.name), CUSTOM]);
  $("material").onchange = e => {
    const i = e.target.selectedIndex;
    if (i >= info.materials.length) return custom({ name: "Custom" });
    state.material = { ...info.materials[i], preset: i };
    renderMaterial(); update();
  };
  $("material-name").onchange = e => {
    const name = e.target.value.trim() || "Custom";
    if (name !== state.material.name) custom({ name }); else renderMaterial();
  };

  const percent = {};
  for (const g of info.gases) {
    const box = document.createElement("input");
    Object.assign(box, { type: "number", min: 0, max: 100, step: "any", value: state.feed[g], id: "gas-" + g });
    percent[g] = document.createElement("span");
    row($("feed"), LABELS[g], box, percent[g]);
    percent[g].style.cssText = "width:64px;text-align:right";
    box.addEventListener("change", () => {
      const v = box.valueAsNumber;
      if (Number.isFinite(v)) state.feed[g] = Math.round(Math.min(Math.max(v, 0), 100) * 100) / 100;
      box.value = state.feed[g];
      update();
    });
    const item = document.createElement("span"), d = document.createElement("span");
    d.className = "dot"; d.style.background = COLORS[g];
    item.append(d, LABELS[g]);
    $("gas-legend").append(item);
  }
  $("gas-legend").insertAdjacentHTML("beforeend",
    `<span><span class="dot" style="background:#123f86;width:8px;height:8px"></span>H atom in metal</span>
     <span style="color:var(--soft)">(animation is illustrative, not to scale)</span>`);

  // ---- output ------------------------------------------------------------
  const view = new MembraneView($("view"));
  const plotC = new Plot($("p-c")), plotJ = new Plot($("p-j")), plotT = new Plot($("p-t"));
  const cells = [];

  function update() {
    out = JSON.parse(py.update(JSON.stringify(state)));
    for (const g of info.gases) percent[g].textContent = out.percent[g];
    $("warnings").replaceChildren(...out.warnings.map(w => {
      const p = document.createElement("p"); p.textContent = "⚠ " + w; return p;
    }));
    plotT.set({
      title: "Steady flux vs temperature", xlabel: `Temperature (${unit("Temperature")})`, ylabel: unit("H₂ flux"),
      series: [{ x: out.curve_T.map(v => show("Temperature", v)), y: out.curve_J.map(v => show("H₂ flux", v)), color: BLUE },
        { x: [show("Temperature", state.T)], y: [show("H₂ flux", out.steady)], color: ORANGE, kind: "Points", nohover: true }] });
    if (out.restarted || !frame) clear();
    advance(0);
    diagrams.forEach(d => d.refresh());
  }
  function clear() { hist = []; view.reset(out.fraction); }

  function advance(steps) {
    frame = JSON.parse(py.frame(steps));
    hist.push(...frame.rows);
    if (hist.length > info.max_history) hist.splice(0, hist.length - info.max_history);
  }

  function refresh() {
    const L = show("Thickness", state.thickness), C = v => show("Concentration", v), J = v => show("H₂ flux", v);
    const time = hist.map(r => show("Time", r[0])), lag = show("Time", out.time_lag), t0 = time[0] ?? 0;
    plotC.set({
      title: "H₂ dissolved in the membrane", xlabel: `Depth (${unit("Thickness")})`, ylabel: unit("Concentration"),
      series: [{ name: "now", x: frame.c.map((_, i) => i / (frame.c.length - 1) * L), y: frame.c.map(C), color: BLUE },
        { name: "steady state", x: [0, L], y: [C(out.c_feed), C(out.c_perm)], color: GREY, dash: true, nohover: true }] });
    // The inflow spikes at t = 0; keep the steady value readable.
    const top = 3 * J(out.steady);
    plotJ.set({
      title: "Flux over time", xlabel: `Time (${unit("Time")})`, ylabel: unit("H₂ flux"),
      xrange: [t0, Math.max(time.at(-1) ?? 0, t0 + 5 * lag)],
      yrange: [Math.min(0, top) * 1.03, (Math.max(0, top) || (top < 0 ? -top * 0.03 : 1)) * 1.03],
      hline: J(out.steady),
      series: [{ name: "into membrane", x: time, y: hist.map(r => J(r[1])), color: ORANGE },
        { name: "out to permeate", x: time, y: hist.map(r => J(r[2])), color: BLUE },
        { name: "steady state", x: [], y: [], color: GREY, dash: true }] });
    frame.results.forEach(([a, b], i) => {
      if (!cells[i]) {
        const tr = $("results").insertRow();
        if (i === 5 || i === 6) tr.className = "main";
        tr.insertCell().textContent = a; cells[i] = tr.insertCell();
      }
      cells[i].textContent = b;
    });
    diagrams.forEach(d => d.live && d.refresh());
    drawView();
  }
  function drawView() {
    view.draw(frame.c, [["Feed gas", py.text("Pressure", state.p_feed)],
      [state.material.name, py.text("Thickness", state.thickness)], ["Pure H₂", py.text("Pressure", state.p_perm)]]);
  }

  // ---- diagrams ----------------------------------------------------------
  function addDiagram(x, y, kind) {
    const card = document.createElement("section");
    card.className = "card";
    $("diagrams").append(card);
    const d = { live: x === "Time" || x === "Depth in membrane" };
    const plot = new Plot(card, () => diagrams.delete(d));
    d.refresh = () => {
      const r = JSON.parse(py.diagram(x, y, { Line: 200, Bars: 12 }[kind] || 30));
      plot.set({
        title: `${y} vs ${x}`, xlabel: `${x} (${unit(r.x_type)})`, ylabel: unit(r.y_type), log: r.log && kind !== "Bars",
        series: [{ x: r.x.map(v => show(r.x_type, v)), y: r.y.map(v => show(r.y_type, v)), color: BLUE, kind }] });
    };
    diagrams.add(d);
    d.refresh();
    card.scrollIntoView({ block: "nearest" });
  }
  const fillY = () => {
    const old = $("dy").value, names = info.diagram_x[$("dx").value];
    options($("dy"), names);
    if (names.includes(old)) $("dy").value = old;
  };
  options($("dx"), Object.keys(info.diagram_x));
  $("dx").onchange = fillY;
  fillY();
  $("new-diagram").onclick = () => { $("diagram").returnValue = ""; $("diagram").showModal(); };
  $("diagram").onclose = e => {
    if (e.target.returnValue === "ok") addDiagram($("dx").value, $("dy").value, $("dk").value);
  };

  // ---- settings ----------------------------------------------------------
  const unitBoxes = {};
  const same = (a, b) => Object.keys(info.table).every(q => a[q] === b[q]);
  const picked = () => Object.fromEntries(Object.entries(unitBoxes).map(([q, b]) => [q, b.value]));
  const markSystem = () => {
    $("system").value = Object.keys(info.systems).find(n => same(info.systems[n], picked())) || MIXED;
  };
  options($("system"), [...Object.keys(info.systems), MIXED]);
  for (const [q, names] of Object.entries(info.table)) {
    const box = unitBoxes[q] = document.createElement("select");
    options(box, names);
    box.onchange = markSystem;
    row($("unit-fields"), q, box);
  }
  const showUnits = c => { for (const q in unitBoxes) unitBoxes[q].value = c[q]; markSystem(); };
  $("system").onchange = e => { const s = info.systems[e.target.value]; if (s) showUnits(s); };
  $("open-settings").onclick = () => { showUnits(chosen); $("settings").returnValue = ""; $("settings").showModal(); };
  $("settings").onclose = e => {
    if (e.target.returnValue !== "ok") return;
    chosen = applyUnits(picked()).chosen;
    try { localStorage.setItem(STORE, JSON.stringify(chosen)); } catch { /* storage blocked: not remembered */ }
    renderInputs(); update(); refresh();
  };
  const renderInputs = () => { fields.forEach(f => f()); renderMaterial(); };

  // ---- simulation --------------------------------------------------------
  $("speed").oninput = e => { $("speed-text").textContent = e.target.value + " ×"; };
  $("play").onclick = e => { running = !running; e.target.textContent = running ? "Pause" : "Continue"; };
  $("restart").onclick = () => { py.restart(); clear(); advance(0); diagrams.forEach(d => d.live && d.refresh()); refresh(); };
  $("export").onclick = () => {          // always SI
    const text = [["time_s", "flux_in_mol_m2_s", "flux_out_mol_m2_s"], ...hist].map(r => r.join(",")).join("\r\n") + "\r\n";
    const a = document.createElement("a"), url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
    a.href = url; a.download = "flux.csv"; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  renderInputs();
  $("loading").hidden = true;
  $("app").hidden = false;
  update();
  refresh();

  let last = performance.now(), debt = 0, shown = frame;
  requestAnimationFrame(function loop(now) {
    requestAnimationFrame(loop);
    debt = Math.min(debt + (now - last) / 1000, 3 * TICK);   // do not catch up after a hidden tab
    last = now;
    const ticks = Math.floor(debt / TICK + 1e-6);
    debt -= ticks * TICK;
    if (running && ticks) {
      const speed = Number($("speed").value);
      advance(ticks * speed);            // one model step per tick: 4 s per time lag
      view.advance(ticks * TICK, speed, frame.flux_in, out.steady);
    }
    if (frame !== shown) { shown = frame; refresh(); }
  });
  new ResizeObserver(drawView).observe($("view"));
}

start().catch(e => {
  console.error(e);
  $("loading").hidden = false; $("app").hidden = true;
  $("status").textContent = "The model could not be loaded: " + e.message;
});
