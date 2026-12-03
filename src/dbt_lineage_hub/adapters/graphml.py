"""graph.graphml renderer."""

import xml.etree.ElementTree as ET

from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

NAMESPACE = "http://graphml.graphdrawing.org/xmlns"

_NODE_KEYS = ("project", "unique_id", "resource_type", "name", "relation", "materialized")
_EDGE_KEYS = ("kind", "method", "status", "reason")


def render_graphml(graph: LineageGraph, report: MatchReport) -> str:
    ET.register_namespace("", NAMESPACE)
    root = ET.Element(f"{{{NAMESPACE}}}graphml")
    for scope, keys in (("node", _NODE_KEYS), ("edge", _EDGE_KEYS)):
        for name in keys:
            ET.SubElement(
                root,
                f"{{{NAMESPACE}}}key",
                {
                    "id": f"{scope}_{name}",
                    "for": scope,
                    "attr.name": name,
                    "attr.type": "string",
                },
            )
    graph_el = ET.SubElement(
        root, f"{{{NAMESPACE}}}graph", {"id": "lineage", "edgedefault": "directed"}
    )
    for node in graph.nodes:
        relation = node.relation
        node_el = ET.SubElement(graph_el, f"{{{NAMESPACE}}}node", {"id": str(node.id)})
        _data(
            node_el,
            "node",
            {
                "project": node.id.project.value,
                "unique_id": node.id.unique_id,
                "resource_type": node.resource_type.value,
                "name": node.name,
                "relation": str(relation) if relation else None,
                "materialized": node.materialized,
            },
        )
    for index, edge in enumerate(graph.edges):
        edge_el = ET.SubElement(
            graph_el,
            f"{{{NAMESPACE}}}edge",
            {"id": f"e{index}", "source": str(edge.upstream), "target": str(edge.downstream)},
        )
        _data(
            edge_el,
            "edge",
            {
                "kind": edge.kind.value,
                "method": edge.method_value,
                "status": edge.status.value if edge.status else None,
                "reason": edge.reason,
            },
        )
    ET.indent(root)
    body = ET.tostring(root, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"


def _data(parent: ET.Element, scope: str, values: dict[str, str | None]) -> None:
    for name, value in values.items():
        if value is not None:
            element = ET.SubElement(parent, f"{{{NAMESPACE}}}data", {"key": f"{scope}_{name}"})
            element.text = value
