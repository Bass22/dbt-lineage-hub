from dbt_lineage_hub.domain.edge import Edge, EdgeKind
from dbt_lineage_hub.domain.global_lineage import ManifestIssue, MatchReport, build_global_lineage
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.matching import Override
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.relation import RelationKey


def nid(project: str, unique_id: str) -> NodeId:
    return NodeId(ProjectId(project), unique_id)


def model(project: str, name: str, schema: str = "sch") -> Node:
    return Node(
        nid(project, f"model.{project}.{name}"),
        ResourceType.MODEL,
        name,
        RelationKey("db", schema, name),
        "table",
    )


def source(project: str, name: str, schema: str = "sch") -> Node:
    return Node(
        nid(project, f"source.{project}.raw.{name}"),
        ResourceType.SOURCE,
        name,
        RelationKey("db", schema, name),
    )


def declared(upstream: Node, downstream: Node) -> Edge:
    return Edge(upstream.id, downstream.id, EdgeKind.DECLARED)


def sample() -> tuple[LineageGraph, MatchReport]:
    """Covers every issue type, every match method and a source with two consumers."""
    orders_src = source("cons", "orders")
    report_a, report_b = model("cons", "report_a"), model("cons", "report_b")
    cons_nodes = [
        orders_src,
        report_a,
        report_b,
        source("cons", "dup"),
        source("cons", "nowhere"),
        source("cons", "moved", schema="other"),
        source("cons", "manual", schema="other"),
        source("cons", "self"),
        model("cons", "self"),
    ]
    cons = ProjectLineage(
        ProjectId("cons"),
        cons_nodes,
        [declared(orders_src, report_a), declared(orders_src, report_b)],
    )
    prod = ProjectLineage(
        ProjectId("prod"),
        [
            model("prod", "orders"),
            model("prod", "dup"),
            model("prod", "moved"),
            model("prod", "manual"),
        ],
        [],
    )
    other = ProjectLineage(ProjectId("other"), [model("other", "dup")], [])
    overrides = [
        Override(source("cons", "manual").id, model("prod", "manual").id, "validated by <owner>"),
        Override(source("cons", "ghost").id, model("prod", "orders").id, "bad"),
    ]
    graph, report = build_global_lineage([cons, prod, other], overrides)
    report = MatchReport(
        report.issues,
        report.project_view,
        (ManifestIssue(ProjectId("broken"), "broken.json: not found"),),
    )
    return graph, report
