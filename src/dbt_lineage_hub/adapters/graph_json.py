"""graph.json renderer."""

import json

from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .serialization import FORMAT_VERSION, edge_dict, node_dict


def render_graph_json(graph: LineageGraph, report: MatchReport) -> str:
    document = {
        "format_version": FORMAT_VERSION,
        "nodes": [node_dict(node) for node in graph.nodes],
        "edges": [edge_dict(edge) for edge in graph.edges],
        "matching": {
            "issues": [
                {"kind": issue.kind.value, "source": str(issue.source)} for issue in report.issues
            ]
        },
    }
    return json.dumps(document, indent=2, sort_keys=True) + "\n"
