/* VoC Lens frontend: talks to the FastAPI backend, renders inputs and results. */
const API = (window.VOC_API || (location.protocol === "file:" ? "http://127.0.0.1:8000" : "")).replace(/\/$/, "");
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = Charts.fmt;
const SC = { Positive: Charts.C.pos, Neutral: Charts.C.neu, Negative: Charts.C.neg };

const state = { presets: null, dataset: null, analysis: null, page: 1, drillSent: "Negative" };

// ------------------------------------------------------------------ helpers
async function api(path, opts = {}) {
  const res = await fetch(API + path, opts);
  const ct = res.headers.get("content-type") || "";
  const body = ct.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    let msg = body && body.detail ? body.detail : `Request failed (${res.status})`;
    if (Array.isArray(msg)) msg = msg.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join("; ");
    throw new Error(msg);
  }
  return body;
}
const postJSON = (path, data) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (err ? " err" : "");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add("hidden"), err ? 6000 : 3000);
}
async function busy(msg, fn) {
  $("#busy-msg").textContent = msg;
  $("#busy").classList.remove("hidden");
  try { return await fn(); } catch (e) { toast(e.message, true); throw e; } finally { $("#busy").classList.add("hidden"); }
}
function table(rows, cols, opts = {}) {
  if (!rows || !rows.length) return `<p class="muted">${opts.empty || "Nothing to show."}</p>`;
  const head = cols.map((c) => `<th>${esc(c.label || c.key)}</th>`).join("");
  const body = rows.map((r) => "<tr>" + cols.map((c) => {
    const v = r[c.key];
    if (c.render) return `<td class="${c.cls || ""}">${c.render(v, r)}</td>`;
    const num = typeof v === "number";
    return `<td class="${c.cls || (num ? "num" : "")}">${num ? fmt(v, c.d ?? 2) : esc(v)}</td>`;
  }).join("") + "</tr>").join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}
const sentTag = (v) => `<span class="sent ${esc(v)}">${esc(v)}</span>`;
const flags = (v) => String(v || "").split(",").filter((x) => x.trim()).map((f) => `<span class="flag">${esc(f.trim())}</span>`).join("");
const stars = (v) => (v === null || v === undefined ? "–" : `${fmt(v, 0)}★`);

// ------------------------------------------------------------------ boot
async function waitForServer() {
  for (let i = 0; i < 45; i++) {
    try { return await api("/api/health"); } catch (e) {
      $("#server-status").textContent = `waking up server… ${i * 2}s (first visit can take ~1 min)`;
      $("#server-status").className = "status";
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
  throw new Error("Server not reachable");
}
async function boot() {
  $("#docs-link").href = API + "/docs";
  try {
    const h = await waitForServer();
    $("#server-status").textContent = `API online · ${h.sentiment_engine}`;
    $("#server-status").className = "status ok";
    state.presets = await api("/api/presets");
    const opts = Object.keys(state.presets.domains).map((d) => `<option value="${d}">${d.replace("_", " ")}</option>`).join("");
    $("#domain").innerHTML = opts;
    $("#live-domain").innerHTML = opts;
    showPresetAspects();
  } catch (e) {
    $("#server-status").textContent = "API offline - start the backend";
    $("#server-status").className = "status bad";
    toast("Cannot reach the backend. Run:  uvicorn backend.main:app --reload", true);
  }
}
function showPresetAspects() {
  const d = state.presets?.domains[$("#domain").value] || {};
  $("#preset-aspects").innerHTML = Object.keys(d).map((a) => `<span class="chip">${esc(a)}</span>`).join("");
}

// ------------------------------------------------------------------ views / tabs
$$(".view-btn[data-view]").forEach((b) => b.addEventListener("click", () => {
  $$(".view-btn[data-view]").forEach((x) => x.classList.toggle("active", x === b));
  $("#view-dashboard").classList.toggle("hidden", b.dataset.view !== "dashboard");
  $("#view-live").classList.toggle("hidden", b.dataset.view !== "live");
}));
$$(".seg-btn[data-src]").forEach((b) => b.addEventListener("click", () => {
  $$(".seg-btn[data-src]").forEach((x) => x.classList.toggle("active", x === b));
  $$(".src").forEach((s) => s.classList.toggle("hidden", s.dataset.src !== b.dataset.src));
}));
$$(".tab").forEach((t) => t.addEventListener("click", () => openTab(t.dataset.tab)));
function openTab(name) {
  $$(".tab").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
  $$(".panel").forEach((p) => p.classList.toggle("active", p.dataset.panel === name));
  if (state.analysis) renderPanel(name); // charts need a visible container to size correctly
}

// ------------------------------------------------------------------ STEP 1: data in
const drop = $("#drop");
$("#file").addEventListener("change", (e) => e.target.files[0] && uploadFile(e.target.files[0]));
["dragover", "dragenter"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("over")));
drop.addEventListener("drop", (e) => { e.preventDefault(); e.dataTransfer.files[0] && uploadFile(e.dataTransfer.files[0]); });

async function uploadFile(f) {
  const fd = new FormData();
  fd.append("file", f);
  const ds = await busy(`Reading ${f.name}…`, () => api("/api/datasets/upload", { method: "POST", body: fd }));
  onDataset(ds);
}
const loadSample = async () => onDataset(await busy("Loading sample…", () => api("/api/datasets/sample", { method: "POST" })));
$("#load-sample").addEventListener("click", loadSample);
$("#welcome-sample").addEventListener("click", loadSample);
$("#use-paste").addEventListener("click", async () => {
  const text = $("#paste").value;
  if (!text.trim()) return toast("Paste at least one review", true);
  onDataset(await busy("Reading reviews…", () => postJSON("/api/datasets/text", { text })));
});

function onDataset(ds) {
  state.dataset = ds;
  $("#dataset-badge").innerHTML = `<b>${esc(ds.name)}</b><br>${ds.rows.toLocaleString()} rows · ${ds.columns.length} columns`;
  $("#dataset-badge").classList.remove("hidden");
  const names = ds.columns.map((c) => c.name);
  const fill = (id, key, required) => {
    const opts = (required ? [] : ["(none)"]).concat(names);
    $(id).innerHTML = opts.map((o) => `<option ${o === ds.mapping[key] ? "selected" : ""}>${esc(o)}</option>`).join("");
  };
  fill("#col-text", "text", true); fill("#col-rating", "rating"); fill("#col-date", "date");
  fill("#col-product", "product"); fill("#col-title", "title");
  ["#step-cols", "#step-settings"].forEach((s) => $(s).classList.remove("disabled"));
  $("#run").disabled = false;
  $("#run-hint").textContent = "Check the column mapping, then run";
  $("#welcome").classList.add("hidden");
  $("#preview").classList.remove("hidden");
  $("#preview-meta").textContent = `${ds.rows.toLocaleString()} rows · first 8 shown`;
  $("#preview-table").innerHTML = table(ds.preview, names.map((n) => ({ key: n, cls: "" , render: (v) => esc(String(v ?? "").slice(0, 140)) })));
  refreshProductFilter(); refreshDateFilter();
}
const colVal = (id) => ($(id).value === "(none)" ? null : $(id).value);
$("#col-product").addEventListener("change", refreshProductFilter);
$("#col-date").addEventListener("change", refreshDateFilter);
$("#domain").addEventListener("change", showPresetAspects);
$("#topics").addEventListener("input", (e) => ($("#topics-out").textContent = e.target.value));
$("#recent").addEventListener("input", (e) => ($("#recent-out").textContent = e.target.value));

async function refreshProductFilter() {
  const col = colVal("#col-product");
  $("#product-filter").classList.toggle("hidden", !col);
  if (!col) return;
  const r = await api(`/api/datasets/${state.dataset.dataset_id}/columns/${encodeURIComponent(col)}`);
  $("#product-list").innerHTML = r.values.length
    ? r.values.map((v) => `<label><input type="checkbox" value="${esc(v)}" checked> ${esc(v)}</label>`).join("")
    : `<span class="muted">Too many distinct values to list - all included.</span>`;
}
async function refreshDateFilter() {
  const col = colVal("#col-date");
  $("#date-filter").classList.toggle("hidden", !col);
  if (!col) return;
  const r = await api(`/api/datasets/${state.dataset.dataset_id}/columns/${encodeURIComponent(col)}`);
  if (!r.date_min) { $("#date-filter").classList.add("hidden"); return toast(`"${col}" doesn't look like a date column`, true); }
  Object.assign($("#date-from"), { value: r.date_min, min: r.date_min, max: r.date_max });
  Object.assign($("#date-to"), { value: r.date_max, min: r.date_min, max: r.date_max });
}

// ------------------------------------------------------------------ RUN
$("#run").addEventListener("click", async () => {
  const boxes = $$("#product-list input");
  const picked = boxes.filter((b) => b.checked).map((b) => b.value);
  if (boxes.length && !picked.length) return toast("Select at least one product", true);
  const req = {
    dataset_id: state.dataset.dataset_id, text_col: $("#col-text").value, rating_col: colVal("#col-rating"),
    date_col: colVal("#col-date"), product_col: colVal("#col-product"), title_col: colVal("#col-title"),
    domain: $("#domain").value, custom_aspects: $("#custom-aspects").value, n_topics: +$("#topics").value,
    max_rating: +$("#max-rating").value || 5, recent_days: +$("#recent").value, brand_name: $("#brand").value || "Our Product",
    products: picked.length && picked.length < boxes.length ? picked : null,
    date_from: colVal("#col-date") && !$("#date-filter").classList.contains("hidden") ? $("#date-from").value || null : null,
    date_to: colVal("#col-date") && !$("#date-filter").classList.contains("hidden") ? $("#date-to").value || null : null,
  };
  const res = await busy("Analysing reviews…", () => postJSON("/api/analyze", req));
  state.analysis = res;
  state.page = 1;
  renderResults();
  toast(`Analysed ${res.kpis.total_reviews.toLocaleString()} reviews in ${res.elapsed_sec}s`);
});

// ------------------------------------------------------------------ RESULTS
function renderResults() {
  const a = state.analysis, k = a.kpis;
  $("#preview").classList.add("hidden");
  $("#results").classList.remove("hidden");
  $("#r-title").textContent = `${a.config.brand_name}: Voice of Customer`;
  $("#r-meta").textContent = [a.dataset_name, k.date_range, `${a.config.domain.replace("_", " ")} preset`, `engine: ${k.sentiment_engine}`].filter(Boolean).join(" · ");
  const card = (l, v, cls = "") => `<div class="kpi ${cls}"><div class="v">${v}</div><div class="l">${l}</div></div>`;
  $("#kpis").innerHTML = [
    card("Reviews", k.total_reviews.toLocaleString()),
    card("Net sentiment", (k.net_sentiment > 0 ? "+" : "") + k.net_sentiment, k.net_sentiment >= 20 ? "good" : k.net_sentiment < 0 ? "bad" : ""),
    card("Positive", k.positive_pct + "%", "good"), card("Negative", k.negative_pct + "%", "bad"),
    k.avg_rating !== null ? card("Avg rating", k.avg_rating + " / " + a.config.max_rating) : "",
    k.csat_pct !== null ? card("CSAT (4-5★)", k.csat_pct + "%") : "",
    card("Aspect coverage", k.aspect_coverage_pct + "%"),
  ].join("");
  $("#urgent-count").textContent = a.urgent_total || "";

  // filter dropdowns for explorer + drilldown
  const opt = (arr, all) => `<option value="">${all}</option>` + arr.map((v) => `<option>${esc(v)}</option>`).join("");
  $("#f-aspect").innerHTML = opt(a.aspects.map((x) => x.aspect), "All aspects");
  $("#f-product").innerHTML = opt(a.products.map((x) => x.product), "All products");
  $("#f-topic").innerHTML = opt(a.topics.map((x) => x.topic_label), "All themes");
  $("#drill-aspect").innerHTML = a.aspects.map((x) => `<option>${esc(x.aspect)}</option>`).join("");
  $("#save-msg").textContent = "";

  const active = $(".tab.active").dataset.tab;
  openTab(active);
}

function renderPanel(name) {
  const a = state.analysis;
  ({
    overview: renderOverview, aspects: renderAspects, themes: renderThemes, trends: renderTrends,
    products: renderProducts, followup: renderFollowup, explore: () => loadReviews(), export: () => {},
  }[name] || (() => {}))(a);
}

function renderOverview(a) {
  $("#summary").innerHTML = a.summary.map((s) => `<li>${esc(s)}</li>`).join("");
  $("#recs").innerHTML = a.recommendations.length ? a.recommendations.map((r) =>
    `<li><span class="asp">${esc(r.aspect)}</span>: ${esc(r.action)}${r.evidence ? `<span class="ev">${esc(r.evidence)}</span>` : ""}</li>`).join("")
    : "<li>No major issues detected.</li>";
  const sc = a.sentiment_counts;
  Charts.donut($("#ch-donut"), [
    { label: "Positive", value: sc.Positive, color: SC.Positive },
    { label: "Neutral", value: sc.Neutral, color: SC.Neutral },
    { label: "Negative", value: sc.Negative, color: SC.Negative },
  ], (a.kpis.net_sentiment > 0 ? "+" : "") + a.kpis.net_sentiment, "net sentiment");
  if (a.rating_distribution.length) {
    $("#dist-title").textContent = "Star ratings";
    const mid = (a.config.max_rating + 1) / 2;
    Charts.vbars($("#ch-ratings"), a.rating_distribution.map((r) => ({
      label: r.rating + "★", value: r.count, color: r.rating > mid ? SC.Positive : r.rating < mid ? SC.Negative : SC.Neutral })));
  } else {
    $("#dist-title").textContent = "Sentiment score distribution";
    Charts.vbars($("#ch-ratings"), a.score_histogram.map((b) => ({
      label: fmt(b.from, 1), value: b.count, color: b.to <= -0.05 ? SC.Negative : b.from >= 0.05 ? SC.Positive : SC.Neutral })));
  }
}

function renderAspects(a) {
  const click = (asp) => { $("#drill-aspect").value = asp; loadDrill(); $("#drill").scrollIntoView({ behavior: "smooth", block: "nearest" }); };
  Charts.stackedH($("#ch-aspects"), [...a.aspects].sort((x, y) => y.mentions - x.mentions).map((x) => ({
    label: x.aspect, note: `${x.mentions} mentions`,
    parts: [{ name: "Positive", value: x["positive_%"], color: SC.Positive }, { name: "Neutral", value: x["neutral_%"], color: SC.Neutral },
      { name: "Negative", value: x["negative_%"], color: SC.Negative }],
  })), { onClick: click });
  const avgNeg = a.aspects.reduce((s, x) => s + x["negative_%"], 0) / (a.aspects.length || 1);
  const avgShare = a.aspects.reduce((s, x) => s + x["share_of_reviews_%"], 0) / (a.aspects.length || 1);
  Charts.scatter($("#ch-matrix"), a.aspects.map((x) => ({
    x: x["share_of_reviews_%"], y: x["negative_%"], label: x.aspect, r: 5 + Math.sqrt(x.mentions) / 2.5,
    color: x.net_sentiment >= 0 ? SC.Positive : SC.Negative,
    tip: `${x.aspect}: in ${fmt(x["share_of_reviews_%"])}% of reviews, ${fmt(x["negative_%"])}% negative`,
  })), { xLabel: "Share of reviews mentioning it", yLabel: "% negative", xMid: avgShare, yMid: avgNeg, onClick: click });
  $("#t-aspects").innerHTML = table(a.aspects, [
    { key: "aspect", label: "Aspect" }, { key: "mentions", label: "Mentions", d: 0 }, { key: "share_of_reviews_%", label: "% of reviews", d: 1 },
    { key: "positive_%", label: "% positive", d: 1 }, { key: "negative_%", label: "% negative", d: 1 },
    { key: "net_sentiment", label: "Net", d: 1 }, { key: "priority_score", label: "Priority", d: 2 }]);
  if (a.aspects.length) loadDrill();
  else $("#drill-list").innerHTML = `<p class="muted">No aspects detected. Try a different industry preset or add custom aspects.</p>`;
}
$("#drill-aspect").addEventListener("change", loadDrill);
$$("#drill-sent .seg-btn").forEach((b) => b.addEventListener("click", () => {
  $$("#drill-sent .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
  state.drillSent = b.dataset.v; loadDrill();
}));
async function loadDrill() {
  const asp = $("#drill-aspect").value;
  if (!asp) return;
  const r = await api(`/api/analyses/${state.analysis.analysis_id}/mentions?aspect=${encodeURIComponent(asp)}&sentiment=${state.drillSent}&limit=40`);
  $("#drill-list").innerHTML = `<p class="muted">${r.total} ${state.drillSent.toLowerCase()} mentions of ${esc(asp)} · ${r.distinct ?? r.total} distinct</p>` +
    (r.rows.map((m) => `<div class="quote ${m.aspect_sentiment}">“${esc(m.snippet)}”${m.times > 1 ? ` <b class="muted">×${m.times}</b>` : ""}<small>${esc(m.product || "")} · ${stars(m.rating)} · ${esc(m.date || "")} · score ${fmt(m.aspect_score, 2)}</small></div>`).join("") || "");
}

function renderThemes(a) {
  Charts.hbars($("#ch-topics"), a.topics.map((t) => ({
    label: t.topic_label, value: t.reviews, color: Charts.scoreColor(t.avg_sentiment * 2.5) , note: `${t.reviews} reviews · ${fmt(t.negative_pct, 0)}% neg`,
    tip: `${t.topic_label}\n${t.top_terms}\navg sentiment ${fmt(t.avg_sentiment, 2)}`, topic: t.topic_label,
  })), { labelW: 230, onClick: (d) => exploreBy({ topic: d.topic }) });
  $("#topic-cards").innerHTML = a.topics.map((t) => `<div class="topic-card" data-topic="${esc(t.topic_label)}"><b>${esc(t.topic_label)}</b>
    <span class="terms">${esc(t.top_terms)}</span>${(t.examples || []).map((e) => `<q>${esc(e)}</q>`).join("")}</div>`).join("")
    || `<p class="muted">Need at least 10 reviews to discover themes.</p>`;
  $$(".topic-card").forEach((c) => c.addEventListener("click", () => exploreBy({ topic: c.dataset.topic })));
  const kw = (rows, color) => rows.slice(0, 12).map((r) => ({ label: r.term, value: r.log_odds, color, note: `×${r.count}`, term: r.term }));
  Charts.hbars($("#ch-pos"), kw(a.pos_terms, SC.Positive), { labelW: 140, onClick: (d) => exploreBy({ q: d.term }) });
  Charts.hbars($("#ch-neg"), kw(a.neg_terms, SC.Negative), { labelW: 140, onClick: (d) => exploreBy({ q: d.term }) });
}

function renderTrends(a) {
  const t = a.trend;
  const labels = t.map((r) => new Date(r.month).toLocaleDateString("en-IN", { month: "short", year: "2-digit" }));
  const series = [{ name: "Avg sentiment", values: t.map((r) => r.avg_sentiment), color: Charts.C.accent, min: -1, max: 1, format: (v) => fmt(v, 2) },
    { name: "% negative", values: t.map((r) => r.negative_pct), color: SC.Negative, min: 0, max: 100, format: (v) => fmt(v, 0) + "%" }];
  Charts.line($("#ch-trend"), labels, series, { bars: t.map((r) => r.reviews) });
  $("#emerging-note").textContent = a.config.has_date
    ? `Aspects whose complaint rate in the last ${a.config.recent_days} days is at least 1.5× the previous ${a.config.recent_days * 3} days.`
    : "Map a date column to detect emerging issues.";
  $("#emerging").innerHTML = a.emerging.length ? `<div class="emerging">` + a.emerging.map((e) => `<div class="alert"><b>${esc(e.aspect)}</b>
    <div class="big">${fmt(e.change_x, 1)}×</div><div class="muted">${fmt(e["baseline_neg_rate_%"], 1)}% → ${fmt(e["recent_neg_rate_%"], 1)}% of reviews ·
    ${e.recent_neg_mentions} recent complaints</div></div>`).join("") + "</div>"
    : `<p class="muted">${a.config.has_date ? "No accelerating complaint themes. 👍" : ""}</p>`;
}

function renderProducts(a) {
  if (!a.config.has_product) {
    $("#ch-products").innerHTML = `<div class="chart-empty">Map a product column with 2+ products to compare them.</div>`;
    $("#ch-heat").innerHTML = ""; $("#t-products").innerHTML = ""; return;
  }
  Charts.hbars($("#ch-products"), [...a.products].sort((x, y) => y.net_sentiment - x.net_sentiment).map((p) => ({
    label: p.product, value: Math.abs(p.net_sentiment), color: p.net_sentiment >= 0 ? SC.Positive : SC.Negative,
    note: `${p.net_sentiment > 0 ? "+" : ""}${fmt(p.net_sentiment, 0)} · ${p.reviews} reviews`, product: p.product,
  })), { onClick: (d) => exploreBy({ product: d.product }) });
  const ap = a.aspect_product, idx = {};
  ap.cells.forEach((c) => (idx[c.aspect + "|" + c.product] = { value: c.net, n: c.n }));
  Charts.heatmap($("#ch-heat"), ap.aspects, ap.products, (r, c) => idx[r + "|" + c]);
  $("#t-products").innerHTML = table(a.products, [
    { key: "product", label: "Product" }, { key: "reviews", label: "Reviews", d: 0 }, { key: "avg_rating", label: "Avg ★", d: 2 },
    { key: "avg_sentiment", label: "Avg sentiment", d: 2 }, { key: "positive_pct", label: "% pos", d: 1 }, { key: "negative_pct", label: "% neg", d: 1 },
    { key: "net_sentiment", label: "Net", d: 1 }, { key: "top_praise", label: "Top praise" }, { key: "top_complaint", label: "Top complaint" }]);
}

function renderFollowup(a) {
  $("#t-urgent").innerHTML = (a.urgent_total > a.urgent.length ? `<p class="muted">Showing ${a.urgent.length} of ${a.urgent_total}. Full list in the Excel export.</p>` : "") +
    table(a.urgent, [{ key: "review_id", label: "#", d: 0 }, { key: "flags", label: "Flags", render: flags }, { key: "product", label: "Product" },
      { key: "date", label: "Date" }, { key: "rating", label: "★", render: stars, cls: "num" }, { key: "sentiment_score", label: "Score", d: 2 },
      { key: "review_text", label: "Review", cls: "text" }], { empty: "No high-risk reviews found." });
  $("#t-mismatch").innerHTML = table(a.mismatches, [{ key: "review_id", label: "#", d: 0 }, { key: "product", label: "Product" },
    { key: "rating", label: "★", render: stars, cls: "num" }, { key: "text_sentiment", label: "Text score", d: 2 },
    { key: "review_text", label: "Review", cls: "text" }], { empty: a.config.has_rating ? "No mismatches." : "Map a rating column to detect mismatches." });
}

// ------------------------------------------------------------------ explorer
function exploreBy(f) {
  $("#f-q").value = f.q || ""; $("#f-topic").value = f.topic || ""; $("#f-product").value = f.product || "";
  $("#f-aspect").value = f.aspect || ""; $("#f-sent").value = f.sentiment || "";
  state.page = 1; openTab("explore");
}
let qTimer;
$("#f-q").addEventListener("input", () => { clearTimeout(qTimer); qTimer = setTimeout(() => { state.page = 1; loadReviews(); }, 300); });
["#f-sent", "#f-aspect", "#f-product", "#f-topic", "#f-sort"].forEach((s) => $(s).addEventListener("change", () => { state.page = 1; loadReviews(); }));
$("#pg-prev").addEventListener("click", () => { state.page--; loadReviews(); });
$("#pg-next").addEventListener("click", () => { state.page++; loadReviews(); });
async function loadReviews() {
  if (!state.analysis) return;
  const p = new URLSearchParams({ q: $("#f-q").value, sentiment: $("#f-sent").value, aspect: $("#f-aspect").value,
    product: $("#f-product").value, topic: $("#f-topic").value, sort: $("#f-sort").value, page: state.page, page_size: 25 });
  const r = await api(`/api/analyses/${state.analysis.analysis_id}/reviews?${p}`);
  state.page = r.page;
  $("#f-meta").textContent = `${r.total.toLocaleString()} matching reviews`;
  $("#t-reviews").innerHTML = table(r.rows, [{ key: "review_id", label: "#", d: 0 }, { key: "date", label: "Date" }, { key: "product", label: "Product" },
    { key: "rating", label: "★", render: stars, cls: "num" }, { key: "sentiment", label: "Sentiment", render: sentTag },
    { key: "sentiment_score", label: "Score", d: 2 }, { key: "aspects", label: "Aspects" }, { key: "review_text", label: "Review", cls: "text" }],
  { empty: "No reviews match these filters." });
  $("#pg-info").textContent = `Page ${r.page} of ${r.pages}`;
  $("#pg-prev").disabled = r.page <= 1; $("#pg-next").disabled = r.page >= r.pages;
}

// ------------------------------------------------------------------ export
$$(".export").forEach((e) => e.addEventListener("click", () => {
  if (!state.analysis) return;
  e.href = `${API}/api/analyses/${state.analysis.analysis_id}/export/${e.dataset.fmt}`;
  toast(e.dataset.fmt === "html" ? "Building report with charts… download starts in a few seconds" : "Downloading…");
}));
$("#save-disk").addEventListener("click", async () => {
  const r = await busy("Writing report, workbook, CSVs and charts…", () => api(`/api/analyses/${state.analysis.analysis_id}/save`, { method: "POST" }));
  $("#save-msg").textContent = `Saved to ${r.folder}`;
});

// ------------------------------------------------------------------ live single-review check
$("#live-go").addEventListener("click", liveCheck);
$("#live-text").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) liveCheck(); });
async function liveCheck() {
  const text = $("#live-text").value;
  if (!text.trim()) return toast("Type a review first", true);
  const rating = $("#live-rating").value ? +$("#live-rating").value : null;
  const r = await postJSON("/api/score", { text, domain: $("#live-domain").value, rating }).catch((e) => toast(e.message, true));
  if (!r) return;
  const pos = ((r.sentiment_score + 1) / 2) * 100;
  $("#live-out").innerHTML = `
    <div class="live-score"><div><div class="muted">Overall</div>${sentTag(r.sentiment)} <b>${fmt(r.sentiment_score, 2)}</b></div>
      <div><div class="gauge"><i style="left:${pos}%"></i></div><div class="muted" style="display:flex;justify-content:space-between"><span>−1</span><span>0</span><span>+1</span></div></div>
      <div>${r.needs_follow_up ? `<b style="color:var(--neg)">⚠ Needs follow-up</b><br>${r.urgent_flags.map((f) => `<span class="flag">${esc(f)}</span>`).join("")}` : `<span class="muted">No risk keywords</span>`}</div></div>
    <h2>Aspects mentioned</h2>
    <div>${r.aspects.length ? r.aspects.map((x) => `${sentTag(x.sentiment)} <b>${esc(x.aspect)}</b> <span class="muted">${fmt(x.score, 2)}</span>`).join(" &nbsp; ") : `<span class="muted">None of the ${esc($("#live-domain").value)} aspects detected.</span>`}</div>
    <h2 style="margin-top:16px">Opinion by clause</h2>
    ${r.clauses.map((c) => `<div class="clause ${c.sentiment}"><span>${esc(c.text)}</span><span class="muted">${c.aspects.map(esc).join(", ")} · ${fmt(c.score, 2)}</span></div>`).join("")}
    <p class="muted">Engine: ${esc(r.engine)}</p>`;
}

let rT;
window.addEventListener("resize", () => { clearTimeout(rT); rT = setTimeout(() => state.analysis && renderPanel($(".tab.active").dataset.tab), 250); });
boot();
