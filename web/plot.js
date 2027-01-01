// Small canvas chart: lines, points or bars, one y axis, hover readout.
const INK = "#333", SOFT = "#5b6470", GRID = "#e6e8ec";

function niceTicks(lo, hi, count) {
  const raw = (hi - lo) / Math.max(1, count), mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find(m => m * mag >= raw * 0.999) * mag, out = [];
  for (let i = Math.ceil(lo / step - 1e-9); i * step <= hi + step * 1e-9; i++) out.push(i * step);
  return out;
}

export function short(v, digits = 4) {
  if (!v) return "0";
  const a = Math.abs(v);
  return a < 1e-3 || a >= 1e6
    ? v.toExponential(digits - 1).replace(/\.?0+e/, "e").replace("e+", "e")
    : String(Number(v.toPrecision(digits)));
}

export class Plot {
  // spec: {title, xlabel, ylabel, series:[{name,x,y,color,dash,kind}], xrange, yrange, log, hline}
  constructor(root, onClose) {
    this.root = root;
    root.innerHTML = `<header><span></span></header><div class="legend"></div><canvas role="img"></canvas>`;
    this.title = root.querySelector("span");
    this.legend = root.querySelector(".legend");
    this.canvas = root.querySelector("canvas");
    if (onClose) {
      const b = document.createElement("button");
      b.textContent = "✕";
      b.setAttribute("aria-label", "Close diagram");
      b.onclick = () => { this.observer.disconnect(); root.remove(); onClose(); };
      root.querySelector("header").append(b);
    }
    this.canvas.addEventListener("pointermove", e => { this.mouse = [e.offsetX, e.offsetY]; this.draw(); });
    this.canvas.addEventListener("pointerleave", () => { this.mouse = null; this.draw(); });
    this.observer = new ResizeObserver(() => this.draw());
    this.observer.observe(this.canvas);
  }

  set(spec) {
    this.spec = spec;
    this.title.textContent = spec.title;
    this.canvas.setAttribute("aria-label", `${spec.title}: ${spec.ylabel} against ${spec.xlabel}`);
    const names = spec.series.filter(s => s.name);
    const key = names.map(s => s.name).join("|");
    if (key !== this.key) {
      this.key = key;
      this.legend.replaceChildren(...names.map(s => {
        const el = document.createElement("span"), k = document.createElement("span");
        k.className = "key";
        k.style.borderColor = s.color;
        k.style.borderTopStyle = s.dash ? "dashed" : "solid";
        el.append(k, s.name);
        return el;
      }));
    }
    this.draw();
  }

  draw() {
    const s = this.spec, cv = this.canvas, w = cv.clientWidth, h = cv.clientHeight;
    if (!s || !w) return;
    const dpr = window.devicePixelRatio || 1;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    }
    const g = cv.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    g.font = "12px system-ui, sans-serif";

    const bars = s.series[0].kind === "Bars";
    const tx = s.log ? Math.log10 : v => v;
    const range = (key, fixed, f) => {
      if (fixed) return fixed;
      let lo = Infinity, hi = -Infinity;
      for (const q of s.series) for (const v of q[key]) { lo = Math.min(lo, f(v)); hi = Math.max(hi, f(v)); }
      if (lo > hi) return [0, 1];
      if (bars) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
      if (hi - lo <= 1e-9 * Math.max(Math.abs(hi), Math.abs(lo))) { const p = Math.abs(hi) * 0.1 || 1; lo -= p; hi += p; }
      const pad = (hi - lo) * 0.04;
      return [lo - pad, hi + pad];
    };
    const n = s.series[0].x.length;
    const [x0, x1] = bars ? [-0.6, Math.max(n, 1) - 0.4] : range("x", s.xrange, tx);
    const [y0, y1] = range("y", s.yrange, v => v);

    const yt = niceTicks(y0, y1, 5), yText = yt.map(v => short(v));
    const L = Math.max(...yText.map(t => g.measureText(t).width), 10) + 12, R = w - 10, T = 22, B = h - 40;
    const X = v => L + (v - x0) / (x1 - x0) * (R - L), Y = v => B - (v - y0) / (y1 - y0) * (B - T);

    let xt;
    if (bars) {
      const every = Math.ceil(n * 44 / (R - L));
      xt = s.series[0].x.map((v, i) => [i, short(v, 3)]).filter((_, i) => i % every === 0);
    } else if (s.log) {
      xt = [];
      for (let e = Math.floor(x0); e <= x1; e++) for (const m of [1, 2, 5]) {
        const p = Math.log10(m * 10 ** e);
        if (p >= x0 && p <= x1) xt.push([p, short(m * 10 ** e)]);
      }
    } else xt = niceTicks(x0, x1, (R - L) / 45).map(v => [v, short(v)]);

    g.strokeStyle = GRID; g.fillStyle = SOFT; g.lineWidth = 1;
    g.textAlign = "right"; g.textBaseline = "middle";
    yt.forEach((v, i) => { line(g, L, Y(v), R, Y(v)); g.fillText(yText[i], L - 6, Y(v)); });
    g.textAlign = "center"; g.textBaseline = "top";
    let last = -Infinity;
    for (const [v, t] of xt) {
      const half = g.measureText(t).width / 2;
      if (!bars) line(g, X(v), T, X(v), B);
      if (X(v) - half > last + 5) { g.fillText(t, X(v), B + 5); last = X(v) + half; }
    }
    g.fillStyle = INK;
    g.fillText(s.xlabel, (L + R) / 2, h - 16);
    g.textAlign = "left";
    g.fillText(s.ylabel, 2, 2);

    g.save();
    g.beginPath(); g.rect(L, T - 1, R - L, B - T + 2); g.clip();
    for (const q of s.series) {
      if (q.kind === "Bars") {
        g.fillStyle = q.color;
        const bw = Math.max(1, (X(1) - X(0)) * 0.7);
        q.y.forEach((v, i) => { const a = Y(Math.max(v, 0)), b = Y(Math.min(v, 0)); g.fillRect(X(i) - bw / 2, a, bw, b - a); });
        continue;
      }
      if (q.kind !== "Points") {
        g.strokeStyle = q.color; g.lineWidth = q.dash ? 1.5 : 2.2; g.setLineDash(q.dash ? [6, 4] : []);
        g.beginPath();
        q.x.forEach((v, i) => g.lineTo(X(tx(v)), Y(q.y[i])));
        g.stroke(); g.setLineDash([]);
      }
      if (q.kind === "Points" || q.kind === "Line + points")
        q.x.forEach((v, i) => dot(g, X(tx(v)), Y(q.y[i]), "#d9730d"));
    }
    if (s.hline !== undefined) {
      g.strokeStyle = "#777"; g.lineWidth = 1.5; g.setLineDash([6, 4]);
      line(g, L, Y(s.hline), R, Y(s.hline)); g.setLineDash([]);
    }
    g.restore();
    g.strokeStyle = "#9aa1ab"; g.lineWidth = 1;
    line(g, L, T, L, B); line(g, L, B, R, B);
    if (this.mouse && n) this.hover(g, s, { L, R, T, B, X, Y, tx, bars, x0, x1 });
  }

  hover(g, s, { L, R, T, B, X, Y, tx, bars, x0, x1 }) {
    const [mx, my] = this.mouse;
    if (mx < L || mx > R || my < T || my > B) return;
    const at = x0 + (mx - L) / (R - L) * (x1 - x0);
    const near = q => {
      let best = 0, d = Infinity;
      for (let i = 0; i < q.x.length; i++) {
        const e = Math.abs((bars ? i : tx(q.x[i])) - at);
        if (e < d) { d = e; best = i; }
      }
      return best;
    };
    const main = s.series[0], i = near(main), px = X(bars ? i : tx(main.x[i]));
    const rows = [`${s.xlabel}: ${short(main.x[i])}`];
    g.strokeStyle = "#9aa1ab"; g.lineWidth = 1;
    if (!bars) line(g, px, T, px, B);
    for (const q of s.series) {
      if (q.nohover || !q.x.length) continue;
      const j = near(q);
      rows.push(`${q.name || s.ylabel}: ${short(q.y[j])}`);
      const py = Y(q.y[j]);
      if (!bars && py >= T && py <= B) dot(g, X(tx(q.x[j])), py, q.color);
    }
    const bw = Math.max(...rows.map(t => g.measureText(t).width)) + 14, bh = rows.length * 17 + 8;
    const bx = Math.max(0, px + 10 + bw > R ? px - 10 - bw : px + 10), by = Math.max(T, Math.min(my - bh / 2, B - bh));
    g.fillStyle = "#fffffff2"; g.strokeStyle = "#b9c0c9";
    g.beginPath(); g.rect(bx, by, bw, bh); g.fill(); g.stroke();
    g.fillStyle = INK; g.textAlign = "left"; g.textBaseline = "top";
    rows.forEach((t, r) => g.fillText(t, bx + 7, by + 6 + r * 17));
  }
}

function line(g, a, b, c, d) { g.beginPath(); g.moveTo(a, b); g.lineTo(c, d); g.stroke(); }
function dot(g, x, y, color) {
  g.fillStyle = color; g.strokeStyle = "#fff"; g.lineWidth = 1.5;
  g.beginPath(); g.arc(x, y, 4.5, 0, 7); g.fill(); g.stroke();
}
