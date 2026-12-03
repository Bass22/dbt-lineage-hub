from dbt_lineage_hub.domain.global_lineage import ManifestIssue, MatchReport, build_global_lineage
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.matching import Override
from tests.builders import declared, model, source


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
    return build_global_lineage(
        [cons, prod, other],
        overrides,
        manifest_errors=[ManifestIssue(ProjectId("broken"), "broken.json: not found")],
    )
