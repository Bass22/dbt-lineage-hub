"""Plain-data representations of domain objects, shared by the output writers."""

from pathlib import Path
from typing import Any

from dbt_lineage_hub.domain.edge import Edge
from dbt_lineage_hub.domain.ids import NodeId
from dbt_lineage_hub.domain.node import Node

FORMAT_VERSION = 1


def node_id_dict(node_id: NodeId) -> dict[str, str]:
    return {"project": node_id.project.value, "unique_id": node_id.unique_id}


def node_dict(node: Node) -> dict[str, Any]:
    relation = node.relation
    return {
        "id": node_id_dict(node.id),
        "resource_type": node.resource_type.value,
        "name": node.name,
        "relation": None
        if relation is None
        else {
            "database": relation.database,
            "schema": relation.schema,
            "identifier": relation.identifier,
        },
        "materialized": node.materialized,
    }


def edge_dict(edge: Edge) -> dict[str, Any]:
    return {
        "upstream": node_id_dict(edge.upstream),
        "downstream": node_id_dict(edge.downstream),
        "kind": edge.kind.value,
        "method": edge.method.value if edge.method else None,
        "status": edge.status.value if edge.status else None,
        "reason": edge.reason,
    }


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
