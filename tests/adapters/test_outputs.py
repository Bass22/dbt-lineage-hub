import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from dbt_lineage_hub.adapters.edges_csv import render_edges_csv
from dbt_lineage_hub.adapters.graph_json import render_graph_json
from dbt_lineage_hub.adapters.graphml import NAMESPACE, render_graphml
from dbt_lineage_hub.adapters.local_manifest_reader import LocalManifestReader
from dbt_lineage_hub.adapters.report_html import render_html
from dbt_lineage_hub.adapters.report_json import render_report_json
from dbt_lineage_hub.adapters.serialization import write_text
from dbt_lineage_hub.application.ports import ManifestReadError
from dbt_lineage_hub.domain.global_lineage import build_global_lineage
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from tests.builders import model, source

from .sample import sample


# T33
def test_local_reader_reads_valid_manifest(tmp_path: Path) -> None:
    (tmp_path / "m.json").write_text(
        json.dumps(
            {
                "metadata": {},
                "nodes": {"model.p.m": {"resource_type": "model", "name": "m"}},
                "sources": {},
            }
        )
    )
    lineage = LocalManifestReader(tmp_path).read(ProjectId("p"), "m.json")
    assert [n.id.unique_id for n in lineage.nodes] == ["model.p.m"]


def test_local_reader_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ManifestReadError, match=r"nope\.json"):
        LocalManifestReader(tmp_path).read(ProjectId("p"), "nope.json")


def test_local_reader_invalid_manifest(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text("{nope")
    with pytest.raises(ManifestReadError, match="Invalid JSON"):
        LocalManifestReader(tmp_path).read(ProjectId("p"), "bad.json")


# T34
def test_graph_json_content_and_determinism(tmp_path: Path) -> None:
    graph, report = sample()
    first, second = tmp_path / "a" / "graph.json", tmp_path / "b.json"
    write_text(first, render_graph_json(graph, report))
    write_text(second, render_graph_json(graph, report))
    assert first.read_bytes() == second.read_bytes()
    data = json.loads(first.read_text())
    assert data["format_version"] == 1
    assert len(data["nodes"]) == len(graph.nodes)
    assert {e["method"] for e in data["edges"]} == {None, "exact", "configured"}
    assert list(data) == sorted(data)


# T35
def test_report_json_has_every_issue_type_and_project_view(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "report.json"
    write_text(path, render_report_json(graph, report))
    data = json.loads(path.read_text())
    assert data["manifest_errors"] == [{"project": "broken", "detail": "broken.json: not found"}]
    assert [i["source"] for i in data["unresolved_sources"]] == ["cons:source.cons.raw.nowhere"]
    assert [i["source"] for i in data["collisions"]] == ["cons:source.cons.raw.dup"]
    assert [i["source"] for i in data["candidates"]] == ["cons:source.cons.raw.moved"]
    assert [i["source"] for i in data["same_project"]] == ["cons:source.cons.raw.self"]
    assert [i["source"] for i in data["invalid_overrides"]] == ["cons:source.cons.raw.ghost"]
    assert data["counters"]["match_edges"] == 2
    assert data["counters"]["collisions"] == 1
    assert data["project_view"]["cons"]["producers"] == ["prod"]
    assert data["project_view"]["prod"]["consumers"] == ["cons"]
    assert data["project_cycles"] == []
    assert data["node_cycles"] == []
    assert data["counters"]["project_cycles"] == 0


def test_report_json_is_deterministic(tmp_path: Path) -> None:
    graph, report = sample()
    write_text(tmp_path / "1.json", render_report_json(graph, report))
    write_text(tmp_path / "2.json", render_report_json(graph, report))
    assert (tmp_path / "1.json").read_bytes() == (tmp_path / "2.json").read_bytes()


# T36
def test_edges_csv_one_row_per_consumer_and_consumerless_source(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "edges.csv"
    write_text(path, render_edges_csv(graph, report))
    rows = list(csv.DictReader(path.read_text().splitlines()))
    assert list(rows[0]) == [
        "upstream_project",
        "producer",
        "downstream_source",
        "consumer",
        "method",
        "status",
        "reason",
    ]
    orders = [r for r in rows if r["downstream_source"] == "source.cons.raw.orders"]
    assert [r["consumer"] for r in orders] == ["model.cons.report_a", "model.cons.report_b"]
    assert orders[0]["upstream_project"] == "prod"
    assert orders[0]["method"] == "exact"
    assert orders[0]["status"] == "confirmed"
    manual = [r for r in rows if r["downstream_source"] == "source.cons.raw.manual"]
    assert len(manual) == 1
    assert manual[0]["consumer"] == ""
    assert manual[0]["method"] == "configured"
    assert manual[0]["reason"] == "validated by <owner>"


# T37
def test_graphml_can_be_read_back(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "graph.graphml"
    write_text(path, render_graphml(graph, report))
    root = ET.parse(path).getroot()
    ns = {"g": NAMESPACE}
    keys = {k.get("id") for k in root.findall("g:key", ns)}
    assert {"node_resource_type", "node_project", "edge_method", "edge_status"} <= keys
    nodes = root.findall("g:graph/g:node", ns)
    edges = root.findall("g:graph/g:edge", ns)
    assert len(nodes) == len(graph.nodes)
    assert len(edges) == len(graph.edges)
    orders = next(n for n in nodes if n.get("id") == "cons:source.cons.raw.orders")
    data = {d.get("key"): d.text for d in orders.findall("g:data", ns)}
    assert data["node_resource_type"] == "source"
    assert data["node_relation"] == "db.sch.orders"
    exact = next(
        e
        for e in edges
        if e.get("source") == "prod:model.prod.orders"
        and e.get("target") == "cons:source.cons.raw.orders"
    )
    edge_data = {d.get("key"): d.text for d in exact.findall("g:data", ns)}
    assert edge_data["edge_method"] == "exact"
    assert edge_data["edge_status"] == "confirmed"


# T38
def test_report_html_sections_and_escaping(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "report.html"
    write_text(path, render_html(graph, report))
    html = path.read_text()
    for title in (
        "Summary",
        "Manifest errors",
        "Unresolved sources",
        "Collisions",
        "Candidates",
        "Invalid overrides",
        "Match edges",
        "Project view",
    ):
        assert f"<h2>{title}</h2>" in html
    assert "validated by &lt;owner&gt;" in html
    assert "<owner>" not in html
    assert "http://" not in html.replace("http://www.w3.org", "")
    assert "https://" not in html
    assert "<script" not in html


# T61
def test_report_html_explains_terms(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "report.html"
    write_text(path, render_html(graph, report))
    html = path.read_text()
    assert html.count('class="help">') >= 11
    for section in ("Collisions", "Candidates", "Unresolved sources", "Project cycles"):
        assert f'<h2>{section}</h2><span class="help">' in html
    for term in ("exact", "configured", "candidate", "confirmed", "pending"):
        assert f"<dt>{term}</dt>" in html
    second = tmp_path / "second.html"
    write_text(second, render_html(graph, report))
    assert second.read_bytes() == path.read_bytes()


# T65
def test_report_html_starts_with_summary_cards_and_section_navigation(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "report.html"
    write_text(path, render_html(graph, report))
    html = path.read_text()
    assert '<meta name="viewport"' in html
    assert '<div class="stat"><b>2</b><span>Match edges</span></div>' in html
    assert '<a class="stat err" href="#manifest_errors"><b>1</b>' in html
    assert '<a class="stat warn" href="#collisions"><b>1</b>' in html
    assert '<a class="stat zero" href="#node_cycles"><b>0</b>' in html
    for key, title, count in (
        ("manifest_errors", "Manifest errors", 1),
        ("collisions", "Collisions", 1),
        ("node_cycles", "Node cycles", 0),
        ("match_edges", "Match edges", 2),
    ):
        assert f'<section id="{key}">' in html
        link = rf'<a href="#{key}">{title}<span class="count[^"]*">{count}</span></a>'
        assert re.search(link, html)
    assert '<a href="#glossary">Glossary</a>' in html
    assert html.index('<section id="summary">') < html.index('<section id="glossary">')


def test_report_html_badges_and_empty_columns(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "report.html"
    write_text(path, render_html(graph, report))
    html = path.read_text()
    for term in ("exact", "configured", "confirmed"):
        assert f'<span class="badge {term}">{term}</span>' in html
    unresolved = re.search(r'<section id="unresolved_sources">.*?</section>', html, re.S)
    assert unresolved
    assert "<th>Source</th>" in unresolved.group(0)
    assert "<th>Producers</th>" not in unresolved.group(0)
    # identifiers may wrap after their separators only
    assert "<code>cons:<wbr>source.<wbr>cons.<wbr>raw.<wbr>nowhere</code>" in unresolved.group(0)
    collisions = re.search(r'<section id="collisions">.*?</section>', html, re.S)
    assert collisions
    producers = re.findall(r"<code>(.*?)</code>", collisions.group(0).replace("<wbr>", ""))
    assert producers == ["cons:source.cons.raw.dup", "other:model.other.dup", "prod:model.prod.dup"]


def test_report_html_folds_long_sections(tmp_path: Path) -> None:
    sources = [source("cons", f"t{i:02}") for i in range(21)]
    graph, report = build_global_lineage([ProjectLineage(ProjectId("cons"), sources, [])], [])
    path = tmp_path / "report.html"

    write_text(path, render_html(graph, report))

    html = path.read_text()
    # T97: more than 20 entries are folded (native details, no script); short, empty ones are open
    assert '<section id="unresolved_sources"><details><summary>' in html
    assert '<section id="collisions"><details open><summary>' in html
    assert '<h2>Unresolved sources</h2><span class="help">' in html
    assert "<script" not in html


def test_report_html_puts_what_to_handle_first_and_candidates_ready_to_validate(
    tmp_path: Path,
) -> None:
    graph, report = sample()
    path = tmp_path / "report.html"

    write_text(path, render_html(graph, report))

    html = path.read_text()
    # T100: to fix, then to review, then information
    order = ["manifest_errors", "invalid_overrides", "collisions", "candidates", "project_cycles"]
    order += ["node_cycles", "unresolved_sources", "same_project", "match_edges", "project_view"]
    positions = [html.index(f'<section id="{key}">') for key in order]
    assert positions == sorted(positions)
    candidates = re.search(r'<section id="candidates">.*?</section>', html, re.S)
    assert candidates
    section = candidates.group(0)
    # one group per pair of projects, relations side by side with the differing part highlighted
    assert '<summary><b>cons</b> ← <b>prod</b> <span class="count">1</span></summary>' in section
    assert "db.<wbr><mark>other</mark>.<wbr>moved" in section
    assert "db.<wbr><mark>sch</mark>.<wbr>moved" in section
    # the override entries to add once validated, selected in one click
    assert '<pre class="yaml">  - consumer_project: &quot;cons&quot;' in section
    assert "    producer_unique_id: &quot;model.prod.moved&quot;" in section


def test_report_html_groups_unresolved_sources_by_dataset(tmp_path: Path) -> None:
    built = model("prod", "orders", schema="sales")
    missing = source("cons", "refunds", schema="sales")
    raw = [source("cons", f"e{i}", schema="raw") for i in range(2)]
    landing = source("prod", "landing", schema="sales")
    cons = ProjectLineage(ProjectId("cons"), [missing, *raw], [])
    prod = ProjectLineage(ProjectId("prod"), [built, landing], [])
    graph, report = build_global_lineage([cons, prod], [])
    path = tmp_path / "report.html"

    write_text(path, render_html(graph, report))

    html = path.read_text()
    unresolved = re.search(r'<section id="unresolved_sources">.*?</section>', html, re.S)
    assert unresolved
    section = unresolved.group(0)
    # T101: another project's source in a dataset built in the hub comes first, flagged
    flagged = '<b>db.sales</b> <span class="badge warn">built by prod</span> <span class="count">1'
    assert flagged in section
    assert section.index(flagged) < section.index('<b>db.raw</b> <span class="count">2')
    # a project's own source in its own dataset (a table loaded outside dbt) is not flagged
    assert '<b>db.sales</b> <span class="count">1</span>' in section


def test_report_html_groups_links_by_project(tmp_path: Path) -> None:
    graph, report = sample()
    path = tmp_path / "report.html"

    write_text(path, render_html(graph, report))

    html = path.read_text()
    sections = dict(re.findall(r'<section id="(\w+)">(.*?)</section>', html, re.S))
    # T102: same-project sources by project, match edges by pair of projects with their methods
    assert '<summary><b>cons</b> <span class="count">1</span></summary>' in sections["same_project"]
    methods = '<span class="badge configured">1 configured</span> '
    methods += '<span class="badge exact">1 exact</span>'
    pair = f'<summary><b>prod</b> → <b>cons</b> {methods} <span class="count">2</span></summary>'
    assert pair in sections["match_edges"]
    # the projects linked to no other are listed on one line
    assert 'Not linked to any other project (1): <span class="chip">other</span>' in html
    assert "<strong>other</strong>" not in sections["project_view"]
