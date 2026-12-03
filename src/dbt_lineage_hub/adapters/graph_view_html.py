"""graph_view.html writer: cross-project producers and consumers, grouped by dataset."""

import json
from pathlib import Path

from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.lineage_view import build_lineage_view

from .serialization import FORMAT_VERSION, write_text

_DATA_PLACEHOLDER = "__DATA__"

_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>dbt lineage - cross-project links</title>
<style>
html,body{margin:0;height:100%;font-family:system-ui,sans-serif;font-size:13px;color:#222}
body{display:flex;flex-direction:column}
#bar{flex:none;display:flex;gap:14px;align-items:center;flex-wrap:wrap;padding:8px 12px;
background:#f3f4f6;border-bottom:1px solid #d1d5db}
#bar label{cursor:pointer;white-space:nowrap}
#legend span{margin-right:10px;white-space:nowrap}
.chip{display:inline-block;width:10px;height:10px;margin-right:4px;border-radius:2px}
#focus{border:1px solid #dc2626;background:#fef2f2;color:#991b1b;border-radius:10px;
padding:2px 8px;cursor:pointer;font-size:12px}
#stats{margin-left:auto;color:#555}
.off{display:none!important}
#table{flex:1;min-height:0;overflow:auto}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #e5e7eb;vertical-align:top}
th{position:sticky;top:0;background:#e5e7eb;cursor:pointer;white-space:nowrap;user-select:none}
td.num{text-align:right}
tr.grp{cursor:pointer}
tr.grp:hover{background:#f3f4f6}
tr.grp.open{background:#eef2ff}
tr.detail>td{padding:0 0 8px 34px;background:#fafafa}
tr.detail table{width:auto;min-width:60%}
tr.detail th{position:static;background:#f3f4f6;cursor:default}
td.rel{color:#555;font-size:12px}
a.f{color:#1d4ed8;cursor:pointer}
a.f:hover{text-decoration:underline}
.pending{color:#b45309}
svg{flex:1;min-height:0;width:100%;display:block;cursor:grab;background:#fff}
svg.drag{cursor:grabbing}
.node{cursor:pointer}
.node rect{fill-opacity:.2;stroke-width:1.4}
.node.focus rect{stroke:#dc2626!important;stroke-width:3;fill-opacity:.45}
.node text{font-size:12px;pointer-events:none}
.edge{fill:none;stroke:#16a34a;opacity:.75}
.edge.pending{stroke:#f59e0b;stroke-dasharray:6 4}
.lbl{font-size:11px;fill:#065f46;paint-order:stroke;stroke:#fff;stroke-width:3px}
.dim{opacity:.1!important}
#legend span{cursor:pointer}
#legend span.hid{opacity:.35;text-decoration:line-through}
#lctl{display:flex;gap:8px;align-items:center}
#elegend{color:#555;font-size:12px}
#elegend i{display:inline-block;width:22px;height:0;border-top:3px solid;margin:0 3px 3px 8px;vertical-align:middle}
.lnode{cursor:pointer}
.lnode rect{fill-opacity:.2;stroke-width:1.4}
.lnode.ext rect{stroke-dasharray:4 3}
.lnode.focus rect{stroke:#dc2626!important;stroke-width:3;fill-opacity:.45}
.lnode text{pointer-events:none;font-size:12px}
.lnode .sub{font-size:10px;fill:#555}
.ledge{fill:none;stroke-width:1.6;opacity:.8}
.e-declared{stroke:#6b7280}
.e-exact{stroke:#16a34a;stroke-width:2.4}
.e-configured{stroke:#7c3aed;stroke-width:2.4}
.e-pending{stroke:#f59e0b;stroke-width:2.4;stroke-dasharray:6 4}
.empty{fill:#6b7280;font-size:14px}
</style></head><body>
<div id="bar">
<strong>dbt lineage - cross-project</strong>
<label><input type="radio" name="view" value="table" checked> Table</label>
<label><input type="radio" name="view" value="graph"> Graph</label>
<label><input type="radio" name="view" value="lineage"> Model lineage</label>
<input id="q" type="search" placeholder="Filter (project, dataset, table, model)..." size="36">
<select id="level" class="off" title="Graph level"><option value="project" selected>Level: project</option><option value="dataset">Level: dataset (all dependencies)</option></select>
<span id="lctl" class="off">
<input id="mq" type="search" list="models" placeholder="Model, unique_id or relation..." size="40">
<datalist id="models"></datalist>
<select id="dir"><option value="both">Upstream + downstream</option><option value="up">Upstream</option><option value="down">Downstream</option></select>
<select id="depth"><option value="">Depth: unlimited</option><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
</span>
<select id="cdepth" class="off" title="How far downstream of each matched source consumers are followed"><option value="1" selected>Consumers: direct</option><option value="2">Consumers: depth 2</option><option value="3">Consumers: depth 3</option><option value="4">Consumers: depth 4</option><option value="5">Consumers: depth 5</option><option value="">Consumers: unlimited</option></select>
<button id="focus" class="off" title="Clear focus"></button>
<span id="legend"></span><span id="elegend" class="off"><i class="e-declared"></i>dbt dependency<i class="e-exact"></i>match (exact)<i class="e-configured"></i>match (override)<i class="e-pending"></i>match (candidate, pending)</span><span id="stats"></span>
</div>
<div id="table"></div>
<svg id="svg" class="off"><g id="vp"></g></svg>
<script type="application/json" id="data">__DATA__</script>
<script>
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const NS = "http://www.w3.org/2000/svg";
const projects = Object.keys(D.colors).sort();
const color = p => D.colors[p];
const svg = document.getElementById("svg"), vp = document.getElementById("vp");
const tableEl = document.getElementById("table"), qEl = document.getElementById("q");
const focusEl = document.getElementById("focus"), statsEl = document.getElementById("stats");
const byName = (a, b) => D.nodes[a].n.localeCompare(D.nodes[b].n);
const view = {x: 0, y: 0, k: 1};
let mode = "table", focusKey = null, sortCol = 0, sortDir = 1, moved = false;
const open = new Set();

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
}
function chip(p) { return `<i class="chip" style="background:${color(p)}"></i>`; }
function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
const legendEl = document.getElementById("legend");
const hidden = new Set();
function renderLegend() {
  legendEl.innerHTML = projects.map(p => `<span data-p="${esc(p)}" class="${hidden.has(p) ? "hid" : ""}" title="Show / hide this project">${chip(p)}${esc(p)}</span>`).join("");
}
legendEl.addEventListener("click", e => {
  const s = e.target.closest("span[data-p]");
  if (!s) return;
  hidden.has(s.dataset.p) ? hidden.delete(s.dataset.p) : hidden.add(s.dataset.p);
  renderLegend();
  show();
});
renderLegend();

// ---- data: producer dataset -> consumer project ----
const forward = new Map();
for (const [s, t] of D.edges) (forward.get(s) || forward.set(s, []).get(s)).push(t);
// resources downstream of a source within `limit` hops (null = unlimited), across projects
function consumersWithin(start, limit) {
  const dist = new Map([[start, 0]]), q = [start];
  for (let h = 0; h < q.length; h++) {
    const c = q[h], d = dist.get(c);
    if (limit !== null && d >= limit) continue;
    for (const n of forward.get(c) || []) if (!dist.has(n)) { dist.set(n, d + 1); q.push(n); }
  }
  dist.delete(start);
  return [...dist.keys()].sort(byName);
}
const consDepthEl = document.getElementById("cdepth");
const groups = new Map();
for (const [p, s, kind, method, status] of D.edges) {
  if (kind !== "match") continue;
  const prod = D.nodes[p], cp = D.nodes[s].p, ds = prod.d || "(unknown)";
  const key = `${prod.p}|${ds}|${cp}`;
  let g = groups.get(key);
  if (!g) groups.set(key, g = {key, pp: prod.p, ds, cp, lk: `P|${prod.p}|${ds}`, rk: `C|${cp}`, rows: []});
  g.rows.push({p, s, method, status, cons: []});
}
const G = [...groups.values()];
for (const g of G) {
  g.tables = new Set(g.rows.map(r => r.p)).size;
  g.pending = g.rows.some(r => r.status === "pending");
}
function applyConsumerDepth() {
  const limit = consDepthEl.value === "" ? null : +consDepthEl.value;
  for (const g of G) {
    g.rows.forEach(r => { r.cons = consumersWithin(r.s, limit); });
    g.models = new Set(g.rows.flatMap(r => r.cons)).size;
    g.text = [g.pp, g.ds, g.cp, ...g.rows.flatMap(r => [D.nodes[r.p].n, ...r.cons.map(i => D.nodes[i].n)])]
      .join(" ").toLowerCase();
  }
}
applyConsumerDepth();
// project database = most frequent database among its models (sources weigh less)
const dbOf = (() => {
  const counts = new Map();
  for (const n of D.nodes) {
    if (!n.d) continue;
    const db = n.d.split(".")[0];
    const c = counts.get(n.p) || counts.set(n.p, new Map()).get(n.p);
    c.set(db, (c.get(db) || 0) + (n.t === "source" ? 1 : 1000));
  }
  return new Map([...counts].map(([p, c]) => [p, [...c].sort((a, b) => b[1] - a[1])[0][0]]));
})();
const projectLabel = p => dbOf.has(p) ? `${p} (${dbOf.get(p)})` : p;
const labelOf = key => {
  const [kind, a] = key.split("|");
  if (kind === "C" || kind === "PP") return projectLabel(a);
  return key.split("|").slice(1).join(" · ");
};
const keyProject = key => key.split("|")[1];

// a row matches a focus key when it lies on that project or dataset
const rowMatches = (g, r, f) => f === `PP|${g.pp}` || f === g.lk || f === g.rk;

const query = () => qEl.value.trim().toLowerCase();
function visible() {
  const q = query();
  return G.filter(g => !hidden.has(g.pp) && !hidden.has(g.cp) && (!focusKey || g.rows.some(r => rowMatches(g, r, focusKey))) && (!q || g.text.includes(q)));
}

// ---- table ----
const COLS = [
  ["Producer project", g => g.pp],
  ["Producer dataset", g => g.ds],
  ["Consumer project", g => g.cp],
  ["Tables", g => g.tables],
  ["Consumer models", g => g.models],
];
function detail(g) {
  const body = g.rows.slice().sort((a, b) => byName(a.p, b.p)).map(r => {
    const cons = r.cons.map(i => `<a class="f" data-l="${i}" title="Open lineage">${esc(D.nodes[i].n)}</a> <span class="rel">(${esc(D.nodes[i].p === g.cp ? D.nodes[i].d || "?" : `${D.nodes[i].p}: ${D.nodes[i].d || "?"}`)})</span>`).join("<br>");
    const st = r.status === "pending" ? `<span class="pending">${esc(r.status)}</span>` : esc(r.status);
    return `<tr><td><a class="f" data-l="${r.p}" title="Open lineage">${esc(D.nodes[r.p].n)}</a></td><td class="rel">${esc(D.nodes[r.s].r || "")}</td>` +
      `<td>${cons || "<em>no consumer</em>"}</td><td>${esc(r.method)} / ${st}</td></tr>`;
  }).join("");
  return `<table><thead><tr><th>Produced table</th><th>Relation</th><th>Consumed by (dataset)</th><th>Method / status</th></tr></thead><tbody>${body}</tbody></table>`;
}
function renderTable() {
  const shown = visible(), key = COLS[sortCol][1];
  shown.sort((a, b) => {
    const x = key(a), y = key(b);
    return sortDir * (typeof x === "number" ? x - y : String(x).localeCompare(String(y))) || a.key.localeCompare(b.key);
  });
  const head = COLS.map((c, i) => `<th data-c="${i}" class="${i > 2 ? "num" : ""}">${c[0]}${i === sortCol ? (sortDir > 0 ? " ▲" : " ▼") : ""}</th>`).join("");
  const body = shown.map(g => {
    const o = open.has(g.key);
    const warn = g.pending ? ' <span class="pending" title="includes pending candidates">●</span>' : "";
    return `<tr class="grp${o ? " open" : ""}" data-k="${esc(g.key)}">` +
      `<td>${chip(g.pp)}<a class="f" data-f="${esc(g.lk)}">${esc(g.pp)}</a></td>` +
      `<td><a class="f" data-f="${esc(g.lk)}">${esc(g.ds)}</a></td>` +
      `<td>${chip(g.cp)}<a class="f" data-f="${esc(g.rk)}">${esc(g.cp)}</a>${warn}</td>` +
      `<td class="num">${g.tables}</td><td class="num">${g.models}</td></tr>` +
      (o ? `<tr class="detail"><td colspan="5">${detail(g)}</td></tr>` : "");
  }).join("");
  tableEl.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  statsEl.textContent = `${shown.length} dataset links, ${shown.reduce((a, g) => a + g.tables, 0)} tables, click a row for details`;
}
tableEl.addEventListener("click", e => {
  const f = e.target.closest("a[data-f]"), th = e.target.closest("th[data-c]"), tr = e.target.closest("tr[data-k]");
  const l = e.target.closest("a[data-l]");
  if (l) { openLineage(+l.dataset.l); }
  else if (f) { focusKey = f.dataset.f; show(); }
  else if (th) { const c = +th.dataset.c; sortDir = c === sortCol ? -sortDir : 1; sortCol = c; renderTable(); }
  else if (tr) { const k = tr.dataset.k; open.has(k) ? open.delete(k) : open.add(k); renderTable(); }
});

// ---- graph ----
const NODE_H = 28, ROW = 44, LW = 360, RW = 260, GAP = 320;
let level = "project";
// all dependencies between datasets (dbt and matching, intra-project included); l / r are node keys
let datasetLinkCache = null;
function datasetLinks() {
  if (datasetLinkCache) return datasetLinkCache;
  const out = new Map(), nodes = D.nodes, dsKey = n => `${n.p}|${n.d || "(unknown)"}`;
  for (const [u, d, , , status] of D.edges) {
    const a = dsKey(nodes[u]), b = dsKey(nodes[d]);
    if (a === b) continue;
    const id = `${a}>${b}`;
    const o = out.get(id) || out.set(id, {l: `P|${a}`, r: `Q|${b}`, tables: new Set(), models: new Set(), pending: false,
      title: `${a.replace("|", " · ")} → ${b.replace("|", " · ")}`, text: `${a} ${b}`.toLowerCase()}).get(id);
    o.tables.add(u); o.models.add(d); o.pending = o.pending || status === "pending";
  }
  return datasetLinkCache = [...out.values()];
}
const linkHasFocus = (o, f) => {
  const [kind, ...rest] = f.split("|");
  if (kind === "PP" || kind === "C") return keyProject(o.l) === rest[0] || keyProject(o.r) === rest[0];
  const ds = rest.join("|");
  return o.l === `P|${ds}` || o.r === `Q|${ds}`;
};
const sameDataset = (a, b) => /^[PQ]\|/.test(a) && /^[PQ]\|/.test(b) && a.slice(2) === b.slice(2);
// links of the current level: l / r are node keys; tables and models are sets counted on the link
function graphLinks() {
  if (level === "dataset") {
    const q = query();
    return datasetLinks().filter(o => !hidden.has(keyProject(o.l)) && !hidden.has(keyProject(o.r)) && (!focusKey || linkHasFocus(o, focusKey)) && (!q || o.text.includes(q)));
  }
  const out = new Map();
  for (const g of visible()) {
    const o = out.get(g.key) || out.set(g.key, {l: `PP|${g.pp}`, r: `C|${g.cp}`, tables: new Set(), models: new Set(), pending: false,
      title: `${projectLabel(g.pp)} → ${projectLabel(g.cp)}`}).get(g.key);
    g.rows.forEach(r => { o.tables.add(r.p); r.cons.forEach(c => o.models.add(c)); });
    o.pending = o.pending || g.pending;
  }
  return [...out.values()];
}
function renderGraph() {
  const links = graphLinks();
  const left = [...new Set(links.map(g => g.l))].sort((a, b) => labelOf(a).localeCompare(labelOf(b)) || a.localeCompare(b));
  const lpos = new Map(left.map((k, i) => [k, i]));
  const bary = k => { const l = links.filter(g => g.r === k); return l.reduce((a, g) => a + lpos.get(g.l), 0) / l.length; };
  const right = [...new Set(links.map(g => g.r))].sort((a, b) => bary(a) - bary(b) || labelOf(a).localeCompare(labelOf(b)) || a.localeCompare(b));
  const ypos = new Map();
  left.forEach((k, i) => ypos.set(k, i * ROW));
  right.forEach((k, i) => ypos.set(k, i * ROW));
  vp.textContent = "";
  const eg = el("g", {}, vp), ng = el("g", {}, vp), tg = el("g", {}, vp), els = new Map();
  const x1 = LW, rw = level === "dataset" ? LW : RW, x2 = LW + GAP, mx = (x1 + x2) / 2;
  for (const g of links) {
    const tables = g.tables.size, y1 = ypos.get(g.l) + NODE_H / 2, y2 = ypos.get(g.r) + NODE_H / 2;
    const p = el("path", {class: "edge" + (g.pending ? " pending" : ""), "stroke-width": 1.5 + Math.log2(Math.max(1, tables)) * 1.6,
      d: `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`}, eg);
    el("title", {}, p).textContent = `${g.title}: ${tables} ${level === "dataset" ? "upstream resources" : "tables"}, ${g.models.size} ${level === "dataset" ? "downstream resources" : "consumer models"}`;
    p._k = [g.l, g.r];
    const t = el("text", {class: "lbl", x: x1 + (x2 - x1) * 0.28, y: y1 + (y2 - y1) * 0.18 - 3}, tg);
    t.textContent = tables; t._k = p._k;
  }
  const node = (key, x, w, text) => {
    const g = el("g", {class: "node" + (key === focusKey || focusKey && sameDataset(key, focusKey) ? " focus" : ""), transform: `translate(${x},${ypos.get(key)})`}, ng);
    const project = keyProject(key), drill = level === "project";
    el("rect", {width: w, height: NODE_H, rx: 5, fill: color(project), stroke: color(project)}, g);
    const shownText = text.replace(/ · .*\\./, " · "), max = Math.floor(w / 6.6);
    el("text", {x: 8, y: 18}, g).textContent = shownText.length > max ? shownText.slice(0, max - 1) + "…" : shownText;
    el("title", {}, g).textContent = text + (drill ? "\\n(click to focus and show the dataset level)" : "\\n(click to focus on its dependencies)");
    g.addEventListener("mouseenter", () => {
      vp.querySelectorAll(".edge, .lbl").forEach(e => e.classList.toggle("dim", !e._k.includes(key)));
      els.forEach((n, k) => n.classList.toggle("dim", k !== key && !links.some(s => s.l === key && s.r === k || s.r === key && s.l === k)));
    });
    g.addEventListener("mouseleave", () => vp.querySelectorAll(".dim").forEach(e => e.classList.remove("dim")));
    g.addEventListener("click", () => {
      if (moved) return;
      if (focusKey !== null && (focusKey === key || sameDataset(key, focusKey))) focusKey = null;
      else { focusKey = key; if (drill) level = "dataset"; }
      show();
    });
    els.set(key, g);
  };
  left.forEach(k => node(k, 0, LW, labelOf(k)));
  right.forEach(k => node(k, x2, rw, labelOf(k)));
  const unit = {project: ["producer projects", "consumer projects"], dataset: ["upstream datasets", "downstream datasets"]}[level];
  statsEl.textContent = `${left.length} ${unit[0]}, ${right.length} ${unit[1]}, ${links.length} links`;
  const h = Math.max(left.length, right.length) * ROW, r = svg.getBoundingClientRect();
  view.k = Math.min(1.4, r.width / (x2 + rw + 40), Math.max(0.7, r.height / (h + 40)));
  view.x = 20; view.y = 20; apply();
}
function apply() { vp.setAttribute("transform", `translate(${view.x},${view.y}) scale(${view.k})`); }
svg.addEventListener("wheel", e => {
  e.preventDefault();
  const r = svg.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const k = Math.min(8, Math.max(0.1, view.k * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
  view.x = mx - (mx - view.x) * k / view.k; view.y = my - (my - view.y) * k / view.k; view.k = k; apply();
}, {passive: false});
let drag = null;
svg.addEventListener("mousedown", e => { drag = [e.clientX, e.clientY, view.x, view.y]; moved = false; svg.classList.add("drag"); });
window.addEventListener("mouseup", () => { drag = null; svg.classList.remove("drag"); });
window.addEventListener("mousemove", e => {
  if (!drag) return;
  const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
  if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
  view.x = drag[2] + dx; view.y = drag[3] + dy; apply();
});

// ---- model lineage ----
const N = D.nodes, E = D.edges;
const up = N.map(() => []), down = N.map(() => []);
E.forEach((e, i) => { down[e[0]].push(i); up[e[1]].push(i); });
const nameCount = new Map();
N.forEach(n => nameCount.set(n.n, (nameCount.get(n.n) || 0) + 1));
const nodeLabel = i => `${N[i].n} (${N[i].p})`;
const mqEl = document.getElementById("mq"), dirEl = document.getElementById("dir"), depthEl = document.getElementById("depth");
document.getElementById("models").innerHTML = N.map((n, i) => ({i, l: nodeLabel(i)})).sort((a, b) => a.l.localeCompare(b.l))
  .map(o => `<option value="${esc(o.l)}">${esc(N[o.i].t)} · ${esc(N[o.i].r || N[o.i].id)}</option>`).join("");
let lin = null;
const LNW = 230, LNH = 42, COLW = 330, LROW = 58;
const edgeClass = e => e[2] === "declared" ? "e-declared" : e[4] === "pending" ? "e-pending" : e[3] === "configured" ? "e-configured" : "e-exact";

function walk(start, adj, end, limit) {
  const dist = new Map([[start, 0]]), q = [start];
  for (let h = 0; h < q.length; h++) {
    const c = q[h], d = dist.get(c);
    if (limit !== null && d >= limit) continue;
    for (const ei of adj[c]) {
      const n = E[ei][end];
      if (!dist.has(n)) { dist.set(n, d + 1); q.push(n); }
    }
  }
  return dist;
}
function resolveNode(text, loose) {
  const t = text.trim().toLowerCase();
  if (!t) return null;
  const exact = N.map((n, i) => i).filter(i => [nodeLabel(i), N[i].id, N[i].r || ""].some(s => s.toLowerCase() === t) || (N[i].n.toLowerCase() === t && nameCount.get(N[i].n) === 1));
  if (exact.length) return exact.length === 1 ? exact[0] : null;
  if (!loose) return null;
  const part = N.map((n, i) => i).filter(i => [nodeLabel(i), N[i].id, N[i].r || ""].some(s => s.toLowerCase().includes(t)));
  return part.length === 1 ? part[0] : null;
}
function renderLineage() {
  vp.textContent = "";
  mqEl.value = lin === null ? mqEl.value : nodeLabel(lin);
  if (lin === null) {
    statsEl.textContent = "Select a model, seed, snapshot or source";
    return;
  }
  const limit = depthEl.value === "" ? null : +depthEl.value, d = dirEl.value;
  const upD = d === "down" ? new Map([[lin, 0]]) : walk(lin, up, 0, limit);
  const downD = d === "up" ? new Map([[lin, 0]]) : walk(lin, down, 1, limit);
  const level = new Map();
  for (const [i, k] of upD) level.set(i, -k);
  for (const [i, k] of downD) if (!level.has(i) || k <= -level.get(i)) level.set(i, k);
  for (const i of [...level.keys()]) if (i !== lin && hidden.has(N[i].p)) level.delete(i);
  const cols = new Map();
  for (const [i, l] of level) (cols.get(l) || cols.set(l, []).get(l)).push(i);
  const lv = [...cols.keys()].sort((a, b) => a - b), pos = new Map();
  let rows = 0;
  for (const l of lv) {
    cols.get(l).sort((a, b) => N[a].p.localeCompare(N[b].p) || N[a].n.localeCompare(N[b].n) || N[a].id.localeCompare(N[b].id))
      .forEach((i, r) => pos.set(i, [(l - lv[0]) * COLW, r * LROW]));
    rows = Math.max(rows, cols.get(l).length);
  }
  const eg = el("g", {}, vp), ng = el("g", {}, vp);
  let links = 0;
  for (const e of E) {
    if (!pos.has(e[0]) || !pos.has(e[1])) continue;
    const [x1, y1] = pos.get(e[0]), [x2, y2] = pos.get(e[1]), mx = (x1 + LNW + x2) / 2;
    const p = el("path", {class: `ledge ${edgeClass(e)}`, d: `M${x1 + LNW},${y1 + LNH / 2} C${mx},${y1 + LNH / 2} ${mx},${y2 + LNH / 2} ${x2},${y2 + LNH / 2}`}, eg);
    el("title", {}, p).textContent = e[2] === "declared" ? `dbt dependency: ${N[e[0]].n} → ${N[e[1]].n}`
      : `match ${e[3]} / ${e[4]}${e[5] ? ": " + e[5] : ""}\\n${N[e[0]].n} → ${N[e[1]].n}`;
    links++;
  }
  for (const [i, [x, y]] of pos) {
    const n = N[i], g = el("g", {class: "lnode" + (i === lin ? " focus" : "") + (n.x ? " ext" : ""), transform: `translate(${x},${y})`}, ng);
    el("rect", {width: LNW, height: LNH, rx: 5, fill: color(n.p), stroke: color(n.p)}, g);
    const cut = (s, m) => s.length > m ? s.slice(0, m - 1) + "…" : s;
    el("text", {x: 8, y: 17}, g).textContent = cut(n.n, 34) + (n.x ? "  ⚠ external" : "");
    el("text", {x: 8, y: 33, class: "sub"}, g).textContent = cut(`${n.t} · ${n.p} · ${n.r || "no relation"}`, 46);
    el("title", {}, g).textContent = `${n.n}\\ntype: ${n.t}\\nproject: ${n.p}\\nrelation: ${n.r || "-"}\\nid: ${n.id}${n.x ? "\\nexternal source: no producer found" : ""}`;
    g.addEventListener("click", () => { if (!moved) openLineage(i); });
  }
  statsEl.textContent = `${pos.size} nodes, ${links} links`;
  const r = svg.getBoundingClientRect(), w = (lv.length - 1) * COLW + LNW, h = rows * LROW;
  view.k = Math.min(1.2, (r.width - 40) / w, (r.height - 40) / h);
  view.x = 20; view.y = 20; apply();
}
function openLineage(i) {
  lin = i; mode = "lineage"; show();
}

// ---- state ----
function show() {
  const isTable = mode === "table", isLin = mode === "lineage", isGraph = mode === "graph";
  document.querySelector(`input[name="view"][value="${mode}"]`).checked = true;
  levelEl.value = level;
  levelEl.classList.toggle("off", !isGraph);
  consDepthEl.classList.toggle("off", isLin || isGraph && level === "dataset");
  tableEl.classList.toggle("off", !isTable);
  svg.classList.toggle("off", isTable);
  qEl.classList.toggle("off", isLin);
  document.getElementById("lctl").classList.toggle("off", !isLin);
  document.getElementById("elegend").classList.toggle("off", !isLin);
  if (isTable) renderTable(); else if (isLin) renderLineage(); else renderGraph();
  focusEl.classList.toggle("off", isLin || focusKey === null);
  if (!isLin && focusKey !== null) focusEl.textContent = `Focus: ${labelOf(focusKey)} ✕`;
  let hash = "#view=" + mode;
  if (isLin) {
    if (lin !== null) hash += "&focus=" + encodeURIComponent(N[lin].id);
    if (dirEl.value !== "both") hash += "&dir=" + dirEl.value;
    if (depthEl.value !== "") hash += "&depth=" + depthEl.value;
  } else {
    if (focusKey !== null) hash += "&focus=" + encodeURIComponent(focusKey);
    if (consDepthEl.value !== "1") hash += "&cdepth=" + (consDepthEl.value || "all");
  }
  if (isGraph && level !== "project") hash += "&level=" + level;
  try { history.replaceState(null, "", hash); } catch (e) { /* not available on every origin */ }
}
document.querySelectorAll('input[name="view"]').forEach(r => r.addEventListener("change", () => { mode = r.value; show(); }));
focusEl.addEventListener("click", () => { focusKey = null; show(); });
qEl.addEventListener("input", show);
const levelEl = document.getElementById("level");
levelEl.addEventListener("change", () => {
  level = levelEl.value;
  if (level === "project" && focusKey !== null && focusKey.startsWith("Q|")) focusKey = "P|" + focusKey.slice(2);
  show();
});
mqEl.addEventListener("input", () => { const i = resolveNode(mqEl.value); if (i !== null && i !== lin) openLineage(i); });
mqEl.addEventListener("change", () => { const i = resolveNode(mqEl.value, true); if (i !== null) openLineage(i); });
dirEl.addEventListener("change", show);
depthEl.addEventListener("change", show);
consDepthEl.addEventListener("change", () => { applyConsumerDepth(); show(); });
window.addEventListener("resize", () => { if (mode !== "table") show(); });

const params = new URLSearchParams(location.hash.slice(1));
const wantedView = params.get("view"), wanted = params.get("focus");
if (["2", "3", "4", "5", "all"].includes(params.get("cdepth"))) {
  consDepthEl.value = params.get("cdepth") === "all" ? "" : params.get("cdepth");
  applyConsumerDepth();
}
if (wantedView === "graph") mode = "graph";
if (wantedView === "lineage") {
  mode = "lineage";
  const i = N.findIndex(n => n.id === wanted);
  if (i >= 0) lin = i;
  if (["up", "down"].includes(params.get("dir"))) dirEl.value = params.get("dir");
  if (["1", "2", "3", "4", "5"].includes(params.get("depth"))) depthEl.value = params.get("depth");
} else if (wanted && (G.some(g => g.rows.some(r => rowMatches(g, r, wanted))) || datasetLinks().some(o => linkHasFocus(o, wanted)))) focusKey = wanted;
if (["project", "dataset"].includes(params.get("level"))) level = params.get("level");
show();
</script></body></html>
"""


def render_view(graph: LineageGraph) -> str:
    lineage = build_lineage_view(graph)
    index = {node.id: i for i, node in enumerate(lineage.nodes)}
    document = {
        "format_version": FORMAT_VERSION,
        "colors": {project.value: color for project, color in lineage.colors.items()},
        "nodes": [
            {
                "id": str(view_node.id),
                "p": view_node.project.value,
                "t": view_node.resource_type,
                "n": view_node.name,
                "r": view_node.relation,
                "d": None
                if node.relation is None
                else f"{node.relation.database}.{node.relation.schema}",
                "x": view_node.external,
            }
            for view_node, node in zip(lineage.nodes, graph.nodes, strict=True)
        ],
        "edges": [
            [
                index[edge.upstream],
                index[edge.downstream],
                edge.kind.value,
                edge.method.value if edge.method else None,
                edge.status.value if edge.status else None,
                edge.reason,
            ]
            for edge in lineage.edges
        ],
    }
    payload = json.dumps(document, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")
    return _TEMPLATE.replace(_DATA_PLACEHOLDER, payload)


class GraphViewHtmlWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        write_text(self._path, render_view(graph))
