"""edges.csv renderer: cross-project match edges, one row per consumer."""

import csv
import io

from dbt_lineage_hub.domain.edge import EdgeKind
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import NodeId

COLUMNS = (
    "upstream_project",
    "producer",
    "downstream_source",
    "consumer",
    "method",
    "status",
    "reason",
)


def render_edges_csv(graph: LineageGraph, report: MatchReport) -> str:
    consumers: dict[NodeId, list[NodeId]] = {}
    for edge in graph.edges:
        if edge.kind is EdgeKind.DECLARED:
            consumers.setdefault(edge.upstream, []).append(edge.downstream)

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for edge in graph.edges:
        if not edge.is_match:
            continue
        names = [c.unique_id for c in sorted(consumers.get(edge.downstream, []))] or [""]
        for consumer in names:
            writer.writerow(
                [
                    edge.upstream.project,
                    edge.upstream.unique_id,
                    edge.downstream.unique_id,
                    consumer,
                    edge.method,
                    edge.status,
                    edge.reason or "",
                ]
            )
    return buffer.getvalue()
