import pytest

from dbt_lineage_hub.domain.edge import Edge, EdgeKind, MatchMethod, MatchStatus
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.relation import RelationKey, RelationParseError
from tests.builders import declared


def node_id(unique_id: str, project: str = "p") -> NodeId:
    return NodeId(ProjectId(project), unique_id)


def make_node(
    unique_id: str, resource_type: ResourceType = ResourceType.MODEL, project: str = "p"
) -> Node:
    return Node(node_id(unique_id, project), resource_type, unique_id.split(".")[-1])


# T04
def test_ids_are_equal_by_value_and_sortable() -> None:
    assert ProjectId("a") == ProjectId("a")
    assert sorted([ProjectId("b"), ProjectId("a")]) == [ProjectId("a"), ProjectId("b")]
    assert node_id("model.x", "a") < node_id("model.x", "b") < node_id("model.y", "b")


@pytest.mark.parametrize("value", ["", "  "])
def test_empty_ids_are_rejected(value: str) -> None:
    with pytest.raises(ValueError):
        ProjectId(value)
    with pytest.raises(ValueError):
        NodeId(ProjectId("p"), value)


# T05
def test_relation_key_equality_and_partial_key() -> None:
    key = RelationKey("db", "sch", "tbl")

    assert key == RelationKey("db", "sch", "tbl")
    assert key != RelationKey("db", "other", "tbl")
    assert key.partial_key == RelationKey("db", "other", "tbl").partial_key == ("db", "tbl")


# T78
def test_relation_key_renders_relation_and_dataset() -> None:
    key = RelationKey("db", "sch", "tbl")

    assert str(key) == "db.sch.tbl"
    assert key.dataset == "db.sch"


# T78
def test_edge_helpers() -> None:
    a, b = node_id("a"), node_id("b")
    match = Edge(a, b, EdgeKind.MATCH, MatchMethod.EXACT, MatchStatus.CONFIRMED)
    pending = Edge(a, b, EdgeKind.MATCH, MatchMethod.CANDIDATE, MatchStatus.PENDING)

    assert match.is_match and not match.is_pending
    assert pending.is_match and pending.is_pending
    assert not declared(a, b).is_match and not declared(a, b).is_pending
    assert (match.method_value, pending.method_value) == ("exact", "candidate")
    assert declared(a, b).method_value is None


# T06
@pytest.mark.parametrize(
    "raw",
    ["db.sch.tbl", "`db`.`sch`.`tbl`", '"db"."sch"."tbl"', "[db].[sch].[tbl]", "`db.sch.tbl`"],
)
def test_parse_strips_quoting(raw: str) -> None:
    assert RelationKey.parse(raw) == RelationKey("db", "sch", "tbl")


@pytest.mark.parametrize("raw", ["", "tbl", "sch.tbl", "a.b.c.d", "db..tbl"])
def test_parse_rejects_wrong_segment_count(raw: str) -> None:
    with pytest.raises(RelationParseError, match=r"database\.schema\.identifier"):
        RelationKey.parse(raw)


# T07
@pytest.mark.parametrize(
    ("resource_type", "materialized", "expected"),
    [
        (ResourceType.MODEL, "table", True),
        (ResourceType.MODEL, "ephemeral", False),
        (ResourceType.SEED, None, True),
        (ResourceType.SNAPSHOT, "snapshot", True),
        (ResourceType.SOURCE, None, False),
    ],
)
def test_is_physical_producer(
    resource_type: ResourceType, materialized: str | None, expected: bool
) -> None:
    node = Node(node_id("x"), resource_type, "x", materialized=materialized)

    assert node.is_physical_producer is expected


# T08
def test_declared_edge_rejects_match_attributes() -> None:
    with pytest.raises(ValueError):
        Edge(node_id("a"), node_id("b"), EdgeKind.DECLARED, method=MatchMethod.EXACT)


def test_match_edge_requires_method_and_status() -> None:
    with pytest.raises(ValueError):
        Edge(node_id("a"), node_id("b"), EdgeKind.MATCH)
    with pytest.raises(ValueError):
        Edge(node_id("a"), node_id("b"), EdgeKind.MATCH, method=MatchMethod.EXACT)

    edge = Edge(
        node_id("a"),
        node_id("b"),
        EdgeKind.MATCH,
        method=MatchMethod.CONFIGURED,
        status=MatchStatus.CONFIRMED,
        reason="validated",
    )
    assert edge.reason == "validated"


# T09
def test_project_lineage_rejects_duplicate_unique_id() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        ProjectLineage(ProjectId("p"), [make_node("model.a"), make_node("model.a")], [])


def test_project_lineage_rejects_edge_to_unknown_node() -> None:
    with pytest.raises(ValueError, match="unknown node"):
        ProjectLineage(
            ProjectId("p"),
            [make_node("model.a")],
            [declared(node_id("model.a"), node_id("model.missing"))],
        )


def test_project_lineage_accepts_consistent_content() -> None:
    lineage = ProjectLineage(
        ProjectId("p"),
        [make_node("model.a"), make_node("model.b")],
        [declared(node_id("model.a"), node_id("model.b"))],
    )

    assert len(lineage.nodes) == 2
    assert len(lineage.edges) == 1


# T10
def test_graph_is_deterministic_whatever_insertion_order() -> None:
    nodes = [make_node("model.b", project="q"), make_node("model.a"), make_node("model.c")]
    edges = [
        declared(node_id("model.c"), node_id("model.a")),
        declared(node_id("model.a"), node_id("model.c")),
    ]

    assert LineageGraph(nodes, edges) == LineageGraph(nodes[::-1], edges[::-1])
    assert [n.id for n in LineageGraph(nodes, edges).nodes] == sorted(n.id for n in nodes)


def test_graph_removes_duplicate_edges_and_nodes() -> None:
    edge = declared(node_id("model.a"), node_id("model.b"))
    node = make_node("model.a")

    graph = LineageGraph([node, node], [edge, edge])

    assert graph.nodes == (node,)
    assert graph.edges == (edge,)
