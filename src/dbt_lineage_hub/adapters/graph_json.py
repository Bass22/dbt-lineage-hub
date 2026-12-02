"""graph.json writer."""

import json
from pathlib import Path

from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .serialization import FORMAT_VERSION, edge_dict, node_dict, write_text


class GraphJsonWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        document = {
            "format_version": FORMAT_VERSION,
            "nodes": [node_dict(node) for node in graph.nodes],
            "edges": [edge_dict(edge) for edge in graph.edges],
            "matching": {
                "issues": [
                    {"kind": issue.kind.value, "source": str(issue.source)}
                    for issue in report.issues
                ]
            },
        }
        write_text(self._path, json.dumps(document, indent=2, sort_keys=True) + "\n")
