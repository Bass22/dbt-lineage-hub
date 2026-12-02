"""edges.csv writer: cross-project match edges, one row per consumer."""

import csv
import io
from pathlib import Path

from dbt_lineage_hub.domain.edge import EdgeKind
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import NodeId

from .serialization import write_text

COLUMNS = (
    "upstream_project",
    "producer",
    "downstream_source",
    "consumer",
    "method",
    "status",
    "reason",
)


class EdgesCsvWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        consumers: dict[NodeId, list[NodeId]] = {}
        for edge in graph.edges:
            if edge.kind is EdgeKind.DECLARED:
                consumers.setdefault(edge.upstream, []).append(edge.downstream)

        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(COLUMNS)
        for edge in graph.edges:
            if edge.kind is not EdgeKind.MATCH:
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
        write_text(self._path, buffer.getvalue())
