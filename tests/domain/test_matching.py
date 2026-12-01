import pytest

from dbt_lineage_hub.domain.edge import Edge, EdgeKind, MatchMethod, MatchStatus
from dbt_lineage_hub.domain.global_lineage import build_global_lineage
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.matching import IssueKind, Override, match_sources
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.producer_index import ProducerIndex
from dbt_lineage_hub.domain.project_view import build_project_view
from dbt_lineage_hub.domain.relation import RelationKey


def nid(project: str, unique_id: str) -> NodeId:
    return NodeId(ProjectId(project), unique_id)


def model(project: str, name: str, schema: str = "s", db: str = "d", **kw: str) -> Node:
    return Node(
        nid(project, f"model.{project}.{name}"),
        ResourceType.MODEL,
        name,
        RelationKey(db, schema, name),
        kw.get("materialized", "table"),
    )


def source(project: str, name: str, schema: str = "s", db: str = "d") -> Node:
    return Node(
        nid(project, f"source.{project}.x.{name}"),
        ResourceType.SOURCE,
        name,
        RelationKey(db, schema, name),
    )


def kinds(nodes: list[Node], allow_candidate_edge: bool = False) -> list[tuple[IssueKind, NodeId]]:
    result = match_sources(nodes, allow_candidate_edge=allow_candidate_edge)
    return [(i.kind, i.source) for i in result.issues]


# T11
def test_index_excludes_ephemeral_sources_and_keeps_all_producers() -> None:
    eph = model("a", "e", materialized="ephemeral")
    src = source("a", "t")
    m1, m2 = model("a", "t"), model("b", "t")
    index = ProducerIndex([eph, src, m1, m2])

    assert index.by_relation(RelationKey("d", "s", "e")) == ()
    assert index.by_relation(RelationKey("d", "s", "t")) == (m1, m2)
    assert index.by_partial_key(("d", "t")) == (m1, m2)


# T12
def test_exact_match_creates_confirmed_edge() -> None:
    p, s = model("a", "t"), source("b", "t")
    result = match_sources([p, s])

    assert result.edges == (
        Edge(
            p.id, s.id, EdgeKind.MATCH, MatchMethod.EXACT, MatchStatus.CONFIRMED, "exact relation"
        ),
    )
    assert result.issues == ()


def test_different_schema_is_not_an_exact_match() -> None:
    result = match_sources([model("a", "t", schema="s1"), source("b", "t", schema="s2")])

    assert result.edges == ()


# T13
def test_same_project_producer_is_not_linked() -> None:
    p, s = model("a", "t"), source("a", "t")
    result = match_sources([p, s])

    assert result.edges == ()
    assert [(i.kind, i.producers) for i in result.issues] == [(IssueKind.SAME_PROJECT, (p.id,))]


# T14
def test_collision_between_projects_is_ambiguous() -> None:
    p1, p2, s = model("a", "t"), model("b", "t"), source("c", "t")
    result = match_sources([p1, p2, s])

    assert result.edges == ()
    assert [(i.kind, i.producers) for i in result.issues] == [(IssueKind.AMBIGUOUS, (p1.id, p2.id))]


# T15 / T16
def test_unique_candidate_is_reported_without_edge_by_default() -> None:
    p, s = model("a", "t", schema="s1"), source("b", "t", schema="s2")
    result = match_sources([p, s])

    assert result.edges == ()
    assert [(i.kind, i.producers) for i in result.issues] == [(IssueKind.CANDIDATE, (p.id,))]


def test_unique_candidate_becomes_pending_edge_when_allowed() -> None:
    p, s = model("a", "t", schema="s1"), source("b", "t", schema="s2")
    result = match_sources([p, s], allow_candidate_edge=True)

    assert [(e.upstream, e.downstream, e.method, e.status) for e in result.edges] == [
        (p.id, s.id, MatchMethod.CANDIDATE, MatchStatus.PENDING)
    ]
    assert [i.kind for i in result.issues] == [IssueKind.CANDIDATE]


def test_two_candidates_are_ambiguous() -> None:
    nodes = [model("a", "t", schema="s1"), model("b", "t", schema="s3"), source("c", "t", "s2")]

    assert kinds(nodes, allow_candidate_edge=True) == [(IssueKind.AMBIGUOUS, nodes[2].id)]


def test_same_table_in_another_database_is_external() -> None:
    s = source("b", "t", db="other")

    assert kinds([model("a", "t"), s]) == [(IssueKind.EXTERNAL, s.id)]


# T17
def test_override_creates_configured_edge_and_beats_candidate_and_exact() -> None:
    p, s = model("a", "t", schema="s1"), source("b", "t", schema="s2")
    exact = model("c", "t", schema="s2")
    result = match_sources(
        [p, s, exact], [Override(s.id, p.id, "validated")], allow_candidate_edge=True
    )

    assert result.edges == (
        Edge(
            p.id, s.id, EdgeKind.MATCH, MatchMethod.CONFIGURED, MatchStatus.CONFIRMED, "validated"
        ),
    )
    assert result.issues == ()


def test_override_to_same_project_producer_is_rejected() -> None:
    p, s = model("a", "other"), source("a", "t")
    result = match_sources([p, s], [Override(s.id, p.id, "r")])

    assert result.edges == ()
    assert IssueKind.INVALID_OVERRIDE in [i.kind for i in result.issues]


# T18
@pytest.mark.parametrize(
    "override",
    [
        Override(nid("b", "source.b.x.nope"), nid("a", "model.a.t"), "r"),
        Override(nid("b", "source.b.x.t"), nid("a", "model.a.nope"), "r"),
        Override(nid("b", "source.b.x.t"), nid("zzz", "model.zzz.t"), "r"),
        Override(nid("zzz", "source.zzz.x.t"), nid("a", "model.a.t"), "r"),
        Override(nid("b", "source.b.x.t"), nid("a", "model.a.e"), "r"),
    ],
)
def test_invalid_overrides_yield_issue_without_edge_or_crash(override: Override) -> None:
    nodes = [model("a", "t"), model("a", "e", materialized="ephemeral"), source("b", "t", "s2")]
    result = match_sources(nodes, [override])

    assert result.edges == ()
    assert IssueKind.INVALID_OVERRIDE in [i.kind for i in result.issues]


# T19
def test_external_source_is_kept_and_same_source_name_stays_distinct() -> None:
    s1 = Node(nid("a", "source.a.raw.t1"), ResourceType.SOURCE, "t1", RelationKey("d", "s", "t1"))
    s2 = Node(nid("a", "source.a.raw.t2"), ResourceType.SOURCE, "t2", RelationKey("d", "s", "t2"))
    graph, report = build_global_lineage([ProjectLineage(ProjectId("a"), [s1, s2], [])])

    assert graph.nodes == (s1, s2)
    assert [i.kind for i in report.issues] == [IssueKind.EXTERNAL] * 2


# T20
def match(up: str, down: str, status: MatchStatus = MatchStatus.CONFIRMED) -> Edge:
    return Edge(nid(up, "m"), nid(down, "s"), EdgeKind.MATCH, MatchMethod.EXACT, status, "r")


def test_project_view_direct_indirect_and_pending() -> None:
    a, b, c, d = (ProjectId(x) for x in "abcd")
    view = build_project_view(
        [a, b, c, d], [match("a", "b"), match("b", "c"), match("c", "d", MatchStatus.PENDING)]
    )

    assert view[a].consumers == {b}
    assert view[a].indirect_consumers == {c}
    assert view[c].producers == {b}
    assert view[c].indirect_producers == {a}
    assert view[c].pending_consumers == {d}
    assert view[d].pending_producers == {c}
    assert view[d].producers == frozenset()
    assert view[d].indirect_producers == frozenset()


# T21
def lineages() -> list[ProjectLineage]:
    prod = model("a", "t")
    src = source("b", "t")
    cons = model("b", "c")
    base = model("a", "base")
    return [
        ProjectLineage(ProjectId("a"), [base, prod], [Edge(base.id, prod.id, EdgeKind.DECLARED)]),
        ProjectLineage(ProjectId("b"), [src, cons], [Edge(src.id, cons.id, EdgeKind.DECLARED)]),
    ]


def test_build_global_lineage_chain_and_order_independence() -> None:
    graph, report = build_global_lineage(lineages())
    reversed_graph, reversed_report = build_global_lineage(reversed(lineages()))

    assert graph == reversed_graph
    assert report == reversed_report
    pairs = {(e.upstream.unique_id, e.downstream.unique_id) for e in graph.edges}
    assert ("model.a.t", "source.b.x.t") in pairs
    assert ("source.b.x.t", "model.b.c") in pairs
    assert ("model.a.base", "model.a.t") in pairs
    assert report.project_view[ProjectId("a")].consumers == {ProjectId("b")}


def test_duplicate_project_rejected() -> None:
    with pytest.raises(ValueError):
        build_global_lineage([*lineages(), *lineages()])
