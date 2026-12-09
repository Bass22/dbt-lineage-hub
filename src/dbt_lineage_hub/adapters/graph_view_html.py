"""graph_view.html writer: cross-project producers and consumers, grouped by dataset."""

import json

from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.lineage_view import build_lineage_view

from .serialization import FORMAT_VERSION

_DATA_PLACEHOLDER = "__DATA__"

_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>dbt lineage - cross-project links</title>
<style>
:root{--panel:#fff;--soft:#f3f4f7;--line:#e2e5ea;--text:#1c2330;--muted:#5b6472;--accent:#2f5bd8;--dep:#8b93a1;--ok:#16a34a;--cfg:#7c3aed;--warn:#d97706}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{display:flex;flex-direction:column;font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--text);background:var(--panel)}
.off{display:none!important}
button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#bar{flex:none;position:relative;z-index:2;border-bottom:1px solid var(--line);box-shadow:0 1px 3px rgba(16,24,40,.06)}
.row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 10px;min-height:46px;padding:8px 14px}
.row+.row{min-height:38px;padding:6px 14px;border-top:1px solid var(--line);background:#fafbfc}
.brand{margin-right:4px;padding:2px 4px;border-radius:6px;color:inherit;font-size:14px;white-space:nowrap;text-decoration:none;transition:background .15s}
.brand:hover{background:var(--soft)}
.brand span{color:var(--muted);font-weight:400}
#bar .row+.row{position:relative;flex-wrap:nowrap}
.seg{display:inline-flex;padding:2px;border-radius:8px;background:#e9ecf1}
.seg label{position:relative}
.seg input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
.seg span{display:block;padding:4px 12px;border-radius:6px;color:var(--muted);white-space:nowrap;transition:background .15s,color .15s,box-shadow .15s}
.seg input:checked+span{background:var(--panel);color:var(--text);box-shadow:0 1px 2px rgba(16,24,40,.18)}
.seg input:focus-visible+span{outline:2px solid var(--accent);outline-offset:1px}
.seg input:disabled{cursor:default}
.seg input:disabled+span{opacity:.4}
input[type=search],select{height:30px;padding:0 8px;border:1px solid #ccd2db;border-radius:6px;background:var(--panel);color:inherit;font:inherit;transition:border-color .15s,box-shadow .15s}
input[type=search]:focus,select:focus{outline:0;border-color:var(--accent);box-shadow:0 0 0 3px rgba(47,91,216,.18)}
#q,#mqwrap{flex:1 1 200px;min-width:150px;max-width:340px}
#mqwrap{position:relative;display:flex}
#mq{flex:1;min-width:0;width:100%}
.pop{position:absolute;top:calc(100% + 4px);z-index:5;background:var(--panel);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 28px rgba(16,24,40,.16)}
#msug{left:0;right:0;margin:0;padding:4px;min-width:300px;max-height:min(60vh,440px);overflow:auto;list-style:none;text-align:left}
#msug li{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:1px 8px;padding:6px 8px;border-radius:6px;cursor:pointer}
#msug li.on{background:#eef3ff}
#msug li:hover{background:var(--soft)}
#msug .t{width:16px;height:10px;border:1.4px solid;border-radius:3px}
#msug .t-source{border-radius:5px}
#msug .t-seed{border-radius:0}
#msug .nm{overflow:hidden;font-weight:600;text-overflow:ellipsis;white-space:nowrap}
#msug .pj{font-size:12px;font-weight:600;white-space:nowrap}
#msug .rl{grid-column:2/4;overflow:hidden;color:var(--muted);font-size:11px;text-overflow:ellipsis;white-space:nowrap}
#msug .dots{display:inline-flex;gap:2px;margin-left:6px;vertical-align:middle}
#msug .dots i{width:7px;height:7px;border-radius:50%}
#msug li.more{display:block;color:var(--muted);font-size:12px;cursor:default}
#msug li.more:hover{background:none}
#lctl{display:flex;flex:1 1 auto;flex-wrap:wrap;align-items:center;gap:8px 10px}
#stats{margin-left:auto;color:var(--muted);white-space:nowrap}
#legend{display:flex;flex:0 1 auto;flex-wrap:nowrap;gap:6px;min-width:0;overflow:hidden}
#legend button,#legendmore,#keybtn{flex:none;display:inline-flex;align-items:center;height:24px;padding:0 9px;border:1px solid var(--line);border-radius:999px;background:var(--panel);color:inherit;font:inherit;font-size:12px;cursor:pointer;transition:opacity .15s,background .15s}
#legend button:hover,#legendmore:hover,#keybtn:hover{background:var(--soft)}
#legend button.hid{opacity:.45;text-decoration:line-through}
#legend button.cut{display:none}
#legendmore,#keybtn{border-style:dashed!important;color:var(--muted)!important}
#keybtn{margin-left:auto}
#legendpanel{left:14px;display:flex;flex-direction:column;width:min(330px,calc(100vw - 28px));max-height:min(62vh,520px);padding:8px}
#lpq{width:100%;margin-bottom:6px}
#lplist{overflow:auto}
#lplist h3{margin:8px 6px 4px;color:var(--muted);font-size:11px;font-weight:600;letter-spacing:.05em;text-transform:uppercase}
.lp{display:flex;align-items:center;gap:6px;padding:0 4px;border-radius:6px}
.lp:hover{background:var(--soft)}
.lp button{border:0;background:none;color:inherit;font:inherit;cursor:pointer}
.lpt{display:flex;flex:1;align-items:center;min-width:0;padding:5px 2px;text-align:left}
.lpt span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lp.hid .lpt{opacity:.45;text-decoration:line-through}
.lpn{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.lpo{padding:2px 6px;border-radius:5px;color:var(--accent)!important;font-size:12px!important;opacity:0}
.lp:hover .lpo,.lpo:focus-visible{opacity:1}
#lpall{margin-top:6px;padding:6px;border:1px solid var(--line)!important;border-radius:6px;background:none;color:inherit;font:inherit;cursor:pointer}
.chip{display:inline-block;flex:none;width:10px;height:10px;margin-right:6px;border-radius:3px}
#elegend{display:flex;flex:none;flex-wrap:nowrap;gap:4px 14px;padding-left:12px;border-left:1px solid var(--line);color:var(--muted);font-size:12px}
.foldkey #elegend{display:none}
.foldkey #elegend.open{display:flex;right:14px;flex-direction:column;gap:7px;padding:12px 14px;border-left:1px solid var(--line)}
.foldkey #elegend.open .tsep{padding:7px 0 0;border-left:0;border-top:1px solid var(--line)}
#elegend span{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
#elegend i{width:22px;border-top:3px solid}
#elegend i.e-pending{border-top-style:dashed}
#elegend i.t{width:20px;height:11px;border:1.4px solid var(--muted);border-radius:3px}
#elegend i.t-source{border-radius:6px}
#elegend i.t-seed{border-radius:0}
#elegend i.t-both{border-radius:3px 6px 6px 3px}
#elegend .tsep{padding-left:14px;border-left:1px solid var(--line)}
#focus{height:24px;margin-left:auto;padding:0 10px;border:0;border-radius:999px;background:var(--text);color:#fff;font:inherit;font-size:12px;white-space:nowrap;cursor:pointer}
#stage{flex:1;min-height:0;position:relative;display:flex;flex-direction:column}
#table{flex:1;min-height:0;overflow:auto}
table{border-collapse:collapse;width:100%}
th,td{padding:8px 12px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
th{position:sticky;top:0;z-index:1;background:var(--soft);box-shadow:inset 0 -1px var(--line);color:var(--muted);font-size:12px;white-space:nowrap;cursor:pointer;user-select:none;transition:color .15s}
th:hover{color:var(--text)}
.num{width:1%;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
tr.grp{cursor:pointer;transition:background .12s}
tr.grp:hover{background:#f6f8fb}
tr.grp.open{background:#eef3ff}
tr.grp.open>td{border-bottom-color:transparent}
.car{display:inline-block;width:16px;color:var(--muted);font-size:15px;line-height:1;text-align:center;transition:transform .15s}
.car::before{content:"\\203A"}
.open .car{transform:rotate(90deg)}
tr.detail>td{padding:2px 14px 14px 38px;background:#eef3ff}
tr.detail.new>td{animation:fade .2s ease-out}
@keyframes fade{from{opacity:0}}
tr.detail table{width:auto;min-width:60%;border:1px solid var(--line);border-radius:8px;border-collapse:separate;border-spacing:0;background:var(--panel)}
tr.detail th{position:static;background:none;box-shadow:none;cursor:default}
tr.detail th:hover{color:var(--muted)}
tr.detail tr:last-child>td{border-bottom:0}
.rel{color:var(--muted);font-size:12px}
a.f{color:var(--accent);cursor:pointer}
a.f:hover{text-decoration:underline}
.badge{display:inline-block;padding:0 7px;border-radius:999px;font-size:11px;font-weight:600;line-height:18px;white-space:nowrap}
.b-exact{background:#e6f5ea;color:#166534}
.b-configured{background:#f0e9fd;color:#5b21b6}
.b-candidate,.b-pending{background:#fdf1dc;color:#8a4b08}
svg{flex:1;min-height:0;width:100%;display:block;background:var(--panel);cursor:grab;touch-action:none;user-select:none}
svg.drag{cursor:grabbing}
#vp.anim{transition:transform .25s ease}
.node,.lnode{cursor:pointer;transition:opacity .15s}
.bg{fill:var(--panel)}
.box{fill-opacity:.16;stroke-width:1.4;transition:fill-opacity .15s}
.node:hover .box,.lnode:hover .box{fill-opacity:.3}
.ext .box,.ext .half:not(.seg){stroke-dasharray:4 3}
.focus .box{stroke:var(--text)!important;stroke-width:2.6;fill-opacity:.36}
.node text,.lnode text{font-size:12px;fill:var(--text);pointer-events:none}
.lnode .sub{font-size:10px;fill:var(--muted)}
.lnode .pj{font-weight:600}
.lnode text.strong{font-weight:600}
.drill{cursor:pointer}
.drill rect{fill:var(--text);transition:fill .15s}
.drill:hover rect{fill:var(--accent)}
.lnode .drill text{font-size:9.5px;font-weight:600;fill:#fff;text-anchor:middle}
.half{fill:none;stroke-width:2.6}
.seg{stroke-linecap:round}
.duo .box{stroke:none!important}
.focus .half{stroke-width:3.6}
.lnode .more{font-size:10px;fill:var(--muted);text-anchor:end}
.expand{cursor:pointer}
.expand rect{fill:var(--panel);stroke:var(--dep);stroke-width:1.2;transition:fill .15s}
.expand:hover rect{fill:var(--soft);stroke:var(--accent)}
.lnode .expand text{font-size:10px;font-weight:600;fill:var(--muted);text-anchor:middle}
.edge{fill:none;stroke:var(--ok);opacity:.7;transition:opacity .15s}
.edge.pending{stroke:var(--warn);stroke-dasharray:6 4}
.lbl{font-size:11px;font-weight:600;fill:#14532d;text-anchor:middle;paint-order:stroke;stroke:#fff;stroke-width:4px;pointer-events:none;transition:opacity .15s}
.ledge{fill:none;stroke-width:1.5;opacity:.75;transition:opacity .15s}
.e-declared{stroke:var(--dep);color:var(--dep)}
.e-exact{stroke:var(--ok);color:var(--ok);stroke-width:2.2}
.e-configured{stroke:var(--cfg);color:var(--cfg);stroke-width:2.2}
.e-pending{stroke:var(--warn);color:var(--warn);stroke-width:2.2;stroke-dasharray:6 4}
.dim{opacity:.12!important}
#zoom{position:absolute;right:14px;bottom:14px;display:flex;overflow:hidden;border:1px solid var(--line);border-radius:8px;background:var(--panel);box-shadow:0 2px 8px rgba(16,24,40,.1)}
#zoom button{min-width:32px;height:30px;padding:0 10px;border:0;background:none;color:inherit;font:inherit;cursor:pointer;transition:background .15s}
#zoom button+button{border-left:1px solid var(--line)}
#zoom button:hover{background:var(--soft)}
#zoom button:focus-visible{outline-offset:-2px}
#hint{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:24px;color:var(--muted);font-size:14px;text-align:center;pointer-events:none}
#msug li.head{color:var(--muted);font-size:11px;font-weight:600;letter-spacing:.05em;text-transform:uppercase}
.ovlbl{font-size:12px;font-weight:600;fill:var(--muted)}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
</style></head><body>
<header id="bar">
<div class="row">
<a id="home" class="brand" href="#view=lineage" title="All projects"><strong>dbt lineage</strong> <span>cross-project</span></a>
<span class="seg" role="radiogroup" aria-label="View">
<label><input type="radio" name="view" value="lineage" checked><span>Lineage</span></label>
<label><input type="radio" name="view" value="table"><span>Table</span></label>
<label><input type="radio" name="view" value="graph"><span>Graph</span></label>
</span>
<input id="q" type="search" placeholder="Filter by project, dataset, table or model" aria-label="Filter">
<select id="level" class="off" title="Graph level" aria-label="Graph level"><option value="project" selected>Level: project</option><option value="dataset">Level: dataset (all dependencies)</option></select>
<span id="lctl" class="off">
<span id="lvlsw" class="seg" role="radiogroup" aria-label="Level"><label><input type="radio" name="lvl" value="project"><span>Projects</span></label><label><input type="radio" name="lvl" value="dataset"><span>Datasets</span></label><label><input type="radio" name="lvl" value="model" checked><span>Models</span></label></span>
<span id="mqwrap"><input id="mq" type="search" placeholder="Search a model, source, table or project" aria-label="Model" role="combobox" aria-expanded="false" aria-controls="msug" aria-autocomplete="list" autocomplete="off"><ul id="msug" class="pop off" role="listbox" aria-label="Matching nodes"></ul></span>
<select id="dir" aria-label="Direction"><option value="both">Upstream + downstream</option><option value="up">Upstream</option><option value="down">Downstream</option></select>
<select id="depth" aria-label="Depth"><option value="">Depth: auto</option><option value="all">Depth: unlimited</option><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
</span>
<select id="cdepth" class="off" title="How far downstream of each matched source consumers are followed" aria-label="Consumer depth"><option value="1" selected>Consumers: direct</option><option value="2">Consumers: depth 2</option><option value="3">Consumers: depth 3</option><option value="4">Consumers: depth 4</option><option value="5">Consumers: depth 5</option><option value="">Consumers: unlimited</option></select>
<span id="stats"></span>
</div>
<div class="row">
<span id="legend"></span>
<button id="legendmore" type="button" class="off" aria-expanded="false" aria-controls="legendpanel"></button>
<div id="legendpanel" class="pop off" role="dialog" aria-label="Projects"><input id="lpq" type="search" placeholder="Find a project" aria-label="Find a project"><div id="lplist"></div><button id="lpall" type="button">Show every project</button></div>
<span id="elegend" class="off"><span><i class="e-declared"></i>dbt dependency</span><span><i class="e-exact"></i>match (exact)</span><span><i class="e-configured"></i>match (override)</span><span><i class="e-pending"></i>match (candidate, pending)</span><span class="tsep"><i class="t"></i>model</span><span><i class="t t-source"></i>source</span><span><i class="t t-seed"></i>seed</span><span><i class="t t-both"></i>model read as a source</span><span>◷ snapshot</span></span>
<button id="keybtn" type="button" class="off" aria-expanded="false" title="Lines and shapes">Key</button>
<button id="focus" class="off" type="button" title="Clear focus"></button>
</div>
</header>
<main id="stage">
<div id="table"></div>
<svg id="svg" class="off"><g id="vp"></g></svg>
<div id="hint" class="off" role="status"></div>
<div id="zoom" class="off"><button type="button" data-z="out" title="Zoom out">&minus;</button><button type="button" data-z="in" title="Zoom in">+</button><button type="button" data-z="fit" title="Show everything">Fit</button></div>
</main>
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
const hintEl = document.getElementById("hint"), zoomEl = document.getElementById("zoom");
const byName = (a, b) => D.nodes[a].n.localeCompare(D.nodes[b].n);
const view = {x: 0, y: 0, k: 1};
let mode = "lineage", focusKey = null, sortCol = 0, sortDir = 1, moved = false;
const open = new Set();

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
}
function chip(p) { return `<i class="chip" style="background:${color(p)}"></i>`; }
const badge = v => `<span class="badge b-${esc(v)}">${esc(v)}</span>`;
function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
// message shown in place of an empty view ("" hides it)
function hint(text) { hintEl.textContent = text; hintEl.classList.toggle("off", !text); }
const clearDim = () => vp.querySelectorAll(".dim").forEach(e => e.classList.remove("dim"));
const legendEl = document.getElementById("legend"), moreEl = document.getElementById("legendmore");
const panelEl = document.getElementById("legendpanel"), lpqEl = document.getElementById("lpq"), lplistEl = document.getElementById("lplist");
const keyBtnEl = document.getElementById("keybtn");
const hidden = new Set();
legendEl.innerHTML = projects.map(p => `<button type="button" data-p="${esc(p)}" title="Show / hide this project">${chip(p)}${esc(p)}</button>`).join("");
const legendBtn = new Map([...legendEl.children].map(b => [b.dataset.p, b]));
// projects of the current view with their weight (lineage boxes, graph links, table rows)
let lineageProjects = new Map();
const tally = list => list.reduce((m, p) => m.set(p, (m.get(p) || 0) + 1), new Map());
function presentProjects() {
  if (mode === "table") return tally(visible().flatMap(g => [g.pp, g.cp]));
  if (mode === "graph") return tally(graphLinks().flatMap(o => [keyProject(o.l), keyProject(o.r)]));
  return lineageProjects;
}
const byWeight = present => (a, b) => (present.get(b) || 0) - (present.get(a) || 0) || a.localeCompare(b);
// one line: the projects of the view (and hidden ones, to bring them back) as long as they fit, in
// alphabetical order when all fit, otherwise the most present first and "+N" for the rest; the line
// and shape legend folds into a "Key" button when the row is too narrow for it
function renderLegend() {
  const present = presentProjects(), row = row2El;
  const listed = projects.filter(p => present.has(p) || hidden.has(p));
  for (const p of listed) {
    const b = legendBtn.get(p);
    b.classList.remove("cut");
    b.classList.toggle("hid", hidden.has(p));
    b.setAttribute("aria-pressed", !hidden.has(p));
  }
  legendEl.replaceChildren(...listed.map(p => legendBtn.get(p)));
  // "All projects (N)" shows when the view does not list every project: measured with the rest of the row
  const others = listed.length < projects.length;
  moreEl.textContent = `All projects (${projects.length})`;
  moreEl.classList.toggle("off", !others);
  const keyShown = !elegendEl.classList.contains("off"), focusW = focusEl.classList.contains("off") ? 0 : focusEl.offsetWidth + 10;
  const moreW = others ? moreEl.offsetWidth + 6 : 0;
  row.classList.remove("foldkey");
  const fold = keyShown && legendEl.scrollWidth + moreW + 10 + elegendEl.scrollWidth + focusW > row.clientWidth - 28;
  row.classList.toggle("foldkey", fold);
  keyBtnEl.classList.toggle("off", !fold);
  if (!fold) closeKey();
  let cut = 0;
  // the line keeps a prefix: from the first chip that does not fit, every chip goes behind "+N" (cutting one
  // must not let a later, less present one come back)
  const cutOverflow = () => {
    const chips = [...legendEl.children], end = legendEl.getBoundingClientRect().right + 0.5;
    const first = chips.findIndex(b => !b.classList.contains("cut") && b.getBoundingClientRect().right > end);
    if (first >= 0) chips.slice(first).forEach(b => b.classList.add("cut"));
    return chips.filter(b => b.classList.contains("cut")).length;
  };
  const inView = b => b.classList.contains("cut") && !hidden.has(b.dataset.p);
  if (legendEl.scrollWidth > legendEl.clientWidth + 1) {
    const order = byWeight(present);
    legendEl.replaceChildren(...listed.sort((a, b) => hidden.has(a) - hidden.has(b) || order(a, b)).map(p => legendBtn.get(p)));
    // measured with the widest label the button takes: "+N", or "All (N)" when only hidden projects go behind
    moreEl.textContent = "+999"; moreEl.classList.remove("off");
    cut = cutOverflow();
    if (![...legendEl.children].some(inView)) { moreEl.textContent = `All (${projects.length})`; cut = cutOverflow(); }
  }
  // N counts the projects of the view behind "+N", not the hidden ones listed to be shown again
  const chips = [...legendEl.children];
  const behind = chips.filter(b => b.classList.contains("cut") && !hidden.has(b.dataset.p)).length;
  if (behind > 0) moreEl.textContent = `+${behind}`;
  moreEl.title = behind > 0 ? `${behind} more projects in this view, and every other project` : "Every project, not only those of this view";
  moreEl.classList.toggle("off", cut === 0 && !others);
  if (!panelEl.classList.contains("off")) renderPanel();
}
// the full list: projects of this view (most present first), then the others; a search when there are many
function renderPanel() {
  const present = presentProjects(), q = lpqEl.value.trim().toLowerCase(), match = p => !q || p.toLowerCase().includes(q);
  const unit = mode === "lineage" ? "boxes" : mode === "graph" ? "links" : "rows";
  const line = p => `<div class="lp${hidden.has(p) ? " hid" : ""}" data-p="${esc(p)}"><button type="button" class="lpt" title="Show / hide">${chip(p)}<span>${esc(p)}</span></button>`
    + (present.has(p) ? `<span class="lpn" title="${unit} in this view">${present.get(p)}</span>` : "") + `<button type="button" class="lpo" title="Hide every other project">only</button></div>`;
  const inView = [...present.keys()].filter(match).sort(byWeight(present)), others = projects.filter(p => !present.has(p) && match(p));
  lplistEl.innerHTML = (inView.length ? `<h3>In this view (${inView.length})</h3>` + inView.map(line).join("") : "")
    + (others.length ? `<h3>Other projects (${others.length})</h3>` + others.map(line).join("") : "")
    + (inView.length || others.length ? "" : `<p class="rel">No project matches.</p>`);
  lpqEl.classList.toggle("off", projects.length <= 12);
  document.getElementById("lpall").classList.toggle("off", !hidden.size);
}
function openPanel(open) {
  panelEl.classList.toggle("off", !open);
  moreEl.setAttribute("aria-expanded", open);
  if (!open) return;
  lpqEl.value = "";
  renderPanel();
  // under its button, kept inside the row
  panelEl.style.left = `${Math.max(14, Math.min(moreEl.offsetLeft, row2El.clientWidth - panelEl.offsetWidth - 14))}px`;
  if (projects.length > 12) lpqEl.focus({preventScroll: true});
}
function closeKey() { elegendEl.classList.remove("open", "pop"); keyBtnEl.setAttribute("aria-expanded", false); }
moreEl.addEventListener("click", () => openPanel(panelEl.classList.contains("off")));
lpqEl.addEventListener("input", renderPanel);
lplistEl.addEventListener("click", e => {
  const line = e.target.closest(".lp");
  if (!line) return;
  const p = line.dataset.p;
  if (e.target.closest(".lpo")) { hidden.clear(); projects.forEach(o => { if (o !== p) hidden.add(o); }); }
  else hidden.has(p) ? hidden.delete(p) : hidden.add(p);
  show();
});
document.getElementById("lpall").addEventListener("click", () => { hidden.clear(); show(); });
keyBtnEl.addEventListener("click", () => {
  if (elegendEl.classList.contains("open")) { closeKey(); return; }
  elegendEl.classList.add("open", "pop"); keyBtnEl.setAttribute("aria-expanded", true);
});
// the pop-ups close on a click elsewhere or on Escape; the path of the click is taken when it happens, so a
// line of the list drawn again by that click still counts as inside
document.addEventListener("click", e => {
  const path = e.composedPath();
  if (!panelEl.classList.contains("off") && !path.includes(panelEl) && !path.includes(moreEl)) openPanel(false);
  if (elegendEl.classList.contains("open") && !path.includes(elegendEl) && !path.includes(keyBtnEl)) closeKey();
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if (!panelEl.classList.contains("off")) { openPanel(false); moreEl.focus(); }
  if (elegendEl.classList.contains("open")) { closeKey(); keyBtnEl.focus(); }
});
legendEl.addEventListener("click", e => {
  const s = e.target.closest("button[data-p]");
  if (!s) return;
  hidden.has(s.dataset.p) ? hidden.delete(s.dataset.p) : hidden.add(s.dataset.p);
  show();
});

// ---- data: producer dataset -> consumer project ----
const N = D.nodes, E = D.edges;
const up = N.map(() => []), down = N.map(() => []);
E.forEach((e, i) => { down[e[0]].push(i); up[e[1]].push(i); });
// breadth-first distances from `start` over the edges `adj[node]`, ending at `E[edge][end]`; limit null = unlimited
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
// resources downstream of a source within `limit` hops (null = unlimited), across projects
function consumersWithin(start, limit) {
  const dist = walk(start, down, 1, limit);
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
  if (kind === "C" || kind === "PP") return a;
  return key.split("|").slice(1).join(" · ");
};
const keyProject = key => key.split("|")[1];

// a group matches a focus key when it lies on that project or dataset
const rowMatches = (g, f) => f === `PP|${g.pp}` || f === g.lk || f === g.rk;

const query = () => qEl.value.trim().toLowerCase();
function visible() {
  const q = query();
  return G.filter(g => !hidden.has(g.pp) && !hidden.has(g.cp) && (!focusKey || rowMatches(g, focusKey)) && (!q || g.text.includes(q)));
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
    return `<tr><td><a class="f" data-l="${r.p}" title="Open lineage">${esc(D.nodes[r.p].n)}</a></td><td class="rel">${esc(D.nodes[r.s].r || "")}</td>` +
      `<td>${cons || '<span class="rel">no consumer</span>'}</td><td>${badge(r.method)} <span class="rel">${esc(r.status)}</span></td></tr>`;
  }).join("");
  return `<table><thead><tr><th>Produced table</th><th>Relation</th><th>Consumed by (dataset)</th><th>Method / status</th></tr></thead><tbody>${body}</tbody></table>`;
}
const detailRow = (g, fresh) => `<tr class="detail${fresh ? " new" : ""}"><td colspan="5">${detail(g)}</td></tr>`;
function renderTable() {
  const shown = visible(), key = COLS[sortCol][1];
  shown.sort((a, b) => {
    const x = key(a), y = key(b);
    return sortDir * (typeof x === "number" ? x - y : String(x).localeCompare(String(y))) || a.key.localeCompare(b.key);
  });
  const head = COLS.map((c, i) => `<th data-c="${i}" class="${i > 2 ? "num" : ""}">${c[0]}${i === sortCol ? (sortDir > 0 ? " ▲" : " ▼") : ""}</th>`).join("");
  const body = shown.map(g => {
    const o = open.has(g.key);
    const warn = g.pending ? ' <span class="badge b-pending" title="Includes pending candidates">pending</span>' : "";
    return `<tr class="grp${o ? " open" : ""}" data-k="${esc(g.key)}">` +
      `<td><span class="car"></span>${chip(g.pp)}<a class="f" data-f="${esc(g.lk)}">${esc(g.pp)}</a></td>` +
      `<td><a class="f" data-f="${esc(g.lk)}">${esc(g.ds)}</a></td>` +
      `<td>${chip(g.cp)}<a class="f" data-f="${esc(g.rk)}">${esc(g.cp)}</a>${warn}</td>` +
      `<td class="num">${g.tables}</td><td class="num">${g.models}</td></tr>` +
      (o ? detailRow(g, false) : "");
  }).join("");
  tableEl.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  hint(shown.length ? "" : "No cross-project link matches the current filters.");
  statsEl.textContent = `${shown.length} dataset links, ${shown.reduce((a, g) => a + g.tables, 0)} tables`;
}
tableEl.addEventListener("click", e => {
  const f = e.target.closest("a[data-f]"), th = e.target.closest("th[data-c]"), tr = e.target.closest("tr[data-k]");
  const l = e.target.closest("a[data-l]");
  if (l) { openLineage(+l.dataset.l); }
  else if (f) { focusKey = f.dataset.f; pushNext = true; show(); }
  else if (th) { const c = +th.dataset.c; sortDir = c === sortCol ? -sortDir : 1; sortCol = c; renderTable(); }
  else if (tr) {
    // expand / collapse in place: the rest of the table and the scroll position are kept
    const k = tr.dataset.k;
    if (open.delete(k)) tr.nextElementSibling.remove();
    else { open.add(k); tr.insertAdjacentHTML("afterend", detailRow(groups.get(k), true)); }
    tr.classList.toggle("open", open.has(k));
  }
});

// ---- graph ----
const NODE_H = 28, ROW = 44, LW = 360, RW = 260, GAP = 320, PAD = 24;
let level = "project";
// all dependencies between datasets (dbt and matching, intra-project included); l / r are node keys
// a dataset built by a single project is drawn under that project, with the sources that read it
const datasetProject = new Map(Object.entries(D.dataset_projects));
let datasetLinkCache = null;
function datasetLinks() {
  if (datasetLinkCache) return datasetLinkCache;
  const out = new Map(), nodes = D.nodes, dsKey = n => `${(n.d && datasetProject.get(n.d)) || n.p}|${n.d || "(unknown)"}`;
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
const sameDataset = (a, b) => /^[PQ]\\|/.test(a) && /^[PQ]\\|/.test(b) && a.slice(2) === b.slice(2);
// links of the current level: l / r are node keys; tables and models are sets counted on the link
function graphLinks() {
  if (level === "dataset") {
    const q = query();
    return datasetLinks().filter(o => !hidden.has(keyProject(o.l)) && !hidden.has(keyProject(o.r)) && (!focusKey || linkHasFocus(o, focusKey)) && (!q || o.text.includes(q)));
  }
  // one link per (producer project, consumer project): its datasets are summed on that link
  const out = new Map();
  for (const g of visible()) {
    const pair = `${g.pp}|${g.cp}`;
    const o = out.get(pair) || out.set(pair, {l: `PP|${g.pp}`, r: `C|${g.cp}`, tables: new Set(), models: new Set(), pending: false,
      title: `${g.pp} → ${g.cp}`}).get(pair);
    g.rows.forEach(r => { o.tables.add(r.p); r.cons.forEach(c => o.models.add(c)); });
    o.pending = o.pending || g.pending;
  }
  return [...out.values()];
}
// point at `t` (0..1) on the curve of a link
function curveAt(t, x1, y1, x2, y2) {
  const u = 1 - t, mx = (x1 + x2) / 2, a = 3 * u * u * t, b = 3 * u * t * t;
  return [u * u * u * x1 + (a + b) * mx + t * t * t * x2, (u * u * u + a) * y1 + (b + t * t * t) * y2];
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
  const eg = el("g", {}, vp), ng = el("g", {}, vp), tg = el("g", {}, vp), els = new Map(), placed = [];
  const x1 = LW, rw = level === "dataset" ? LW : RW, x2 = LW + GAP, mx = (x1 + x2) / 2;
  for (const g of links) {
    const tables = g.tables.size, y1 = ypos.get(g.l) + NODE_H / 2, y2 = ypos.get(g.r) + NODE_H / 2;
    const p = el("path", {class: "edge" + (g.pending ? " pending" : ""), "stroke-width": 1.5 + Math.log2(Math.max(1, tables)) * 1.6,
      d: `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`}, eg);
    el("title", {}, p).textContent = `${g.title}: ${tables} ${level === "dataset" ? "upstream resources" : "tables"}, ${g.models.size} ${level === "dataset" ? "downstream resources" : "consumer models"}`;
    p._k = [g.l, g.r];
    // label on the curve, at the first spot that is clear of the labels already placed
    const spots = [.5, .38, .62, .27, .73].map(t => curveAt(t, x1, y1, x2, y2));
    const spot = spots.find(s => placed.every(o => Math.abs(o[0] - s[0]) > 24 || Math.abs(o[1] - s[1]) > 14)) || spots[0];
    placed.push(spot);
    const t = el("text", {class: "lbl", x: spot[0], y: spot[1] + 4}, tg);
    t.textContent = tables; t._k = p._k;
  }
  const node = (key, x, w, text) => {
    const g = el("g", {class: "node" + (key === focusKey || focusKey && sameDataset(key, focusKey) ? " focus" : ""), transform: `translate(${x},${ypos.get(key)})`}, ng);
    const project = keyProject(key), drill = level === "project";
    el("rect", {class: "bg", width: w, height: NODE_H, rx: 6}, g);
    el("rect", {class: "box", width: w, height: NODE_H, rx: 6, fill: color(project), stroke: color(project)}, g);
    // the database is implied by the project, unless the dataset lies in another one (external dataset)
    const shownText = text.replace(` · ${dbOf.get(project)}.`, " · "), max = Math.floor(w / 6.6);
    el("text", {x: 9, y: 18}, g).textContent = shownText.length > max ? shownText.slice(0, max - 1) + "…" : shownText;
    el("title", {}, g).textContent = (drill ? projectLabel(project) : text) + (drill ? "\\n(click to focus and show the dataset level)" : "\\n(click to focus on its dependencies)");
    g.addEventListener("mouseenter", () => {
      vp.querySelectorAll(".edge, .lbl").forEach(e => e.classList.toggle("dim", !e._k.includes(key)));
      els.forEach((n, k) => n.classList.toggle("dim", k !== key && !links.some(s => s.l === key && s.r === k || s.r === key && s.l === k)));
    });
    g.addEventListener("mouseleave", clearDim);
    g.addEventListener("click", () => {
      if (moved) return;
      if (focusKey !== null && (focusKey === key || sameDataset(key, focusKey))) focusKey = null;
      else { focusKey = key; if (drill) level = "dataset"; }
      pushNext = true;
      show();
    });
    els.set(key, g);
  };
  left.forEach(k => node(k, 0, LW, labelOf(k)));
  right.forEach(k => node(k, x2, rw, labelOf(k)));
  const unit = {project: ["producer projects", "consumer projects"], dataset: ["upstream datasets", "downstream datasets"]}[level];
  statsEl.textContent = `${left.length} ${unit[0]}, ${right.length} ${unit[1]}, ${links.length} links`;
  hint(links.length ? "" : "No link matches the current filters.");
  vp.classList.remove("anim");
  fitView(maxZoom(), 0.7);
}

// ---- zoom and pan (graph and model lineage) ----
const maxZoom = () => mode === "graph" ? 1.4 : 1.1;
function apply() { vp.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.k})`; }
function zoomAt(mx, my, factor) {
  const k = Math.min(8, Math.max(0.05, view.k * factor));
  view.x = mx - (mx - view.x) * k / view.k; view.y = my - (my - view.y) * k / view.k; view.k = k; apply();
}
// zoom within [minK, maxK] to show the whole drawing: centered when it fits,
// otherwise kept around `center` (drawing coordinates) or aligned on the top-left corner
function fitView(maxK, minK, center) {
  const b = vp.getBBox(), r = svg.getBoundingClientRect();
  if (!b.width || !r.width) return;
  const k = view.k = Math.max(minK, Math.min(maxK, (r.width - 2 * PAD) / b.width, (r.height - 2 * PAD) / b.height));
  const offset = (size, lo, len, c, fitted) => {
    const start = PAD - lo * k, end = size - PAD - (lo + len) * k;
    if (end >= start) return fitted(start, end);
    return c === undefined ? start : Math.max(end, Math.min(start, size / 2 - c * k));
  };
  view.x = offset(r.width, b.x, b.width, center && center[0], (s, e) => (s + e) / 2);
  view.y = offset(r.height, b.y, b.height, center && center[1], s => s);
  apply();
}
svg.addEventListener("wheel", e => {
  e.preventDefault();
  vp.classList.remove("anim");
  // proportional to the wheel delta: one notch as before, small steps on a trackpad (pinch sends ctrl + wheel)
  const r = svg.getBoundingClientRect(), dy = e.deltaY * (e.deltaMode === 1 ? 33 : e.ctrlKey ? 8 : 1);
  zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-Math.max(-150, Math.min(150, dy)) * 0.0015));
}, {passive: false});
let drag = null;
svg.addEventListener("pointerdown", e => {
  if (!e.isPrimary) return;
  drag = [e.clientX, e.clientY, view.x, view.y]; moved = false;
  vp.classList.remove("anim"); svg.classList.add("drag");
});
const endDrag = () => { drag = null; svg.classList.remove("drag"); };
window.addEventListener("pointerup", endDrag);
window.addEventListener("pointercancel", endDrag);
window.addEventListener("pointermove", e => {
  if (!drag || !e.isPrimary) return;
  const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
  if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
  view.x = drag[2] + dx; view.y = drag[3] + dy; apply();
});
zoomEl.addEventListener("click", e => {
  const b = e.target.closest("button[data-z]");
  if (!b) return;
  const r = svg.getBoundingClientRect();
  vp.classList.add("anim");
  if (b.dataset.z === "fit") fitView(maxZoom(), 0.05);
  else zoomAt(r.width / 2, r.height / 2, b.dataset.z === "in" ? 1.3 : 1 / 1.3);
});

// ---- model lineage ----
const nameCount = new Map();
N.forEach(n => nameCount.set(n.n, (nameCount.get(n.n) || 0) + 1));
// the project is named only when the same name exists elsewhere
const nodeLabel = i => nameCount.get(N[i].n) > 1 ? `${N[i].n} (${sharedExt(R(i)) ? "external" : N[i].p})` : N[i].n;
const mqEl = document.getElementById("mq"), dirEl = document.getElementById("dir"), depthEl = document.getElementById("depth");
let pushNext = false;
// boxes whose next level is shown past the depth (reset with the model); the box kept in place after a click
let opened = new Set(), keepAt = null;
// automatic depth: the whole lineage up to AUTO_MAX boxes, otherwise the most levels within it (at least `least`)
const AUTO_MAX = 60;
function autoDepth(least, ...walks) {
  const perLevel = [], seen = new Set();
  for (const w of walks) for (const [k, l] of w) if (!seen.has(k)) { seen.add(k); perLevel[l] = (perLevel[l] || 0) + 1; }
  let total = 0;
  for (let l = 0; l < perLevel.length; l++) {
    total += perLevel[l] || 0;
    if (total > AUTO_MAX) return Math.max(least, l - 1);
  }
  return null;
}
// a project name in a darker shade of its color, readable as text
const darker = p => `color-mix(in oklab, ${color(p)} 62%, #1c2330)`;
const schemaOf = n => n.d ? n.d.slice(n.d.indexOf(".") + 1) : "";
// suggestions: one entry per box (a source merged into its producer's box is the same table), with its
// project and relation; typing only lists them, a pick or Enter opens the lineage
const msugEl = document.getElementById("msug"), boxIds = [];
N.forEach((n, i) => { if (n.m === null) boxIds.push(i); });
const hay = boxIds.map(i => `${N[i].n} ${N[i].p} ${N[i].r || ""} ${N[i].id}`.toLowerCase());
let sugg = [], active = -1;
function closeSugg() {
  msugEl.classList.add("off"); mqEl.setAttribute("aria-expanded", "false"); mqEl.removeAttribute("aria-activedescendant");
  sugg = []; active = -1;
}
function markActive() {
  msugEl.querySelectorAll("li[data-i]").forEach((li, k) => { li.classList.toggle("on", k === active); li.setAttribute("aria-selected", k === active); });
  const on = msugEl.querySelector("li.on");
  if (on) { on.scrollIntoView({block: "nearest"}); mqEl.setAttribute("aria-activedescendant", on.id); }
}
// one suggestion: shape, name, project in its color (or "external"), the colors of its readers, relation
function modelItem(i, k) {
  const n = N[i], rs = mergedReaders(i), c = boxColor(i), shared = sharedExt(i);
  return `<li role="option" id="ms${k}" data-i="${i}"><i class="t t-${n.t}" style="border-color:${c};background:color-mix(in oklab, ${c} 22%, white)"></i>`
    + `<span class="nm">${n.t === "snapshot" ? "◷ " : ""}${esc(n.n)}</span><span class="pj" style="color:${shared ? "var(--muted)" : darker(n.p)}">${shared ? "external" : esc(n.p)}`
    + (rs.length ? `<span class="dots" title="read by ${esc(rs.join(", "))}">${rs.slice(0, MAXREADERS).map(p => `<i style="background:${color(p)}"></i>`).join("")}</span>` : "")
    + `</span><span class="rl">${esc(n.r || n.id)}</span></li>`;
}
// an empty search lists the entry points: the tables read by the most projects (most_read)
function suggestDefaults() {
  if (!D.top.length) { closeSugg(); return; }
  sugg = D.top.map(R);
  active = -1;
  msugEl.innerHTML = `<li class="more head" aria-disabled="true">Read by the most projects</li>` + sugg.map(modelItem).join("");
  msugEl.classList.remove("off"); mqEl.setAttribute("aria-expanded", "true");
  markActive();
}
function suggest() {
  const q = mqEl.value.trim().toLowerCase();
  if (!q) { suggestDefaults(); return; }
  const words = q.split(/ +/), found = [];
  for (let k = 0; k < boxIds.length; k++) {
    if (!words.every(w => hay[k].includes(w))) continue;
    const i = boxIds[k], nm = N[i].n.toLowerCase();
    // best text match first, then tables built in the hub, the most read first
    found.push([nm === q ? 0 : nm.startsWith(words[0]) ? 1 : nm.includes(words[0]) ? 2 : 3, N[i].t === "source" ? 1 : 0, -members[i].length, nm.length, k]);
  }
  found.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2] || a[3] - b[3] || hay[a[4]].localeCompare(hay[b[4]]));
  sugg = found.slice(0, 12).map(f => boxIds[f[4]]);
  active = sugg.length ? 0 : -1;
  msugEl.innerHTML = sugg.map(modelItem).join("")
    + (found.length > sugg.length ? `<li class="more" aria-disabled="true">${(found.length - sugg.length).toLocaleString("en")} more: keep typing</li>` : "")
    + (found.length ? "" : `<li class="more" aria-disabled="true">No model, source or table matches</li>`);
  msugEl.classList.remove("off"); mqEl.setAttribute("aria-expanded", "true");
  markActive();
}
const LNW = 230, LNH = 42, COLW = 330, LROW = 58, MAXREADERS = 5;
const edgeClass = e => e[2] === "declared" ? "e-declared" : e[4] === "pending" ? "e-pending" : e[3] === "configured" ? "e-configured" : "e-exact";

function resolveNode(text, loose) {
  const t = text.trim().toLowerCase();
  if (!t) return null;
  const exact = N.map((n, i) => i).filter(i => [nodeLabel(i), N[i].id, N[i].r || ""].some(s => s.toLowerCase() === t) || (N[i].n.toLowerCase() === t && nameCount.get(N[i].n) === 1));
  // several matches are fine when they all end in the same (merged) box
  const one = list => { const boxes = new Set(list.map(R)); return boxes.size === 1 ? {i: list[0]} : {many: boxes.size}; };
  if (exact.length) return one(exact);
  if (!loose) return null;
  const part = N.map((n, i) => i).filter(i => [nodeLabel(i), N[i].id, N[i].r || ""].some(s => s.toLowerCase().includes(t)));
  return part.length ? one(part) : null;
}
// same-table merge (merge_map in domain/lineage_view.py): a source linked by an exact match is shown in its producer's box
const rep = N.map((n, i) => n.m === null ? i : n.m), members = N.map((n, i) => [i]);
N.forEach((n, i) => { if (n.m !== null) members[n.m].push(i); });
const R = i => rep[i];
let adjacency = null;
function lineageAdjacency() {
  if (adjacency) return adjacency;
  const lup = N.map(() => new Set()), ldown = N.map(() => new Set());
  for (const e of E) {
    const u = R(e[0]), d = R(e[1]);
    if (u !== d) { ldown[u].add(d); lup[d].add(u); }
  }
  return adjacency = {up: lup, down: ldown};
}
// projects reading a box, shown as bands: those of the sources merged into a producer's box or, for an
// external table, of all its sources (none when they all belong to one project); hidden projects left out
const readersOf = i => {
  const ms = members[i];
  if (ms.length === 1) return [];
  const ps = new Set((N[i].x ? ms : ms.slice(1)).map(m => N[m].p));
  return N[i].x && ps.size < 2 ? [] : [...ps];
};
const mergedReaders = i => readersOf(i).filter(p => !hidden.has(p)).sort();
// an external table read by several projects (external_merge_map in domain/lineage_view.py): a neutral box
const sharedExt = i => N[i].x && readersOf(i).length > 1;
const boxColor = i => sharedExt(i) ? "#8b93a1" : color(N[i].p);
// frontier node: left half of the outline in the producer color, right half split between the reading projects
// box outline with left corner radius `rl` and right corner radius `rr` (rr = H / 2: round end, like a source)
const boxPath = (W, H, rl, rr) => `M${rl},0 H${W - rr} A${rr},${rr} 0 0 1 ${W},${rr} V${H - rr} A${rr},${rr} 0 0 1 ${W - rr},${H} H${rl} A${rl},${rl} 0 0 1 0,${H - rl} V${rl} A${rl},${rl} 0 0 1 ${rl},0 Z`;
function frontier(g, left, bands, rx) {
  // hybrid shape: producer corners on the left (model or seed), source round end on the right
  const W = LNW, H = LNH, l = rx, r = H / 2, cx = W / 2;
  el("path", {class: "half", stroke: left, d: `M${cx},0 H${l} A${l},${l} 0 0 0 0,${l} V${H - l} A${l},${l} 0 0 0 ${l},${H} H${cx}`}, g);
  const right = `M${cx},0 H${W - r} A${r},${r} 0 0 1 ${W - r},${H} H${cx}`;
  const shown = bands.slice(0, MAXREADERS);
  // one continuous piece per reading project along the right half, separated by small gaps
  const total = 2 * (cx - r) + Math.PI * r, gap = shown.length > 1 ? 6 : 0;
  const piece = (total - gap * (shown.length - 1)) / shown.length;
  shown.forEach((bp, k) => el("path", {class: "half seg", stroke: color(bp), d: right,
    "stroke-dasharray": `${Math.max(piece - 2.6, 0.1)} ${total}`, "stroke-dashoffset": -(k * (piece + gap) + (gap ? 1.3 : 0))}, g));
  if (bands.length > MAXREADERS) el("text", {class: "more", x: W - r + 6, y: 15}, g).textContent = `+${bands.length - MAXREADERS}`;
}
// ---- one lineage at three levels: projects, datasets, models ----
const lvlswEl = document.getElementById("lvlsw");
const LEVEL_ORDER = ["project", "dataset", "model"];
// the focus: a level and its keys (box indexes for models, "owner|database.schema" for datasets, names for
// projects); `in` is the box drilled into when the keys are its content; null when nothing is focused
let lvl = "model", foc = null;
// a node's dataset box (the T93 rule: a dataset built by a single project is that project's)
const dsOf = i => `${(N[i].d && datasetProject.get(N[i].d)) || N[i].p}|${N[i].d || "(unknown)"}`;
const ownerOf = k => k.slice(0, k.indexOf("|")), datasetName = k => k.slice(k.indexOf("|") + 1);
const addTo = (m, k, v) => (m.get(k) || m.set(k, new Set()).get(k)).add(v);
// the dataset and project levels: their boxes, their links (with the tables they carry) and their content
const dsUp = new Map(), dsDown = new Map(), dsEdge = new Map(), dsMembers = new Map();
const projUp = new Map(), projDown = new Map(), projEdge = new Map();
N.forEach((n, i) => addTo(dsMembers, dsOf(i), R(i)));
for (const e of E) {
  const a = dsOf(e[0]), b = dsOf(e[1]);
  if (a !== b) {
    addTo(dsDown, a, b); addTo(dsUp, b, a);
    const id = `${a}>${b}`, o = dsEdge.get(id) || dsEdge.set(id, {u: a, v: b, tables: new Set(), cross: ownerOf(a) !== ownerOf(b), pending: false}).get(id);
    o.tables.add(R(e[0])); o.pending = o.pending || e[4] === "pending";
  }
  const p = N[e[0]].p, q = N[e[1]].p;
  if (e[2] === "match" && p !== q) {
    addTo(projDown, p, q); addTo(projUp, q, p);
    const id = `${p}>${q}`, o = projEdge.get(id) || projEdge.set(id, {u: p, v: q, tables: new Set(), cross: true, pending: false}).get(id);
    o.tables.add(R(e[0])); o.pending = o.pending || e[4] === "pending";
  }
}
const projModels = tally(N.filter(n => n.t === "model").map(n => n.p)), projDatasets = tally([...dsMembers.keys()].map(ownerOf));
const plural = (n, word) => `${n.toLocaleString("en")} ${word}${n === 1 ? "" : "s"}`;
const cut = (s, m) => s.length > m ? s.slice(0, m - 1) + "…" : s;
// a dataset's name: its schema, with the database when it is not the project's own (T93)
const datasetLabel = k => {
  const ds = datasetName(k), db = ds.split(".")[0];
  return db === dbOf.get(ownerOf(k)) ? ds.slice(db.length + 1) : ds;
};
// a project or dataset box: a name and a second line
function plainBox(g, c, rx, line1, line2, title) {
  el("rect", {class: "bg", width: LNW, height: LNH, rx}, g);
  el("rect", {class: "box", width: LNW, height: LNH, rx, fill: c, stroke: c}, g);
  el("text", {x: 10, y: 17, class: "strong"}, g).textContent = cut(line1, 32);
  el("text", {x: 10, y: 33, class: "sub"}, g).textContent = cut(line2, 44);
  el("title", {}, g).textContent = title;
}
// a model, seed, snapshot or source box (T87 shapes, frontier boxes, T98 external tables)
function drawModelBox(g, i) {
  const n = N[i], shared = sharedExt(i), c = boxColor(i), bands = mergedReaders(i), sources = shared ? members[i] : members[i].slice(1);
  if (n.x) g.classList.add("ext");
  if (bands.length) g.classList.add("duo");
  // the shape tells the type (the fill is the project): source = pill, seed = square corners, model and snapshot = rounded
  const rx = n.t === "source" ? LNH / 2 : n.t === "seed" ? 0 : 6, tx = n.t === "source" ? 16 : 9;
  if (bands.length) {
    const d = boxPath(LNW, LNH, rx, LNH / 2);
    el("path", {class: "bg", d}, g);
    el("path", {class: "box", d, fill: c, stroke: c}, g);
    frontier(g, c, bands, rx);
  } else {
    el("rect", {class: "bg", width: LNW, height: LNH, rx}, g);
    el("rect", {class: "box", width: LNW, height: LNH, rx, fill: c, stroke: c}, g);
  }
  el("text", {x: tx, y: 17}, g).textContent = (n.t === "snapshot" ? "◷ " : "") + cut(n.n, 34) + (n.x ? "  ⚠ external" : n.o !== null ? "  ↺ same project" : "");
  // project (in its color) and schema, or the dataset of an external table read by several projects;
  // the full relation, with the database, is on hover
  const sub = el("text", {x: tx, y: 33, class: "sub"}, g), schema = schemaOf(n);
  if (shared) sub.textContent = cut(n.d || "", 44);
  else {
    el("tspan", {class: "pj", style: `fill:${darker(n.p)}`}, sub).textContent = cut(n.p, 30);
    if (schema) sub.appendChild(document.createTextNode(cut(` · ${schema}`, Math.max(8, 44 - Math.min(n.p.length, 30)))));
  }
  // short hover text: what, where, and the one fact that matters for this node
  const readBy = bands.map(bp => { const k = sources.filter(m => N[m].p === bp).length; return k > 1 ? `${bp} (${k} sources)` : bp; });
  const notes = [n.x ? (shared ? "external table: no producer in the hub" : "external source: no producer found") : "", n.o !== null ? `produced in this project by ${N[n.o].n}, not linked` : "", readBy.length ? "read by " + readBy.join(", ") : ""].filter(Boolean);
  el("title", {}, g).textContent = [shared ? `${n.n} · external table` : `${n.n} · ${n.t} · ${n.p}`, n.r || "no relation", ...notes].join("\\n");
}
// what each level shows: neighbours, boxes, links, and the content of a box one level down
const LEVELS = {
  project: {
    up: k => projUp.get(k) || [], down: k => projDown.get(k) || [],
    name: k => k, shown: k => !hidden.has(k), projectsOf: k => [k], unit: "project", childUnit: "dataset",
    label: k => k, children: k => [...dsMembers.keys()].filter(d => ownerOf(d) === k).sort(),
    edges: () => projEdge.values(),
    draw(g, k) {
      const models = plural(projModels.get(k) || 0, "model"), datasets = plural(projDatasets.get(k) || 0, "dataset");
      plainBox(g, color(k), 10, k, `${models} · ${datasets}`, `${k} · project\\n${models}, ${datasets}`);
    },
  },
  dataset: {
    up: k => dsUp.get(k) || [], down: k => dsDown.get(k) || [],
    name: datasetName, shown: k => !hidden.has(ownerOf(k)), projectsOf: k => [ownerOf(k)], unit: "dataset", childUnit: "table",
    label: k => `${ownerOf(k)} · ${datasetLabel(k)}`, children: k => [...(dsMembers.get(k) || [])],
    edges: () => dsEdge.values(),
    draw(g, k) {
      const tables = plural((dsMembers.get(k) || new Set()).size, "table");
      plainBox(g, color(ownerOf(k)), 3, datasetLabel(k), `${ownerOf(k)} · ${tables}`, `${datasetName(k)} · dataset of ${ownerOf(k)}\\n${tables}`);
    },
  },
  model: {
    up: k => lineageAdjacency().up[k], down: k => lineageAdjacency().down[k],
    name: i => N[i].n, shown: i => (!sharedExt(i) && !hidden.has(N[i].p)) || mergedReaders(i).length > 0,
    projectsOf: i => sharedExt(i) ? mergedReaders(i) : [N[i].p, ...mergedReaders(i)], unit: "node", childUnit: null,
    label: i => nodeLabel(i), children: null, edges: null, draw: drawModelBox,
  },
};
const parentOf = (level, k) => level === "model" ? dsOf(k) : ownerOf(k);
// keys at a lower level: the content of each key, one level after the other
function descend(level, keys, target) {
  while (level !== target) {
    keys = [...new Set(keys.flatMap(k => LEVELS[level].children(k)))];
    level = LEVEL_ORDER[LEVEL_ORDER.indexOf(level) + 1];
  }
  return keys;
}
// breadth-first distances from the focused boxes; past `limit`, only the opened boxes show their next level
// (for one box, mirrors traverse(..., merged=LineageView.merged, opened=...) in domain/lineage_view.py: keep both in sync)
function walkFrom(starts, next, limit, open) {
  const dist = new Map(starts.map(s => [s, 0])), q = [...starts];
  for (let h = 0; h < q.length; h++) {
    const c = q[h], d = dist.get(c);
    if (limit !== null && d >= limit && !open.has(c)) continue;
    for (const n of next(c)) if (!dist.has(n)) { dist.set(n, d + 1); q.push(n); }
  }
  return dist;
}
// columns by distance (upstream on the left), each sorted by project then name
function place(column, L) {
  const levels = [...new Set(column.values())].sort((a, b) => a - b), cols = new Map(), pos = new Map();
  for (const [k, l] of column) (cols.get(l) || cols.set(l, []).get(l)).push(k);
  for (const [l, ks] of cols) {
    ks.sort((a, b) => L.projectsOf(a)[0].localeCompare(L.projectsOf(b)[0]) || L.name(a).localeCompare(L.name(b)) || String(a).localeCompare(String(b)))
      .forEach((k, r) => pos.set(k, [(l - levels[0]) * COLW, r * LROW]));
  }
  return pos;
}
// the links between the boxes shown: dbt and match edges for models, summed links for datasets and projects
function drawEdges(eg, L, pos) {
  const drawn = new Set();
  let links = 0;
  const line = (u, v, cls, width, title) => {
    const id = `${u}>${v}>${cls}`;
    if (u === v || !pos.has(u) || !pos.has(v) || drawn.has(id)) return;
    drawn.add(id);
    const [x1, y1] = pos.get(u), [x2, y2] = pos.get(v), mx = (x1 + LNW + x2) / 2;
    const p = el("path", {class: `ledge ${cls}`, d: `M${x1 + LNW},${y1 + LNH / 2} C${mx},${y1 + LNH / 2} ${mx},${y2 + LNH / 2} ${x2},${y2 + LNH / 2}`}, eg);
    if (width) p.style.strokeWidth = width;
    el("title", {}, p).textContent = title;
    p._k = [u, v];
    links++;
  };
  if (L === LEVELS.model) {
    for (const e of E) line(R(e[0]), R(e[1]), edgeClass(e), 0, e[2] === "declared" ? `dbt dependency: ${N[e[0]].n} → ${N[e[1]].n}` : `match ${e[3]} / ${e[4]}${e[5] ? ": " + e[5] : ""}\\n${N[e[0]].n} → ${N[e[1]].n}`);
  } else {
    // width by the number of tables; green across projects, grey inside one, dashed when pending
    for (const o of L.edges()) {
      const n = o.tables.size, cls = o.pending ? "e-pending" : o.cross ? "e-exact" : "e-declared";
      line(o.u, o.v, cls, 1.5 + Math.log2(Math.max(1, n)) * 1.2, `${L.label(o.u)} → ${L.label(o.v)}: ${plural(n, "table")}`);
    }
  }
  return links;
}
// hovering a box keeps it, its direct links and the boxes at their other end
function hoverDim(g, k, eg, els) {
  g.addEventListener("mouseenter", () => {
    const near = new Set([k]);
    for (const p of eg.childNodes) {
      const on = p._k.includes(k);
      p.classList.toggle("dim", !on);
      if (on) p._k.forEach(o => near.add(o));
    }
    els.forEach((o, key) => o.classList.toggle("dim", !near.has(key)));
  });
  g.addEventListener("mouseleave", clearDim);
}
function renderLineage() {
  vp.textContent = "";
  hint("");
  lvlswEl.querySelector(`input[value="${foc === null ? "project" : lvl}"]`).checked = true;
  // nothing focused: the lineage of all projects
  if (foc === null) { mqEl.value = ""; renderOverview(); return; }
  mqEl.value = foc.label;
  const L = LEVELS[lvl], d = dirEl.value, none = new Set(), starts = foc.keys, isStart = new Set(starts);
  const alone = new Map(starts.map(s => [s, 0]));
  const upAll = d === "down" ? alone : walkFrom(starts, L.up, null, none);
  const downAll = d === "up" ? alone : walkFrom(starts, L.down, null, none);
  const limit = depthEl.value === "all" ? null : depthEl.value === "" ? autoDepth(starts.length > 1 ? 0 : 1, upAll, downAll) : +depthEl.value;
  depthEl.options[0].textContent = depthEl.value === "" ? `Depth: auto (${limit === null ? "all" : limit})` : "Depth: auto";
  const upD = limit === null ? upAll : d === "down" ? alone : walkFrom(starts, L.up, limit, opened);
  const downD = limit === null ? downAll : d === "up" ? alone : walkFrom(starts, L.down, limit, opened);
  const total = new Set([...upAll.keys(), ...downAll.keys()]).size;
  const column = new Map();
  for (const [k, l] of upD) column.set(k, -l);
  for (const [k, l] of downD) if (!column.has(k) || l <= -column.get(k)) column.set(k, l);
  for (const k of [...column.keys()]) if (!isStart.has(k) && !L.shown(k)) column.delete(k);
  const pos = place(column, L);
  lineageProjects = tally([...pos.keys()].flatMap(L.projectsOf));
  const eg = el("g", {}, vp), ng = el("g", {}, vp), els = new Map();
  const links = drawEdges(eg, L, pos);
  let merged = 0;
  for (const [k, [x, y]] of pos) {
    const g = el("g", {class: "lnode" + (isStart.has(k) ? " focus" : ""), transform: `translate(${x},${y})`}, ng);
    if (L === LEVELS.model && members[k].length > 1) merged++;
    L.draw(g, k);
    // a click centers the box; the focused box opens its content one level down (its pill, or a double click)
    const single = isStart.has(k) && starts.length === 1;
    g.addEventListener("click", () => { if (!moved && !single) focusOn(lvl, [k]); });
    if (single && L.children) {
      const n = L.children(k).length;
      if (n) {
        g.addEventListener("dblclick", () => drill(k));
        const label = `${plural(n, L.childUnit)} \\u203A`, w = 16 + 6 * label.length;
        const b = el("g", {class: "drill", transform: `translate(${LNW - w},${LNH + 1})`}, g);
        el("rect", {width: w, height: 14, rx: 7}, b);
        el("text", {x: w / 2, y: 10.5}, b).textContent = label;
        el("title", {}, b).textContent = `Open the ${L.childUnit}s of ${L.label(k)}`;
        b.addEventListener("click", e => { e.stopPropagation(); if (!moved) drill(k); });
      }
    }
    // hidden neighbours on the outer side: "+k", a click shows the next level of that branch only
    const level = column.get(k), sides = level < 0 ? [-1] : level > 0 ? [1] : [d === "down" ? 0 : -1, d === "up" ? 0 : 1];
    for (const side of sides.filter(Boolean)) {
      const more = [...(side < 0 ? L.up(k) : L.down(k))].filter(n => !column.has(n) && L.shown(n)).length;
      if (!more) continue;
      const w = 16 + 7 * String(more).length, b = el("g", {class: "expand", transform: `translate(${side < 0 ? -w / 2 - 6 : LNW + w / 2 + 6},${LNH / 2})`}, g);
      el("rect", {x: -w / 2, y: -9, width: w, height: 18, rx: 9}, b);
      el("text", {y: 3.5}, b).textContent = `+${more}`;
      el("title", {}, b).textContent = `${more} more ${side < 0 ? "upstream" : "downstream"}: show the next level`;
      b.addEventListener("click", e => {
        e.stopPropagation();
        if (moved) return;
        opened.add(k); keepAt = [k, x, y, side];
        show();
      });
    }
    hoverDim(g, k, eg, els);
    els.set(k, g);
  }
  const unit = total === 1 ? L.unit : L.unit + "s";
  statsEl.textContent = (pos.size < total ? `${pos.size} of ${total} ${unit}` : `${pos.size} ${unit}`) + `, ${plural(links, "link")}` + (merged ? `, ${merged} merged` : "");
  vp.classList.remove("anim");
  if (keepAt && pos.has(keepAt[0])) {
    // an opened branch keeps the clicked box where it was on screen, then pans just enough to show the new level
    const [kx, ky] = pos.get(keepAt[0]), width = svg.getBoundingClientRect().width, colX = kx + keepAt[3] * COLW;
    view.x += (keepAt[1] - kx) * view.k; view.y += (keepAt[2] - ky) * view.k;
    const left = view.x + colX * view.k, right = view.x + (colX + LNW) * view.k;
    if (left < 44) view.x += 44 - left; else if (right > width - 44) view.x -= right - width + 44;
    apply();
  } else {
    // readable zoom around the focus rather than a tiny overview; "Fit" shows everything
    const [fx, fy] = pos.get(starts[0]);
    fitView(maxZoom(), 0.85, [fx + LNW / 2, fy + LNH / 2]);
  }
  keepAt = null;
}
// the focus left at each level when zooming out, to come back to it when zooming in again
let trail = {};
// a project's entry point at the model level: its table read by the most projects, else its most used model
function bestModel(p) {
  let best = null, score = -1;
  for (const i of boxIds) {
    if (N[i].p !== p || N[i].t === "source") continue;
    const s = confirmedReaders(i).length * 1e6 + lineageAdjacency().down[i].size;
    if (s > score) { score = s; best = i; }
  }
  return best;
}
function focusOn(level, keys, within, keepTrail) {
  if (!keepTrail) trail = {};
  lvl = level; mode = "lineage"; opened = new Set(); pushNext = true;
  foc = {keys, in: within && within.key, inLevel: within && within.level,
    label: within ? `${within.label} · ${plural(keys.length, LEVELS[level].unit)}` : LEVELS[level].label(keys[0])};
  show();
}
function openLineage(i) { focusOn("model", [R(i)]); }
// the content of a box, one level down
function drill(k) {
  const L = LEVELS[lvl], next = LEVEL_ORDER[LEVEL_ORDER.indexOf(lvl) + 1];
  if (next) focusOn(next, L.children(k), {key: k, level: lvl, label: L.label(k)});
}
const within = () => foc.keys.length === 1 ? {key: foc.keys[0], level: lvl, label: LEVELS[lvl].label(foc.keys[0])}
  : foc.in !== undefined ? {key: foc.in, level: foc.inLevel, label: LEVELS[foc.inLevel].label(foc.in)} : undefined;
// zoom to a level, keeping the place: out to the boxes holding the focus, in to where we came from
function zoomTo(target) {
  if (foc === null) return;
  const from = LEVEL_ORDER.indexOf(lvl), to = LEVEL_ORDER.indexOf(target);
  if (to < from) {
    const kept = {...trail};
    let keys = foc.keys, level = lvl, left = foc;
    while (level !== target) {
      kept[level] = left;
      keys = [...new Set(keys.map(k => parentOf(level, k)))];
      level = LEVEL_ORDER[LEVEL_ORDER.indexOf(level) - 1];
      left = {keys, label: LEVELS[level].label(keys[0])};
    }
    const holder = keys.length > 1 && foc.in !== undefined && LEVEL_ORDER.indexOf(foc.inLevel) < to ? {key: foc.in, level: foc.inLevel, label: LEVELS[foc.inLevel].label(foc.in)} : undefined;
    focusOn(target, keys, holder, true);
    trail = kept;
  } else if (to > from) {
    const back = trail[target], inFocus = new Set(foc.keys);
    const up = k => { let level = target; while (level !== lvl) { k = parentOf(level, k); level = LEVEL_ORDER[LEVEL_ORDER.indexOf(level) - 1]; } return k; };
    if (back && back.keys.every(k => inFocus.has(up(k)))) {
      const kept = {...trail};
      lvl = target; foc = back; opened = new Set(); pushNext = true; show();
      trail = kept;
      return;
    }
    // into models from a whole project (the project, or all its datasets): its entry point rather than all its models
    const whole = lvl === "project" && foc.keys.length === 1 ? foc.keys[0] : foc.inLevel === "project" ? foc.in : null;
    if (target === "model" && whole !== null) {
      const i = bestModel(whole);
      if (i !== null) { focusOn("model", [R(i)]); return; }
    }
    const keys = descend(lvl, foc.keys, target);
    if (keys.length) focusOn(target, keys, within()); else renderLineage();
  }
}
lvlswEl.addEventListener("change", e => zoomTo(e.target.value));

// ---- with nothing focused: the lineage of all projects ----
// linked projects by island, in layers (a project after the projects it reads, each layer in the order of what it
// reads, which limits crossings); projects linked to no other apart
let overviewCache = null;
function overview() {
  if (overviewCache) return overviewCache;
  const seen = new Set(), islands = [], alone = [];
  const near = p => [...(projUp.get(p) || []), ...(projDown.get(p) || [])];
  for (const p of projects) {
    if (seen.has(p)) continue;
    const island = [p];
    seen.add(p);
    for (let h = 0; h < island.length; h++) for (const n of near(island[h])) if (!seen.has(n)) { seen.add(n); island.push(n); }
    if (island.length > 1) islands.push(island); else alone.push(p);
  }
  // longest path from the projects that read no other of the island; the projects of a cycle stay first
  const layered = island => {
    const set = new Set(island), layer = new Map(), indeg = new Map(island.map(p => [p, [...(projUp.get(p) || [])].filter(q => set.has(q)).length]));
    const q = island.filter(p => indeg.get(p) === 0);
    q.forEach(p => layer.set(p, 0));
    for (let h = 0; h < q.length; h++) for (const n of projDown.get(q[h]) || []) {
      if (!set.has(n)) continue;
      layer.set(n, Math.max(layer.get(n) || 0, layer.get(q[h]) + 1));
      indeg.set(n, indeg.get(n) - 1);
      if (indeg.get(n) === 0) q.push(n);
    }
    const out = [];
    for (const p of island) (out[layer.get(p) || 0] = out[layer.get(p) || 0] || []).push(p);
    const row = new Map(), at = p => {
      const up = [...(projUp.get(p) || [])].filter(u => row.has(u));
      return up.length ? up.reduce((a, u) => a + row.get(u), 0) / up.length : 0;
    };
    return out.filter(Boolean).map((ps, l) => {
      ps.sort((a, b) => (l ? at(a) - at(b) : 0) || a.localeCompare(b)).forEach((p, r) => row.set(p, r));
      return ps;
    });
  };
  islands.sort((a, b) => b.length - a.length || a[0].localeCompare(b[0]));
  return overviewCache = {islands: islands.map(layered), alone: alone.sort()};
}
function renderOverview() {
  const {islands, alone} = overview(), visible = p => !hidden.has(p);
  lineageProjects = tally(projects.filter(visible));
  const lg = el("g", {}, vp), eg = el("g", {}, vp), ng = el("g", {}, vp), pos = new Map(), els = new Map();
  let y = 0, cols = 1;
  for (const layers of islands) {
    let rows = 0;
    layers.forEach((ps, l) => {
      const shown = ps.filter(visible);
      shown.forEach((p, r) => pos.set(p, [l * COLW, y + r * LROW]));
      rows = Math.max(rows, shown.length);
    });
    cols = Math.max(cols, layers.length);
    if (rows) y += rows * LROW + 30;
  }
  const lone = alone.filter(visible), per = Math.max(cols, 3);
  if (lone.length) {
    el("text", {class: "ovlbl", x: 0, y: y + 2}, lg).textContent = `Not linked to any other project (${lone.length})`;
    lone.forEach((p, j) => pos.set(p, [(j % per) * COLW, y + 14 + Math.floor(j / per) * LROW]));
  }
  const links = drawEdges(eg, LEVELS.project, pos);
  for (const [p, [x, py]] of pos) {
    const g = el("g", {class: "lnode", transform: `translate(${x},${py})`}, ng);
    LEVELS.project.draw(g, p);
    g.addEventListener("click", () => { if (!moved) focusOn("project", [p]); });
    hoverDim(g, p, eg, els);
    els.set(p, g);
  }
  statsEl.textContent = plural(pos.size - lone.length, "linked project") + (lone.length ? `, ${lone.length} not linked` : "") + `, ${plural(links, "link")}`;
  hint(pos.size ? "" : "Every project is hidden: show them again in the legend.");
  vp.classList.remove("anim");
  if (pos.size) fitView(maxZoom(), 0.85);
}

// ---- toolbar ----
const lctlEl = document.getElementById("lctl"), row2El = document.querySelector("#bar .row+.row"), elegendEl = document.getElementById("elegend");
// projects reading a table through a confirmed match (same rule as most_read in domain/lineage_view.py)
const confirmedReaders = i => [...new Set(down[i].map(ei => E[ei]).filter(e => e[2] === "match" && e[4] !== "pending").map(e => N[e[1]].p))].sort();

// ---- state ----
function show() {
  const isTable = mode === "table", isLin = mode === "lineage", isGraph = mode === "graph";
  document.querySelector(`input[name="view"][value="${mode}"]`).checked = true;
  levelEl.value = level;
  levelEl.classList.toggle("off", !isGraph);
  consDepthEl.classList.toggle("off", isLin || isGraph && level === "dataset");
  const home = isLin && foc === null;
  // the level switch keeps its place: with nothing focused it shows Projects, the other levels need a focus
  for (const r of lvlswEl.querySelectorAll("input")) r.disabled = home && r.value !== "project";
  lvlswEl.title = home ? "Pick a project, or search, to see its datasets and models" : "";
  tableEl.classList.toggle("off", !isTable);
  svg.classList.toggle("off", isTable);
  dirEl.classList.toggle("off", home);
  depthEl.classList.toggle("off", home);
  zoomEl.classList.toggle("off", isTable);
  qEl.classList.toggle("off", isLin);
  lctlEl.classList.toggle("off", !isLin);
  // the line and shape legend is about models
  elegendEl.classList.toggle("off", !isLin || home || lvl !== "model");
  if (isTable) renderTable(); else if (isLin) renderLineage(); else renderGraph();
  focusEl.classList.toggle("off", isLin || focusKey === null);
  if (!isLin && focusKey !== null) focusEl.textContent = `Focus: ${labelOf(focusKey)} ✕`;
  renderLegend();
  let hash = "#view=" + mode;
  if (isLin) {
    if (foc !== null) {
      if (lvl !== "model") hash += "&level=" + lvl;
      if (foc.in !== undefined) hash += "&in=" + encodeURIComponent(`${foc.inLevel}:${foc.in}`);
      else hash += "&focus=" + encodeURIComponent(lvl === "model" ? N[foc.keys[0]].id : foc.keys[0]);
    }
    if (dirEl.value !== "both") hash += "&dir=" + dirEl.value;
    if (depthEl.value !== "") hash += "&depth=" + depthEl.value;
  } else {
    if (focusKey !== null) hash += "&focus=" + encodeURIComponent(focusKey);
    if (consDepthEl.value !== "1") hash += "&cdepth=" + (consDepthEl.value || "all");
  }
  if (isGraph && level !== "project") hash += "&level=" + level;
  // a navigation (model, start screen, view, focus) adds a history entry, so Back returns to the previous state
  const push = pushNext && hash !== location.hash;
  pushNext = false;
  try { push ? history.pushState(null, "", hash) : history.replaceState(null, "", hash); } catch (e) { /* not available on every origin */ }
}
document.querySelectorAll('input[name="view"]').forEach(r => r.addEventListener("change", () => { mode = r.value; pushNext = true; show(); }));
focusEl.addEventListener("click", () => { focusKey = null; pushNext = true; show(); });
// the title goes back to the start screen
document.getElementById("home").addEventListener("click", e => {
  e.preventDefault();
  foc = null; trail = {}; mode = "lineage"; mqEl.value = ""; opened = new Set(); closeSugg(); pushNext = true; show();
  mqEl.focus({preventScroll: true});
});
qEl.addEventListener("input", show);
const levelEl = document.getElementById("level");
levelEl.addEventListener("change", () => {
  level = levelEl.value;
  if (level === "project" && focusKey !== null && focusKey.startsWith("Q|")) focusKey = "P|" + focusKey.slice(2);
  show();
});
// typing lists suggestions and never changes the view; erasing keeps the lineage on screen
mqEl.addEventListener("input", suggest);
mqEl.addEventListener("click", () => { if (!mqEl.value.trim() || (foc !== null && mqEl.value === foc.label)) suggestDefaults(); });
mqEl.addEventListener("keydown", e => {
  if ((e.key === "ArrowDown" || e.key === "ArrowUp") && sugg.length) {
    e.preventDefault();
    active = (active + (e.key === "ArrowDown" ? 1 : -1) + sugg.length) % sugg.length;
    markActive();
  } else if (e.key === "Enter") {
    e.preventDefault();
    if (sugg.length && active >= 0) { const i = sugg[active]; closeSugg(); openLineage(i); return; }
    const v = mqEl.value.trim(), r = resolveNode(v, true);
    if (r && r.i !== undefined) { closeSugg(); openLineage(r.i); }
    else if (v) statsEl.textContent = r ? `${r.many} nodes match "${v}": pick one in the list` : `No node matches "${v}"`;
  } else if (e.key === "Escape") {
    e.preventDefault();
    closeSugg();
    if (foc !== null) mqEl.value = foc.label;
  }
});
msugEl.addEventListener("mousedown", e => e.preventDefault());
msugEl.addEventListener("click", e => {
  const li = e.target.closest("li[data-i]");
  if (li) { closeSugg(); openLineage(+li.dataset.i); }
});
mqEl.addEventListener("blur", () => { closeSugg(); if (foc !== null && !mqEl.value.trim()) mqEl.value = foc.label; });
dirEl.addEventListener("change", () => { opened = new Set(); show(); });
depthEl.addEventListener("change", () => { opened = new Set(); show(); });
consDepthEl.addEventListener("change", () => { applyConsumerDepth(); show(); });
window.addEventListener("resize", () => { if (mode !== "table") show(); else renderLegend(); });

// the URL hash holds the state: read at load and on Back / Forward
function applyHash() {
  const params = new URLSearchParams(location.hash.slice(1)), view = params.get("view"), wanted = params.get("focus");
  mode = ["table", "graph"].includes(view) ? view : "lineage";
  if (mode === "lineage") {
    // the level, then the box drilled into (`in=<level>:<key>`) or the focused box
    lvl = ["project", "dataset"].includes(params.get("level")) ? params.get("level") : "model";
    foc = null;
    trail = {};
    const inside = params.get("in") || "", sep = inside.indexOf(":");
    const wl = inside.slice(0, sep), wk = inside.slice(sep + 1);
    if (sep > 0 && LEVEL_ORDER.indexOf(wl) >= 0 && LEVEL_ORDER.indexOf(wl) < LEVEL_ORDER.indexOf(lvl)) {
      const key = wl === "model" ? +wk : wk, keys = descend(wl, [key], lvl);
      if (keys.length) foc = {keys, in: key, inLevel: wl, label: `${LEVELS[wl].label(key)} · ${plural(keys.length, LEVELS[lvl].unit)}`};
    } else if (wanted !== null && lvl === "model") {
      const i = N.findIndex(n => n.id === wanted);
      if (i >= 0) foc = {keys: [R(i)], label: nodeLabel(R(i))};
    } else if (wanted !== null && (lvl === "project" ? projects.includes(wanted) : dsMembers.has(wanted))) {
      foc = {keys: [wanted], label: LEVELS[lvl].label(wanted)};
    }
    if (foc === null) mqEl.value = "";
    dirEl.value = ["up", "down"].includes(params.get("dir")) ? params.get("dir") : "both";
    depthEl.value = ["1", "2", "3", "4", "5", "all"].includes(params.get("depth")) ? params.get("depth") : "";
    opened = new Set();
    return;
  }
  const cd = params.get("cdepth"), cdv = ["2", "3", "4", "5", "all"].includes(cd) ? (cd === "all" ? "" : cd) : "1";
  if (consDepthEl.value !== cdv) { consDepthEl.value = cdv; applyConsumerDepth(); }
  focusKey = wanted && (G.some(g => rowMatches(g, wanted)) || datasetLinks().some(o => linkHasFocus(o, wanted))) ? wanted : null;
  if (mode === "graph") level = params.get("level") === "dataset" ? "dataset" : "project";
}
window.addEventListener("popstate", () => { closeSugg(); applyHash(); show(); });
applyHash();
show();
if (mode === "lineage" && foc === null) mqEl.focus({preventScroll: true});
</script></body></html>
"""


def render_view(graph: LineageGraph) -> str:
    lineage = build_lineage_view(graph)
    index = {node.id: i for i, node in enumerate(lineage.nodes)}
    document = {
        "format_version": FORMAT_VERSION,
        "colors": {project.value: color for project, color in lineage.colors.items()},
        "top": [index[node_id] for node_id in lineage.most_read],
        "dataset_projects": {
            dataset: project.value for dataset, project in lineage.dataset_projects.items()
        },
        "nodes": [
            {
                "id": str(view_node.id),
                "p": view_node.project.value,
                "t": view_node.resource_type,
                "n": view_node.name,
                "r": view_node.relation,
                "d": view_node.dataset,
                "x": view_node.external,
                "o": None if view_node.own_producer is None else index[view_node.own_producer],
                "m": None if view_node.merged_into is None else index[view_node.merged_into],
            }
            for view_node in lineage.nodes
        ],
        "edges": [
            [
                index[edge.upstream],
                index[edge.downstream],
                edge.kind.value,
                edge.method_value,
                edge.status.value if edge.status else None,
                edge.reason,
            ]
            for edge in lineage.edges
        ],
    }
    payload = json.dumps(document, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")
    return _TEMPLATE.replace(_DATA_PLACEHOLDER, payload)
