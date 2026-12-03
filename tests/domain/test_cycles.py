from dbt_lineage_hub.domain.cycles import find_cycles, node_cycles, project_cycles
from dbt_lineage_hub.domain.edge import Edge, EdgeKind, MatchMethod, MatchStatus
from dbt_lineage_hub.domain.global_lineage import build_global_lineage
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.relation import RelationKey


def nid(project: str, unique_id: str) -> NodeId:
    return NodeId(ProjectId(project), unique_id)


def declared(up: NodeId, down: NodeId) -> Edge:
    return Edge(up, down, EdgeKind.DECLARED)


def match(up: NodeId, down: NodeId, status: MatchStatus = MatchStatus.CONFIRMED) -> Edge:
    return Edge(up, down, EdgeKind.MATCH, MatchMethod.EXACT, status)


def test_find_cycles_none_in_a_dag() -> None:
    assert find_cycles([("a", "b"), ("b", "c"), ("a", "c")]) == ()


def test_find_cycles_groups_members_sorted_and_ordered() -> None:
    edges = [("z", "y"), ("y", "z"), ("c", "b"), ("b", "a"), ("a", "c"), ("a", "z")]
    assert find_cycles(edges) == (("a", "b", "c"), ("y", "z"))


def test_find_cycles_reports_self_loop() -> None:
    assert find_cycles([("a", "a"), ("a", "b")]) == (("a",),)


def test_find_cycles_handles_long_chain_without_recursion_error() -> None:
    size = 5000
    edges = [(i, i + 1) for i in range(size)] + [(size, 0)]
    assert find_cycles(edges) == (tuple(range(size + 1)),)


def test_project_cycles_use_confirmed_cross_project_edges_only() -> None:
    a, b, c = nid("a", "model.a.x"), nid("b", "source.b.s"), nid("c", "source.c.s")
    edges = [
        match(a, b),
        match(b, nid("a", "source.a.s")),
        match(a, c, MatchStatus.PENDING),
        match(c, nid("a", "source.a.t"), MatchStatus.PENDING),
        declared(a, nid("a", "model.a.y")),
    ]
    assert project_cycles(edges) == ((ProjectId("a"), ProjectId("b")),)


def test_project_cycles_ignore_same_project_edges() -> None:
    a1, a2 = nid("a", "model.a.x"), nid("a", "source.a.s")
    assert project_cycles([match(a1, a2), match(a2, a1)]) == ()


def test_node_cycles_follow_declared_and_confirmed_edges() -> None:
    a, b, c = nid("a", "model.a.x"), nid("b", "source.b.s"), nid("b", "model.b.y")
    edges = [
        match(a, b),
        declared(b, c),
        declared(c, a),
        match(c, nid("z", "s"), MatchStatus.PENDING),
    ]
    assert node_cycles(edges) == ((a, c, b),)


def _lineage(project: str, *nodes: Node, edges: tuple[Edge, ...] = ()) -> ProjectLineage:
    return ProjectLineage(ProjectId(project), tuple(nodes), edges)


def test_global_lineage_reports_cross_project_cycle() -> None:
    a_model = Node(
        nid("a", "model.a.m"), ResourceType.MODEL, "m", RelationKey("db", "s1", "m"), "table"
    )
    a_source = Node(
        nid("a", "source.a.raw.n"), ResourceType.SOURCE, "n", RelationKey("db", "s2", "n")
    )
    b_model = Node(
        nid("b", "model.b.n"), ResourceType.MODEL, "n", RelationKey("db", "s2", "n"), "table"
    )
    b_source = Node(
        nid("b", "source.b.raw.m"), ResourceType.SOURCE, "m", RelationKey("db", "s1", "m")
    )
    a = _lineage("a", a_model, a_source, edges=(declared(a_source.id, a_model.id),))
    b = _lineage("b", b_model, b_source, edges=(declared(b_source.id, b_model.id),))

    _, report = build_global_lineage([a, b])

    assert report.project_cycles == ((ProjectId("a"), ProjectId("b")),)
    assert len(report.node_cycles) == 1
    assert len(report.node_cycles[0]) == 4
