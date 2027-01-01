// Illustrative animation, ported from MembraneView in app.py.
// Positions are fractions of the canvas size.
export const COLORS = { H2: "#2f80ed", N2: "#8a8f98", CO2: "#c0563b", CO: "#e39a2d",
                        CH4: "#3b9c6b", H2O: "#38b6c9", H2S: "#b59b00" };
const X0 = 0.40, X1 = 0.62, N_FEED = 70, SECONDS_PER_LAG = 4;
const uniform = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
const gauss = s => s * Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());

function molecule(gas, x = uniform(0.02, X0 - 0.03), y = uniform(0.14, 0.92),
                  vx = (Math.random() < 0.5 ? -1 : 1) * uniform(0.04, 0.12)) {
  return { gas, x, y, vx, vy: uniform(-0.12, 0.12) };
}

export class MembraneView {
  constructor(canvas) { this.canvas = canvas; this.reset({}); }

  reset(fractions) {
    this.feed = []; this.atoms = []; this.perm = []; this.pending = 0; this.arrived = [];
    for (const [gas, f] of Object.entries(fractions)) {
      const want = f > 0 ? Math.max(1, Math.round(f * N_FEED)) : 0;
      for (let i = 0; i < want; i++) this.feed.push(molecule(gas));
    }
  }

  advance(dt, speed, fluxIn, steady) {
    for (const m of [...this.feed, ...this.perm]) {
      m.x += m.vx * dt; m.y += m.vy * dt;
      if (m.y <= 0.14 || m.y >= 0.92) { m.y = clamp(m.y, 0.14, 0.92); m.vy = -m.vy; }
    }
    for (const m of this.feed)
      if (m.x <= 0.02 || m.x >= X0 - 0.02) { m.x = clamp(m.x, 0.02, X0 - 0.02); m.vx = -m.vx; }
    this.perm = this.perm.filter(m => m.x < 1.02);

    if (steady > 0) this.pending += 3 * clamp(fluxIn / steady, 0, 3) * speed * dt;
    for (; this.pending >= 1; this.pending--) {
      const h2 = this.feed.filter(m => m.gas === "H2");
      if (!h2.length || this.atoms.length > 200) continue;
      const hit = h2.reduce((a, b) => b.x > a.x ? b : a);     // the H2 closest to the metal
      this.atoms.push([X0, hit.y - 0.012], [X0, hit.y + 0.012]);
      this.feed.splice(this.feed.indexOf(hit), 1, molecule("H2", 0.02, undefined, 0.1));
    }

    const drift = (X1 - X0) / SECONDS_PER_LAG * speed, jitter = 0.03 * Math.sqrt(speed * dt);
    const inside = [];
    for (const [ax, ay] of this.atoms) {
      const x = Math.max(X0, ax + drift * dt + gauss(jitter)), y = clamp(ay + gauss(jitter), 0.14, 0.92);
      if (x >= X1) this.arrived.push(y); else inside.push([x, y]);
    }
    this.atoms = inside;
    while (this.arrived.length >= 2)                           // two H atoms recombine
      this.perm.push(molecule("H2", X1 + 0.02, (this.arrived.pop() + this.arrived.pop()) / 2, uniform(0.06, 0.12)));
  }

  draw(c, titles) {
    const cv = this.canvas, w = cv.clientWidth, h = cv.clientHeight, dpr = window.devicePixelRatio || 1;
    if (!w) return;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    }
    const g = cv.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = "#fff"; g.fillRect(0, 0, w, h);

    const x0 = X0 * w, sw = (X1 - X0) * w, top = 0.11 * h, sh = 0.84 * h;
    const max = Math.max(...c, 1e-12), grad = g.createLinearGradient(x0, 0, x0 + sw, 0);
    for (let i = 0; i < c.length; i += 5) {
      const f = c[i] / max;
      grad.addColorStop(i / (c.length - 1), `rgb(${214 - 150 * f},${218 - 90 * f},${224 + 6 * f})`);
    }
    g.fillStyle = grad; g.fillRect(x0, top, sw, sh);
    g.fillStyle = "rgba(60,66,76,.27)";
    for (let j = 0; j < Math.floor(sh / 20); j++) for (let i = 0; i < Math.floor(sw / 20); i++)
      disc(g, x0 + (i + .5) * 20 + (j % 2) * 10 - 5, top + (j + .5) * 20, 4.5);

    g.strokeStyle = "#fff"; g.lineWidth = 1;
    for (const m of [...this.feed, ...this.perm]) {
      g.fillStyle = COLORS[m.gas];
      if (m.gas === "H2") { disc(g, m.x * w - 3, m.y * h, 4, true); disc(g, m.x * w + 3, m.y * h, 4, true); }
      else disc(g, m.x * w, m.y * h, 7, true);
    }
    g.fillStyle = "#123f86";
    for (const [x, y] of this.atoms) disc(g, x * w, y * h, 3.6, true);

    g.fillStyle = "#222831"; g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `600 ${w < 600 ? 11 : 13}px system-ui, sans-serif`;
    [[0, X0], [X0, X1], [X1, 1]].forEach(([a, b], i) => {
      // On narrow screens the value goes on a second line.
      const parts = w < 600 ? titles[i] : [titles[i].join(", ")];
      parts.forEach((t, r) => g.fillText(t, (a + b) / 2 * w, 0.055 * h + (r - (parts.length - 1) / 2) * 13, (b - a) * w - 4));
    });
  }
}

function disc(g, x, y, r, ring) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); if (ring) g.stroke(); }
