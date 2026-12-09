import html
import io
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from dbt_lineage_hub.entrypoints.cli import main

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "manifests"
CANDIDATE_SOURCE = "source.project_002.source_033.table_1390"
CANDIDATE_PRODUCER = "model.project_001.table_1390"


def _build(config: Path, out: Path) -> int:
    return main(["build", "--config", str(config), "--out", str(out)], io.StringIO())


def _json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def _with_override(tmp_path: Path) -> Path:
    config = tmp_path / "config.yml"
    config.write_text(
        "version: 1\nprojects:\n"
        f"  - {{name: upstream, manifest: {FIXTURES / 'upstream.json'}}}\n"
        f"  - {{name: downstream, manifest: {FIXTURES / 'downstream.json'}}}\n"
        "overrides:\n"
        "  - consumer_project: downstream\n"
        f"    source_unique_id: {CANDIDATE_SOURCE}\n"
        "    producer_project: upstream\n"
        f"    producer_unique_id: {CANDIDATE_PRODUCER}\n"
        "    status: confirmed\n"
        "    reason: validated\n"
    )
    return config


def _match_edges(graph: Any, method: str) -> list[Any]:
    return [e for e in graph["edges"] if e["kind"] == "match" and e["method"] == method]


def test_acceptance_on_anonymized_fixtures(tmp_path: Path) -> None:
    out = tmp_path / "out"

    assert _build(FIXTURES / "config.yml", out) == 0
    graph, report = _json(out / "graph.json"), _json(out / "report.json")
    nodes = {(n["id"]["project"], n["id"]["unique_id"]): n for n in graph["nodes"]}

    def kind(ref: Any) -> str:
        return str(nodes[(ref["project"], ref["unique_id"])]["resource_type"])

    # model -> model dependencies are kept
    declared = [e for e in graph["edges"] if e["kind"] == "declared"]
    assert any(kind(e["upstream"]) == kind(e["downstream"]) == "model" for e in declared)

    # sources stay distinct from models and from each other, even with a shared source name
    sources = [n for n in graph["nodes"] if n["resource_type"] == "source"]
    manifest_sources = sum(
        len(_json(FIXTURES / name)["sources"]) for name in ("upstream.json", "downstream.json")
    )
    assert len(sources) == manifest_sources
    assert max(Counter(n["id"]["unique_id"].split(".")[2] for n in sources).values()) > 1

    # exact matches use the full rendered relation
    exact = _match_edges(graph, "exact")
    assert exact
    for edge in exact:
        producer = nodes[(edge["upstream"]["project"], edge["upstream"]["unique_id"])]
        source = nodes[(edge["downstream"]["project"], edge["downstream"]["unique_id"])]
        assert producer["relation"] == source["relation"]
    assert report["counters"]["match_methods"] == {"exact": len(exact)}

    # "same table, different schema" is reported and not linked without an override
    assert f"downstream:{CANDIDATE_SOURCE}" in {c["source"] for c in report["candidates"]}
    linked = {e["downstream"]["unique_id"] for e in graph["edges"] if e["kind"] == "match"}
    assert CANDIDATE_SOURCE not in linked

    # complete report
    assert report["unresolved_sources"] and report["same_project"]
    assert report["manifest_errors"] == [] and report["invalid_overrides"] == []

    # producer / consumer view per project
    assert report["project_view"]["downstream"]["producers"] == ["upstream"]
    assert report["project_view"]["upstream"]["consumers"] == ["downstream"]


def test_override_links_the_different_schema_case(tmp_path: Path) -> None:
    out = tmp_path / "out"

    assert _build(_with_override(tmp_path), out) == 0
    configured = _match_edges(_json(out / "graph.json"), "configured")

    assert [(e["upstream"]["unique_id"], e["downstream"]["unique_id"]) for e in configured] == [
        (CANDIDATE_PRODUCER, CANDIDATE_SOURCE)
    ]
    assert [e["status"] for e in configured] == ["confirmed"]


def test_outputs_are_deterministic_and_graph_view_shows_both_projects(tmp_path: Path) -> None:
    first, second = tmp_path / "one", tmp_path / "two"

    assert _build(FIXTURES / "config.yml", first) == 0
    assert _build(FIXTURES / "config.yml", second) == 0

    names = sorted(p.name for p in first.iterdir())
    assert len(names) == 6
    for name in names:
        assert (first / name).read_bytes() == (second / name).read_bytes()
    view = (first / "graph_view.html").read_text("utf-8")
    assert "upstream" in view and "downstream" in view
    assert "https://" not in view


def _embedded(html: str) -> Any:
    match = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    assert match
    return json.loads(match.group(1))


def test_model_lineage_view_shows_cross_project_dependencies(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _build(FIXTURES / "config.yml", out) == 0
    html = (out / "graph_view.html").read_text("utf-8")
    data = _embedded(html)
    nodes, edges = data["nodes"], data["edges"]

    assert "https://" not in html
    assert sorted(data["colors"]) == ["downstream", "upstream"]
    assert len(set(data["colors"].values())) == 2

    # walk upstream from every downstream model through declared + matching edges
    upstream_of: dict[int, list[int]] = {}
    for up, down, *_ in edges:
        upstream_of.setdefault(down, []).append(up)
    reached_producers: set[int] = set()
    for start, node in enumerate(nodes):
        if node["p"] != "downstream" or node["t"] != "model":
            continue
        seen, stack = {start}, [start]
        while stack:
            for parent in upstream_of.get(stack.pop(), ()):
                if parent not in seen:
                    seen.add(parent)
                    stack.append(parent)
        reached_producers |= {
            i for i in seen if nodes[i]["p"] == "upstream" and nodes[i]["t"] == "model"
        }

    assert reached_producers
    assert {nodes[i]["p"] for i in reached_producers} == {"upstream"}


def test_model_lineage_view_merges_exact_matches_on_fixtures(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _build(FIXTURES / "config.yml", out) == 0
    data = _embedded((out / "graph_view.html").read_text("utf-8"))
    nodes, edges = data["nodes"], data["edges"]

    exact = [(up, down) for up, down, kind, method, *_ in edges if method == "exact"]
    assert exact
    for up, down in exact:
        assert nodes[down]["m"] == up
        assert nodes[down]["t"] == "source" and nodes[down]["p"] != nodes[up]["p"]
    assert sum(node["m"] is not None and not node["x"] for node in nodes) == len(exact)


def test_graph_dataset_level_draws_each_built_dataset_once_on_fixtures(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _build(FIXTURES / "config.yml", out) == 0
    data = _embedded((out / "graph_view.html").read_text("utf-8"))
    nodes, edges, owners = data["nodes"], data["edges"], data["dataset_projects"]

    # an exact match lies inside one dataset box: the producer's project owns the source's dataset
    exact = [(up, down) for up, down, kind, method, *_ in edges if method == "exact"]
    assert exact
    assert all(owners[nodes[down]["d"]] == nodes[up]["p"] for up, down in exact)
    # only datasets that no single project builds may still be drawn under several projects
    shown: dict[str, set[str]] = {}
    for node in nodes:
        if node["d"]:
            shown.setdefault(node["d"], set()).add(owners.get(node["d"], node["p"]))
    split = {dataset for dataset, projects in shown.items() if len(projects) > 1}
    assert not split & set(owners)


def test_model_lineage_view_has_one_box_per_external_table_on_fixtures(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _build(FIXTURES / "config.yml", out) == 0
    nodes = _embedded((out / "graph_view.html").read_text("utf-8"))["nodes"]

    externals: dict[str, list[int]] = {}
    for i, node in enumerate(nodes):
        if node["x"] and node["r"]:
            externals.setdefault(node["r"], []).append(i)
    # fixtures: 16 external tables read by two sources of one project (no table read by both)
    shared = [members for members in externals.values() if len(members) > 1]
    assert len(shared) == 16
    for members in shared:
        heads = [i for i in members if nodes[i]["m"] is None]
        assert len(heads) == 1
        assert all(nodes[i]["m"] == heads[0] for i in members if i != heads[0])


def test_report_override_blocks_link_the_candidates_on_fixtures(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _build(FIXTURES / "config.yml", out) == 0
    candidates = _json(out / "report.json")["candidates"]
    page = (out / "report.html").read_text("utf-8")
    blocks = re.findall(r'<pre class="yaml">(.*?)</pre>', page, re.S)
    assert candidates and blocks

    # T100: the entries of the report, added under overrides:, turn the candidates into links
    config = tmp_path / "config.yml"
    config.write_text(
        "version: 1\nprojects:\n"
        f"  - {{name: upstream, manifest: {FIXTURES / 'upstream.json'}}}\n"
        f"  - {{name: downstream, manifest: {FIXTURES / 'downstream.json'}}}\n"
        "overrides:\n" + "".join(html.unescape(block) for block in blocks)
    )
    again = tmp_path / "again"
    assert _build(config, again) == 0
    assert _json(again / "report.json")["candidates"] == []
    configured = _match_edges(_json(again / "graph.json"), "configured")
    assert len(configured) == len(candidates)
