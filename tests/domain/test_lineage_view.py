import re

from dbt_lineage_hub.domain.edge import Edge, EdgeKind, MatchMethod, MatchStatus
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage_view import (
    PALETTE,
    Direction,
    build_lineage_view,
    project_colors,
    traverse,
)
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.relation import RelationKey


def nid(project: str, unique_id: str) -> NodeId:
    return NodeId(ProjectId(project), unique_id)


def model(project: str, name: str) -> Node:
    return Node(
        nid(project, f"model.{project}.{name}"),
        ResourceType.MODEL,
        name,
        RelationKey("db", "sch", name),
        "table",
    )


def source(project: str, name: str) -> Node:
    return Node(
        nid(project, f"source.{project}.raw.{name}"),
        ResourceType.SOURCE,
        name,
        RelationKey("db", "sch", name),
    )


def declared(upstream: Node, downstream: Node) -> Edge:
    return Edge(upstream.id, downstream.id, EdgeKind.DECLARED)


def match(upstream: Node, downstream: Node) -> Edge:
    return Edge(
        upstream.id, downstream.id, EdgeKind.MATCH, MatchMethod.EXACT, MatchStatus.CONFIRMED
    )


def test_palette_is_stable_and_distinct_per_project() -> None:
    projects = [ProjectId(f"p{i:02}") for i in range(20)]
    colors = project_colors(projects)
    assert colors == project_colors(reversed(projects))
    assert len(set(colors.values())) == len(projects)
    assert [colors[p] for p in projects[:8]] == list(PALETTE)
    assert all(re.fullmatch(r"#[0-9a-f]{6}|hsl\(\d+,55%,48%\)", c) for c in colors.values())


def test_view_flags_external_sources_only() -> None:
    prod, cons = model("prod", "orders"), model("cons", "report")
    linked, lonely = source("cons", "orders"), source("cons", "nowhere")
    graph = LineageGraph(
        [prod, cons, linked, lonely], [match(prod, linked), declared(linked, cons)]
    )

    view = build_lineage_view(graph)

    assert {node.name for node in view.nodes if node.external} == {"nowhere"}
    orders = next(n for n in view.nodes if n.id == linked.id)
    assert orders.relation == "db.sch.orders"
    assert set(view.colors) == {ProjectId("cons"), ProjectId("prod")}


def _chain() -> tuple[list[NodeId], list[Edge]]:
    a, b, c = model("a", "m"), model("b", "m"), model("c", "m")
    s_b, s_c = source("b", "t"), source("c", "t")
    sibling = model("b", "sibling")
    edges = [
        match(a, s_b),
        declared(s_b, b),
        declared(s_b, sibling),
        match(b, s_c),
        declared(s_c, c),
    ]
    return [a.id, s_b.id, b.id, s_c.id, c.id, sibling.id], edges


def test_traverse_crosses_projects_by_direction() -> None:
    (a, s_b, b, s_c, c, sibling), edges = _chain()
    assert traverse(edges, a, Direction.DOWNSTREAM) == {a, s_b, b, sibling, s_c, c}
    assert traverse(edges, c, Direction.UPSTREAM) == {c, s_c, b, s_b, a}
    assert traverse(edges, b, Direction.BOTH) == {a, s_b, b, s_c, c}


def test_traverse_depth_limit() -> None:
    (a, s_b, b, _, _, sibling), edges = _chain()
    assert traverse(edges, a, Direction.DOWNSTREAM, 0) == {a}
    assert traverse(edges, a, Direction.DOWNSTREAM, 2) == {a, s_b, b, sibling}


def test_traverse_is_cycle_safe() -> None:
    x, y = model("p", "x"), model("p", "y")
    edges = [declared(x, y), declared(y, x)]
    assert traverse(edges, x.id) == {x.id, y.id}
    assert traverse(edges, x.id, Direction.UPSTREAM) == {x.id, y.id}
