import json
import re
from pathlib import Path
from typing import Any

from dbt_lineage_hub.adapters.graph_view_html import render_view
from dbt_lineage_hub.adapters.serialization import write_text
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.node import Node, ResourceType
from tests.builders import declared, match, model, nid, source

from .sample import sample


def _embedded(html: str) -> dict[str, Any]:
    match = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    assert match
    data: dict[str, Any] = json.loads(match.group(1))
    return data


def test_graph_view_embeds_graph_and_is_self_contained(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "sub" / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    data = _embedded(html)
    assert len(data["nodes"]) == len(graph.nodes)
    assert len(data["edges"]) == len(graph.edges)
    assert any(edge[2] == "match" for edge in data["edges"])
    # T105: one lineage view, shown as a graph or a table
    assert 'name="view"' not in html
    for display in ("graph", "table"):
        assert f'name="disp" value="{display}"' in html
    assert "src=" not in html
    assert "https://" not in html.replace("http://www.w3.org/2000/svg", "")


def test_graph_view_legend_toggle_filters_every_level(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # a hidden project leaves every level and both displays
    assert "shown: k => !hidden.has(k)," in html and "shown: k => !hidden.has(ownerOf(k))," in html
    assert (
        "hidden.has(s.dataset.p) ? hidden.delete(s.dataset.p) : hidden.add(s.dataset.p);\n  show();"
        in html
    )
    # the legend follows the boxes shown and the hidden projects, measured once the view is drawn
    assert "const present = lineageProjects, row = row2El;" in html
    assert "renderLineage();\n  renderLegend();" in html


# T66
def test_graph_view_layout_has_zoom_controls_hint_and_legend_buttons(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    assert '<meta name="viewport"' in html
    for action in ("in", "out", "fit"):
        assert f'<button type="button" data-z="{action}"' in html
    assert '<div id="hint"' in html
    assert '<button type="button" data-p=' in html
    assert "prefers-reduced-motion" in html
    bar = re.search(r'<header id="bar">(.*?)</header>', html, re.S)
    assert bar
    assert bar.group(1).count('<div class="row">') == 2
    controls, legend = bar.group(1).split('<div class="row">')[1:]
    assert 'name="lvl"' in controls and 'name="disp"' in controls
    assert 'id="legend"' in legend and 'id="stats"' in legend


def test_graph_view_embeds_intra_project_dependencies(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    data = _embedded(path.read_text(encoding="utf-8"))
    nodes = data["nodes"]
    assert any(
        edge[2] == "declared" and nodes[edge[0]]["p"] == nodes[edge[1]]["p"]
        for edge in data["edges"]
    )


def test_graph_view_embeds_lineage_data(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    data = _embedded(path.read_text(encoding="utf-8"))
    assert sorted(data["colors"]) == ["cons", "other", "prod"]
    assert len(set(data["colors"].values())) == 3
    external = {node["n"] for node in data["nodes"] if node["x"]}
    assert external == {"dup", "nowhere", "moved"}
    # a source read from its own project is not external: it points at its producer
    owned = {
        node["n"]: data["nodes"][node["o"]]["id"] for node in data["nodes"] if node["o"] is not None
    }
    assert owned == {"self": "cons:model.cons.self"}
    reasons = {edge[5] for edge in data["edges"] if edge[3] == "configured"}
    assert reasons == {"validated by <owner>"}


def test_graph_view_is_deterministic_and_escapes_script_end(tmp_path: Path) -> None:
    graph, _ = sample()
    first, second = tmp_path / "a.html", tmp_path / "b.html"
    write_text(first, render_view(graph))
    write_text(second, render_view(graph))
    assert first.read_bytes() == second.read_bytes()

    node = Node(nid("p", "model.p.x"), ResourceType.MODEL, "</script><b>", None, "table")
    write_text(first, render_view(LineageGraph([node], [])))
    html = first.read_text(encoding="utf-8")
    assert html.count("</script>") == 2
    assert _embedded(html)["nodes"][0]["n"] == "</script><b>"


def test_graph_view_embeds_same_table_merge(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    data = _embedded(html)
    exact = {down: up for up, down, kind, method, *_ in data["edges"] if method == "exact"}
    assert exact
    assert {i: n["m"] for i, n in enumerate(data["nodes"]) if n["m"] is not None} == exact
    # node type is shown by shape, with a legend; the prototype switches are gone
    for label in ("model", "source", "seed", "model read as a source", "snapshot"):
        assert f"{label}</span>" in html
    assert "rs=" not in html and "Merge same table" not in html


def test_graph_view_opens_on_the_lineage_with_entry_points(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T105: one view; an older link to the Table or Graph view opens the lineage of all projects
    assert 'name="view"' not in html and '<div id="table"' in html
    # T104: with no focus, the lineage of all projects; the tables read by the most projects are the
    # suggestions of an empty search
    assert 'id="welcome"' not in html and "function renderOverview() {" in html
    assert "function suggestDefaults() {" in html
    data = _embedded(html)
    ids = [node["id"] for node in data["nodes"]]
    assert data["top"] and all(ids[i].split(":", 1)[1].startswith("model.") for i in data["top"])


def test_graph_view_project_level_has_one_link_per_project_pair(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T91, then T103: one link per (producer project, consumer project), its tables summed
    assert "const id = `${p}>${q}`, o = projEdge.get(id) || projEdge.set(id, {u: p, v: q," in html


def test_graph_view_dataset_level_has_one_box_per_dataset(tmp_path: Path) -> None:
    built, read = model("prod", "orders", schema="sales"), source("cons", "orders", schema="sales")
    report = model("cons", "report", schema="marts")
    graph = LineageGraph([built, read, report], [match(built, read), declared(read, report)])
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    assert _embedded(html)["dataset_projects"] == {"db.marts": "cons", "db.sales": "prod"}
    # T93: a dataset built by a single project is that project's box, for its readers too
    assert "const dsOf = i => `${(N[i].d && datasetProject.get(N[i].d)) || N[i].p}|" in html
    # the database is hidden only when it is the project's own one
    assert "return db === dbOf.get(ownerOf(k)) ? ds.slice(db.length + 1) : ds;" in html


def test_graph_view_search_lists_one_suggestion_per_box_and_keeps_history(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T94: own suggestion list, one entry per box (a merged source is not listed again)
    assert "<datalist" not in html
    assert 'role="combobox"' in html and '<ul id="msug"' in html and 'role="listbox"' in html
    assert "N.forEach((n, i) => { if (n.m === null) boxIds.push(i); });" in html
    # typing and erasing never change the view; the title goes back to the start screen
    assert 'mqEl.addEventListener("input", suggest);' in html
    assert "lin = null; show(); return;" not in html
    assert '<a id="home" class="brand" href="#view=lineage"' in html
    # Back / Forward: a navigation adds a history entry, the hash is read again on popstate
    assert "history.pushState" in html
    popstate = 'window.addEventListener("popstate", () => { closeSugg(); applyHash(); show(); });'
    assert popstate in html


def test_graph_view_boxes_show_the_project_rather_than_the_database(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T95: lineage boxes show the project and schema; the relation, with the database, is on hover
    assert 'el("tspan", {class: "pj", style: `fill:${darker(n.p)}`}, sub)' in html
    assert 'cut(n.r || "no relation", 44)' not in html
    # suggestions and Graph project boxes: the project, not the database
    assert '<span class="pj" style="color:${shared ? "var(--muted)" : darker(n.p)}">' in html
    assert "plainBox(g, color(k), 10, k, `${models} · ${datasets}`" in html


def test_graph_view_legend_is_one_line_with_the_rest_behind_more(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T96: one line; the projects that do not fit behind "+N", which opens the full list
    assert "#legend{display:flex;flex:0 1 auto;flex-wrap:nowrap;" in html
    assert 'id="legendmore"' in html and 'id="legendpanel"' in html and 'id="lpq"' in html
    assert "function renderPanel()" in html and "legendall" not in html
    # the line and shape legend folds into a "Key" button when the row is too narrow
    assert 'id="keybtn"' in html and 'row.classList.toggle("foldkey", fold);' in html


def test_graph_view_embeds_one_box_per_external_table(tmp_path: Path) -> None:
    a, b = source("a", "events", schema="raw"), source("b", "events", schema="raw")
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(LineageGraph([a, b], [])))

    html = path.read_text(encoding="utf-8")
    nodes = _embedded(html)["nodes"]
    ids = [node["id"] for node in nodes]
    # T98: the external sources of one table share a box; read by several projects, it is neutral
    assert nodes[ids.index(str(b.id))]["m"] == ids.index(str(a.id))
    assert "const sharedExt = i =>" in html


def test_graph_view_lineage_depth_is_automatic_with_branches_on_demand(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T99: automatic depth by default (whole lineage up to 60 boxes); unlimited, 1-5 on demand
    options = '<option value="">Depth: auto</option><option value="all">Depth: unlimited</option>'
    assert options in html
    assert "const AUTO_MAX = 60;" in html and "function autoDepth(" in html
    # a box with hidden neighbours shows "+k"; a click opens the next level of that branch only
    assert 'class: "expand"' in html and "opened.add(k);" in html
    assert "if (limit !== null && d >= limit && !open.has(c)) continue;" in html


def test_graph_view_legend_list_stays_open_while_toggling(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T108: the list is drawn again on each change; the path of a click is taken when it happens
    assert "const path = e.composedPath();" in html
    assert 'e.target.closest("#legendpanel, #legendmore")' not in html
    # the list opens under its button
    assert "panelEl.style.left = " in html
    # the line keeps a prefix: from the first project that does not fit, every one goes behind "+N";
    # N counts the projects of the view, not the hidden ones listed to be shown again
    assert 'chips.slice(first).forEach(b => b.classList.add("cut"));' in html
    behind_more = 'b => b.classList.contains("cut") && !hidden.has(b.dataset.p);'
    assert f"const behindMore = {behind_more}" in html
    assert "const behind = [...legendEl.children].filter(behindMore).length;" in html


def test_graph_view_lineage_has_three_levels(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T103: the same lineage for projects, datasets and models, chosen with one switch
    assert '<span id="lvlsw" class="seg" role="radiogroup" aria-label="Level">' in html
    for level in ("project", "dataset", "model"):
        assert f'name="lvl" value="{level}"' in html
    assert "const LEVELS = {" in html and "function walkFrom(starts, next, limit, open) {" in html
    # the focused box opens its content one level down; zooming out and back in keeps the place
    assert 'class: "drill"' in html and "function zoomTo(target) {" in html
    assert "let trail = {};" in html
    # the level and the box opened are kept in the URL
    assert 'hash += "&in=" + encodeURIComponent(`${foc.inLevel}:${foc.in}`);' in html


def test_graph_view_starts_on_the_lineage_of_all_projects(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T104: no start screen; every linked project in layers, the others underneath
    assert '<section id="welcome"' not in html
    assert "function renderOverview() {" in html and "Not linked to any other project" in html
    # the level switch stays, on Projects: the other levels need a focus
    assert 'r.disabled = home && r.value !== "project";' in html
    # an empty search lists the tables read by the most projects
    assert "if (!q) { suggestDefaults(); return; }" in html


def test_graph_view_shows_the_lineage_as_a_graph_or_a_table(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T105: the former Table and Graph views are a display and two levels of the lineage
    for gone in ('id="q"', 'id="level"', 'id="cdepth"', 'id="focus"', "function renderGraph("):
        assert gone not in html
    assert '<span id="dispsw" class="seg" role="radiogroup" aria-label="Display">' in html
    assert "function renderLineageTable(L, column) {" in html
    assert "function renderOverviewTable() {" in html
    # the display is kept in the URL
    assert 'if (disp === "table") hash += "&display=table";' in html


def test_graph_view_search_shows_the_path_of_the_focus(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T106: out of editing, the search field shows project > dataset > box; a part zooms out to it
    assert '<div id="crumbs" class="off"></div>' in html
    assert "function pathOf(level, key) {" in html
    assert "#mqwrap.editing #crumbs{display:none}" in html
    assert "if (b) zoomTo(b.dataset.zl);" in html
    assert "renderCrumbs();" in html


def test_graph_view_search_finds_projects_and_datasets(tmp_path: Path) -> None:
    graph, _ = sample()
    path = tmp_path / "graph_view.html"

    write_text(path, render_view(graph))

    html = path.read_text(encoding="utf-8")
    # T107: projects and datasets are suggested too, and open the lineage at their level
    assert 'placeholder="Search a project, dataset, model or table"' in html
    assert '...projects.map(p => ({kind: "project", key: p,' in html
    assert '...[...dsMembers.keys()].map(k => ({kind: "dataset", key: k,' in html
    assert 'if (o.kind === "model") openLineage(o.key); else focusOn(o.kind, [o.key]);' in html
