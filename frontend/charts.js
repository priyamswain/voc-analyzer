/* Tiny dependency-free SVG charts (no CDN, works offline, light on an old laptop). */
const Charts = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const C = { pos: "#2a9d6f", neu: "#a3adb8", neg: "#d1495b", ink: "#1d2730", muted: "#6b7785", grid: "#e7ebef", accent: "#1f5f8b" };

  function svg(el, h) {
    el.innerHTML = "";
    const w = Math.max(320, Math.floor(el.clientWidth || 600));
    const s = document.createElementNS(NS, "svg");
    s.setAttribute("viewBox", `0 0 ${w} ${h}`);
    s.setAttribute("width", "100%");
    s.setAttribute("role", "img");
    el.appendChild(s);
    return { s, w, h };
  }
  function n(tag, attrs = {}, parent, text) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  const tip = (e, t) => { n("title", {}, e, t); return e; };
  const fmt = (v, d = 1) => (v === null || v === undefined || isNaN(v) ? "–" : (+v).toFixed(d).replace(/\.0+$/, ""));
  const trunc = (s, k) => (String(s).length > k ? String(s).slice(0, k - 1) + "…" : String(s));
  function empty(el, msg = "Not enough data for this chart") { el.innerHTML = `<div class="chart-empty">${msg}</div>`; }

  // diverging colour for a -1..1 (or -100..100) score
  function scoreColor(v, scale = 1) {
    if (v === null || v === undefined) return "#f1f3f5";
    const t = Math.max(-1, Math.min(1, v / scale));
    const mix = (a, b, k) => Math.round(a + (b - a) * k);
    const [r1, g1, b1] = t >= 0 ? [247, 248, 249] : [247, 248, 249];
    const [r2, g2, b2] = t >= 0 ? [42, 157, 111] : [209, 73, 91];
    const k = Math.abs(t);
    return `rgb(${mix(r1, r2, k)},${mix(g1, g2, k)},${mix(b1, b2, k)})`;
  }

  function donut(el, items, center = "", sub = "") {
    const total = items.reduce((a, b) => a + b.value, 0);
    if (!total) return empty(el);
    const { s, w, h } = svg(el, 220);
    const cx = Math.min(w / 2, 130), cy = 110, R = 92, r = 60;
    let a0 = -Math.PI / 2;
    items.forEach((it) => {
      if (!it.value) return;
      const a1 = a0 + (it.value / total) * Math.PI * 2 - 1e-6;
      const big = a1 - a0 > Math.PI ? 1 : 0;
      const p = (rad, ang) => `${cx + rad * Math.cos(ang)},${cy + rad * Math.sin(ang)}`;
      const d = `M${p(R, a0)} A${R},${R} 0 ${big} 1 ${p(R, a1)} L${p(r, a1)} A${r},${r} 0 ${big} 0 ${p(r, a0)}Z`;
      tip(n("path", { d, fill: it.color }, s), `${it.label}: ${it.value} (${fmt((it.value / total) * 100)}%)`);
      a0 = a1;
    });
    n("text", { x: cx, y: cy + 2, "text-anchor": "middle", class: "c-big" }, s, center);
    n("text", { x: cx, y: cy + 22, "text-anchor": "middle", class: "c-muted" }, s, sub);
    const lx = cx + R + 28;
    items.forEach((it, i) => {
      const y = 70 + i * 32;
      n("rect", { x: lx, y: y - 11, width: 12, height: 12, rx: 3, fill: it.color }, s);
      n("text", { x: lx + 20, y, class: "c-lbl" }, s, it.label);
      n("text", { x: lx + 20, y: y + 15, class: "c-muted" }, s, `${it.value.toLocaleString()} · ${fmt((it.value / total) * 100)}%`);
    });
  }

  function vbars(el, items, opts = {}) {
    if (!items.length) return empty(el);
    const { s, w, h } = svg(el, opts.height || 220);
    const m = { t: 14, r: 10, b: 30, l: 40 };
    const raw = Math.max(...items.map((d) => d.value)) || 1;
    const ticks = raw < 4 ? raw : 4;                    // integer ticks for small counts
    const max = Math.ceil(raw / ticks) * ticks;
    const bw = (w - m.l - m.r) / items.length;
    const every = Math.ceil(46 / bw);                   // thin out x labels when bars are narrow
    axisY(s, m, w, h, 0, max, (v) => fmt(v, 0), ticks);
    items.forEach((d, i) => {
      const bh = ((h - m.t - m.b) * d.value) / max;
      const x = m.l + i * bw + bw * 0.15;
      tip(n("rect", { x, y: h - m.b - bh, width: bw * 0.7, height: Math.max(bh, 0.5), rx: 3, fill: d.color || C.accent }, s),
        `${d.label}: ${d.value.toLocaleString()}`);
      if (i % every === 0) n("text", { x: x + bw * 0.35, y: h - m.b + 16, "text-anchor": "middle", class: "c-muted" }, s, trunc(d.label, 10));
    });
  }

  function axisY(s, m, w, h, min, max, f, ticks = 4) {
    for (let i = 0; i <= ticks; i++) {
      const v = min + ((max - min) * i) / ticks;
      const y = h - m.b - ((h - m.t - m.b) * i) / ticks;
      n("line", { x1: m.l, x2: w - m.r, y1: y, y2: y, stroke: C.grid }, s);
      n("text", { x: m.l - 6, y: y + 4, "text-anchor": "end", class: "c-muted" }, s, f(v));
    }
  }

  // rows: [{label, parts:[{name, value, color}], note}]  values are percentages summing ~100
  function stackedH(el, rows, opts = {}) {
    if (!rows.length) return empty(el);
    const rh = 30, labelW = Math.min(170, (el.clientWidth || 600) * 0.32), noteW = 70;
    const { s, w } = svg(el, rows.length * rh + 30);
    const bwTotal = w - labelW - noteW - 10;
    rows.forEach((r, i) => {
      const y = 8 + i * rh;
      const g = n("g", { class: opts.onClick ? "clickable" : "" }, s);
      n("text", { x: labelW - 8, y: y + 15, "text-anchor": "end", class: "c-lbl" }, g, trunc(r.label, 24));
      let x = labelW;
      r.parts.forEach((p) => {
        const bw = (bwTotal * Math.max(0, p.value)) / 100;
        tip(n("rect", { x, y, width: Math.max(bw, 0), height: rh - 10, fill: p.color }, g), `${r.label} · ${p.name}: ${fmt(p.value)}%`);
        if (bw > 30) n("text", { x: x + bw / 2, y: y + 15, "text-anchor": "middle", class: "c-in" }, g, `${Math.round(p.value)}%`);
        x += bw;
      });
      if (r.note !== undefined) n("text", { x: w - noteW + 6, y: y + 15, class: "c-muted" }, g, r.note);
      if (opts.onClick) g.addEventListener("click", () => opts.onClick(r.label));
    });
    const ly = rows.length * rh + 22;
    let lx = labelW;
    (rows[0].parts || []).forEach((p) => {
      n("rect", { x: lx, y: ly - 10, width: 10, height: 10, rx: 2, fill: p.color }, s);
      n("text", { x: lx + 15, y: ly, class: "c-muted" }, s, p.name);
      lx += 90;
    });
  }

  // points: [{x, y, r, label, color}]
  function scatter(el, pts, opts = {}) {
    if (!pts.length) return empty(el);
    const { s, w, h } = svg(el, opts.height || 320);
    const m = { t: 16, r: 20, b: 42, l: 48 };
    // zoom to the data range so clustered points spread out
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    const pad = (lo, hi) => { const d = (hi - lo) || Math.max(hi, 1) * 0.5; return [Math.max(0, lo - d * 0.2), hi + d * 0.25]; };
    const [xMin, xMax] = pad(Math.min(...xs), Math.max(...xs));
    const [yMin, yMaxRaw] = pad(Math.min(...ys), Math.max(...ys));
    const yMax = Math.min(100, yMaxRaw);
    const X = (v) => m.l + ((w - m.l - m.r) * (v - xMin)) / (xMax - xMin);
    const Y = (v) => h - m.b - ((h - m.t - m.b) * (v - yMin)) / (yMax - yMin);
    axisY(s, m, w, h, yMin, yMax, (v) => fmt(v, 0) + "%");
    for (let i = 0; i <= 4; i++) {
      const v = xMin + ((xMax - xMin) * i) / 4;
      n("text", { x: X(v), y: h - m.b + 16, "text-anchor": "middle", class: "c-muted" }, s, fmt(v, 0) + "%");
    }
    if (opts.xMid !== undefined) n("line", { x1: X(opts.xMid), x2: X(opts.xMid), y1: m.t, y2: h - m.b, stroke: "#c6ced6", "stroke-dasharray": "4 4" }, s);
    if (opts.yMid !== undefined) n("line", { x1: m.l, x2: w - m.r, y1: Y(opts.yMid), y2: Y(opts.yMid), stroke: "#c6ced6", "stroke-dasharray": "4 4" }, s);
    n("text", { x: w - m.r, y: m.t + 10, "text-anchor": "end", class: "c-zone" }, s, "FIX FIRST");
    n("text", { x: (m.l + w) / 2, y: h - 6, "text-anchor": "middle", class: "c-muted" }, s, opts.xLabel || "");
    n("text", { x: 12, y: (m.t + h - m.b) / 2, transform: `rotate(-90 12 ${(m.t + h - m.b) / 2})`, "text-anchor": "middle", class: "c-muted" }, s, opts.yLabel || "");
    // simple label de-overlap: place labels top-to-bottom, pushing down any that collide with one already placed
    const placed = [];
    const lab = pts.map((p) => {
      const r = p.r || 7, cx = X(p.x), cy = Y(p.y);
      const right = cx + r + 4 + p.label.length * 6.2 < w - 4;
      const lx = right ? cx + r + 4 : cx - r - 4;
      return { p, r, cx, cy, lx, anchor: right ? "start" : "end", ly: cy + 4, wdt: Math.min(p.label.length, 22) * 6.2 };
    }).sort((a, b) => a.cy - b.cy);
    lab.forEach((L) => {
      const span = (o) => (o.anchor === "start" ? [o.lx, o.lx + o.wdt] : [o.lx - o.wdt, o.lx]);
      let moved = true;
      while (moved) {
        moved = false;
        for (const o of placed) {
          const [a1, a2] = span(L), [b1, b2] = span(o);
          if (a1 < b2 && b1 < a2 && Math.abs(L.ly - o.ly) < 13) { L.ly = o.ly + 13; moved = true; }
        }
      }
      placed.push(L);
    });
    lab.forEach(({ p, r, cx, cy, lx, ly, anchor }) => {
      const g = n("g", { class: opts.onClick ? "clickable" : "" }, s);
      tip(n("circle", { cx, cy, r, fill: p.color, "fill-opacity": 0.8, stroke: "#fff", "stroke-width": 1.5 }, g), p.tip || p.label);
      if (Math.abs(ly - (cy + 4)) > 3) n("line", { x1: cx, y1: cy, x2: lx, y2: ly - 4, stroke: "#c6ced6" }, g);
      n("text", { x: lx, y: ly, "text-anchor": anchor, class: "c-lbl small" }, g, trunc(p.label, 22));
      if (opts.onClick) g.addEventListener("click", () => opts.onClick(p.label));
    });
  }

  // labels: x labels; series: [{name, values, color, axis:'left'|'right', min, max, format}]; bars: optional volume values
  function line(el, labels, series, opts = {}) {
    if (labels.length < 2) return empty(el, "Need at least two months of dated reviews for a trend");
    const { s, w, h } = svg(el, opts.height || 260);
    const m = { t: 18, r: 46, b: 34, l: 46 };
    const iw = w - m.l - m.r, ih = h - m.t - m.b;
    const X = (i) => m.l + (iw * i) / (labels.length - 1);
    if (opts.bars) {
      const bmax = Math.max(...opts.bars) || 1, bw = iw / labels.length * 0.6;
      opts.bars.forEach((v, i) => tip(n("rect", { x: X(i) - bw / 2, y: h - m.b - (ih * 0.35 * v) / bmax, width: bw, height: (ih * 0.35 * v) / bmax, fill: "#e3e9ef" }, s), `${labels[i]}: ${v} reviews`));
    }
    series.forEach((se, k) => {
      const Y = (v) => h - m.b - (ih * (v - se.min)) / (se.max - se.min);
      if (k === 0) axisY(s, m, w, h, se.min, se.max, se.format || ((v) => fmt(v, 2)));
      else for (let i = 0; i <= 4; i++) {
        const v = se.min + ((se.max - se.min) * i) / 4;
        n("text", { x: w - m.r + 6, y: h - m.b - (ih * i) / 4 + 4, class: "c-muted", fill: se.color }, s, (se.format || fmt)(v));
      }
      const d = se.values.map((v, i) => (v === null ? null : `${X(i)},${Y(v)}`)).filter(Boolean).join(" L");
      n("path", { d: "M" + d, fill: "none", stroke: se.color, "stroke-width": 2.4, "stroke-linejoin": "round" }, s);
      se.values.forEach((v, i) => v !== null && tip(n("circle", { cx: X(i), cy: Y(v), r: 3.5, fill: se.color }, s), `${labels[i]} · ${se.name}: ${(se.format || fmt)(v)}`));
    });
    const step = Math.ceil(labels.length / Math.max(2, Math.floor(iw / 70)));
    labels.forEach((l, i) => i % step === 0 && n("text", { x: X(i), y: h - m.b + 18, "text-anchor": "middle", class: "c-muted" }, s, l));
    let lx = m.l;
    series.forEach((se) => {
      n("rect", { x: lx, y: 2, width: 12, height: 4, fill: se.color }, s);
      n("text", { x: lx + 16, y: 8, class: "c-muted" }, s, se.name);
      lx += se.name.length * 6.5 + 40;
    });
  }

  // items: [{label, value, color, note}]
  function hbars(el, items, opts = {}) {
    if (!items.length) return empty(el);
    const rh = opts.rowH || 26, labelW = Math.min(opts.labelW || 190, (el.clientWidth || 600) * 0.42);
    const { s, w } = svg(el, items.length * rh + 8);
    const max = opts.max || Math.max(...items.map((d) => d.value)) || 1;
    const noteW = Math.max(...items.map((d) => String(d.note !== undefined ? d.note : fmt(d.value)).length)) * 6.2 + 12;
    const bwMax = Math.max(40, w - labelW - noteW);
    items.forEach((d, i) => {
      const y = 4 + i * rh;
      const g = n("g", { class: opts.onClick ? "clickable" : "" }, s);
      n("text", { x: labelW - 8, y: y + rh / 2 + 1, "text-anchor": "end", class: "c-lbl" }, g, trunc(d.label, 30));
      const bw = (bwMax * d.value) / max;
      tip(n("rect", { x: labelW, y: y + 4, width: Math.max(bw, 1), height: rh - 10, rx: 3, fill: d.color || C.accent }, g), d.tip || `${d.label}: ${d.value}`);
      n("text", { x: labelW + bw + 6, y: y + rh / 2 + 1, class: "c-muted" }, g, d.note !== undefined ? d.note : fmt(d.value));
      if (opts.onClick) g.addEventListener("click", () => opts.onClick(d));
    });
  }

  // rows/cols labels, cell(r, c) -> {value (-100..100), n}
  function heatmap(el, rows, cols, cell) {
    if (!rows.length || !cols.length) return empty(el, "Needs two or more products with aspect mentions");
    const labelW = 160, ch = 30, top = 34;
    const { s, w } = svg(el, top + rows.length * ch + 6);
    const cw = (w - labelW) / cols.length;
    cols.forEach((c, j) => n("text", { x: labelW + cw * j + cw / 2, y: 20, "text-anchor": "middle", class: "c-lbl" }, s, trunc(c, Math.floor(cw / 7))));
    rows.forEach((r, i) => {
      const y = top + i * ch;
      n("text", { x: labelW - 8, y: y + ch / 2 + 4, "text-anchor": "end", class: "c-lbl" }, s, trunc(r, 22));
      cols.forEach((c, j) => {
        const v = cell(r, c);
        const val = v && v.n ? v.value : null;
        tip(n("rect", { x: labelW + cw * j + 1, y: y + 1, width: cw - 2, height: ch - 2, rx: 3, fill: scoreColor(val, 100) }, s),
          `${r} × ${c}: net ${fmt(val, 0)} (${v ? v.n : 0} mentions)`);
        n("text", { x: labelW + cw * j + cw / 2, y: y + ch / 2 + 4, "text-anchor": "middle", class: Math.abs(val || 0) > 55 ? "c-in" : "c-lbl small" }, s,
          val === null ? "·" : (val > 0 ? "+" : "") + Math.round(val));
      });
    });
  }

  return { C, donut, vbars, stackedH, scatter, line, hbars, heatmap, scoreColor, fmt };
})();
