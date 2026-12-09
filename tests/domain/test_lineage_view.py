import math
import re
from itertools import combinations

from dbt_lineage_hub.domain.edge import Edge, EdgeKind, MatchMethod, MatchStatus
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage_view import (
    PALETTE,
    Direction,
    _oklab,
    build_lineage_view,
    dataset_builders,
    dataset_projects,
    external_merge_map,
    merge_map,
    most_read,
    project_colors,
    project_links,
    traverse,
)
from dbt_lineage_hub.domain.node import Node
from tests.builders import declared, match, model, source


def _distance(a: str, b: str) -> float:
    return math.dist(_oklab(a), _oklab(b))


def test_every_project_has_its_own_stable_color() -> None:
    projects = [ProjectId(f"p{i:02}") for i in range(40)]
    colors = project_colors(projects)
    assert colors == project_colors(reversed(projects))
    assert len(set(colors.values())) == len(projects)
    # the 30 palette colors come first, then generated hues
    assert set(PALETTE) == {c for c in colors.values() if c.startswith("#")}
    assert all(re.fullmatch(r"#[0-9a-f]{6}|hsl\(\d+,55%,48%\)", c) for c in colors.values())


def test_projects_seen_together_get_far_apart_colors() -> None:
    hub, readers = ProjectId("hub"), [ProjectId(f"r{i}") for i in range(5)]
    links = {frozenset((hub, r)): 3 for r in readers}
    links |= {frozenset((a, b)): 1 for a, b in combinations(readers, 2)}
    unrelated = [ProjectId(f"a{i:02}") for i in range(20)]

    colors = project_colors([hub, *readers, *unrelated], links)

    assert colors[hub] == PALETTE[0]  # the most linked project is served first
    together = [colors[p] for p in (hub, *readers)]
    assert min(_distance(a, b) for a, b in combinations(together, 2)) >= 0.16
    assert len(set(colors.values())) == 26
    # without the links, the same six projects would get closer colors
    alone = project_colors([hub, *readers, *unrelated])
    apart = [alone[p] for p in (hub, *readers)]
    assert min(_distance(a, b) for a, b in combinations(apart, 2)) < 0.16


def test_project_links_count_matches_and_tables_read_together() -> None:
    prod, items = model("prod", "orders"), model("prod", "items")
    a, b, own = source("a", "orders"), source("b", "orders"), source("prod", "items")
    report = model("a", "report")
    graph = LineageGraph(
        [prod, items, a, b, own, report],
        [match(prod, a), match(prod, b), declared(a, report), declared(own, items)],
    )
    p, pa, pb = ProjectId("prod"), ProjectId("a"), ProjectId("b")

    assert project_links(graph) == {
        frozenset((p, pa)): 1,
        frozenset((p, pb)): 1,
        frozenset((pa, pb)): 1,  # both read prod.orders
    }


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


def test_same_project_source_is_not_external_and_names_its_producer() -> None:
    producer, reader = model("p", "orders"), source("p", "orders")
    graph = LineageGraph([producer, reader], [])

    view = build_lineage_view(graph)

    shown = next(n for n in view.nodes if n.id == reader.id)
    assert not shown.external
    assert shown.own_producer == producer.id
    assert next(n for n in view.nodes if n.id == producer.id).own_producer is None


def test_ambiguous_same_project_relation_stays_external() -> None:
    first, second = model("p", "orders"), model("p", "orders_copy")
    twin = Node(second.id, second.resource_type, second.name, first.relation, "table")
    reader = source("p", "orders")
    graph = LineageGraph([first, twin, reader], [])

    shown = next(n for n in build_lineage_view(graph).nodes if n.id == reader.id)

    assert shown.external
    assert shown.own_producer is None


def test_matched_source_has_no_own_producer() -> None:
    prod, local = model("prod", "orders"), model("cons", "orders")
    linked = source("cons", "orders")
    graph = LineageGraph([prod, local, linked], [match(prod, linked)])

    shown = next(n for n in build_lineage_view(graph).nodes if n.id == linked.id)

    assert not shown.external
    assert shown.own_producer is None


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


def test_view_merges_exact_matches_only() -> None:
    prod = model("prod", "orders")
    exact, configured, pending = source("a", "orders"), source("b", "orders"), source("c", "orders")
    edges = [
        match(prod, exact),
        Edge(
            prod.id,
            configured.id,
            EdgeKind.MATCH,
            MatchMethod.CONFIGURED,
            MatchStatus.CONFIRMED,
            "ok",
        ),
        Edge(
            prod.id, pending.id, EdgeKind.MATCH, MatchMethod.CANDIDATE, MatchStatus.PENDING, "maybe"
        ),
    ]
    view = build_lineage_view(LineageGraph([prod, exact, configured, pending], edges))

    merged = {n.id: n.merged_into for n in view.nodes}
    assert merged == {prod.id: None, exact.id: prod.id, configured.id: None, pending.id: None}
    assert merge_map(view.edges) == {exact.id: prod.id}


def test_dataset_projects_name_the_only_project_building_tables_in_a_dataset() -> None:
    built = model("prod", "orders", schema="sales")
    read = source("cons", "orders", schema="sales")
    unmodeled = source("cons", "refunds", schema="sales")
    shared = [model("a", "x", schema="shared"), model("b", "y", schema="shared")]
    external = source("cons", "events", schema="landing")
    ephemeral = model("cons", "tmp", schema="scratch", materialized="ephemeral")
    nodes = [built, read, unmodeled, *shared, external, ephemeral]
    graph = LineageGraph(nodes, [match(built, read)])

    owners = dataset_projects(graph.nodes)

    # built by several projects, by none (external), or only by ephemeral models: no project
    assert owners == {"db.sales": ProjectId("prod")}
    assert build_lineage_view(graph).dataset_projects == owners


def test_dataset_builders_list_every_project_building_tables_in_a_dataset() -> None:
    nodes = [model("a", "x", schema="shared"), model("b", "y", schema="shared")]
    nodes += [model("a", "z", schema="own"), source("c", "events", schema="raw")]

    builders = dataset_builders(nodes)

    assert builders == {"db.own": {ProjectId("a")}, "db.shared": {ProjectId("a"), ProjectId("b")}}
    assert dataset_projects(nodes) == {"db.own": ProjectId("a")}


def test_view_merges_the_external_sources_of_one_table() -> None:
    a, copy = source("a", "events", schema="raw"), source("a", "events_copy", schema="raw")
    twin = Node(copy.id, copy.resource_type, copy.name, a.relation)
    b, lonely = source("b", "events", schema="raw"), source("c", "clicks", schema="raw")
    prod, matched = model("p", "orders"), source("b", "orders")
    report_a, report_b = model("a", "report"), model("b", "report")
    nodes = [a, twin, b, lonely, prod, matched, report_a, report_b]
    edges = [declared(a, report_a), declared(b, report_b), match(prod, matched)]

    view = build_lineage_view(LineageGraph(nodes, edges))

    # external sources of one relation share the box of the first by id, whatever their project
    assert external_merge_map(view.nodes) == {twin.id: a.id, b.id: a.id}
    assert view.merged == {twin.id: a.id, b.id: a.id, matched.id: prod.id}
    # the external table box reaches the readers of every project
    reached = traverse(view.edges, b.id, Direction.DOWNSTREAM, None, view.merged)
    assert reached == {a.id, report_a.id, report_b.id}


def test_traverse_with_merge_map_counts_merged_matches_as_no_level() -> None:
    (a, s_b, b, s_c, c, sibling), edges = _chain()
    merged = merge_map(edges)
    assert merged == {s_b: a, s_c: b}

    assert traverse(edges, a, Direction.DOWNSTREAM, 1) == {a, s_b}
    assert traverse(edges, a, Direction.DOWNSTREAM, 1, merged) == {a, b, sibling}
    assert traverse(edges, c, Direction.UPSTREAM, None, merged) == {c, b, a}
    # a merged source stands for its producer's box
    assert traverse(edges, s_b, Direction.UPSTREAM, None, merged) == {a}


def test_traverse_opened_nodes_show_their_next_level_past_the_depth() -> None:
    (a, _, b, s_c, c, sibling), edges = _chain()
    merged = merge_map(edges)

    assert traverse(edges, a, Direction.DOWNSTREAM, 1, merged) == {a, b, sibling}
    # a branch opened in the view: its next level is shown, the others stay cut
    assert traverse(edges, a, Direction.DOWNSTREAM, 1, merged, opened={b}) == {a, b, sibling, c}
    # an opened merged source stands for its box
    assert traverse(edges, c, Direction.UPSTREAM, 1, merged, opened={s_c}) == {c, b, a}


def test_most_read_ranks_tables_by_reading_projects() -> None:
    wide, narrow, tie = model("p", "wide"), model("p", "narrow"), model("p", "tie")
    pending = Edge(
        tie.id,
        source("c", "tie").id,
        EdgeKind.MATCH,
        MatchMethod.CANDIDATE,
        MatchStatus.PENDING,
        "?",
    )
    edges = [
        *(match(wide, source(project, "wide")) for project in ("a", "b", "c")),
        *(match(narrow, s) for s in (source("a", "narrow"), source("b", "n1"), source("b", "n2"))),
        *(match(tie, source(project, "tie")) for project in ("a", "b")),
        pending,
    ]

    # 3 reading projects first; then 2, more sources first (narrow: 3, tie: 2);
    # a pending candidate is not a read
    assert most_read(edges) == (wide.id, narrow.id, tie.id)
    assert most_read(edges, limit=1) == (wide.id,)
    assert most_read([declared(wide, narrow)]) == ()


def test_most_read_shows_one_table_per_producer_project_first() -> None:
    p1, p2, p3, q1 = model("p", "t1"), model("p", "t2"), model("p", "t3"), model("q", "t1")
    edges = [
        *(match(table, source(project, table.name)) for table in (p1, p2, p3) for project in "abc"),
        *(match(q1, source(project, "q1")) for project in "ab"),
    ]

    # q's best table comes before p's other tables, even though they are read by more projects
    assert most_read(edges) == (p1.id, q1.id, p2.id, p3.id)
    assert most_read(edges, limit=2) == (p1.id, q1.id)
