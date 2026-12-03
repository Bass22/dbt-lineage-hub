"""Parsing of dbt manifest.json files into a ProjectLineage."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from dbt_lineage_hub.domain.edge import Edge, EdgeKind
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.relation import RelationKey, RelationParseError

_PHYSICAL_TYPES = {
    "model": ResourceType.MODEL,
    "seed": ResourceType.SEED,
    "snapshot": ResourceType.SNAPSHOT,
}


class ManifestError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ParsedManifest:
    lineage: ProjectLineage
    warnings: tuple[str, ...] = ()


def parse_manifest(project: ProjectId, content: str | bytes) -> ParsedManifest:
    manifest = _validate_envelope(content)
    nodes: dict[str, Node] = {}
    for unique_id, raw in manifest["nodes"].items():
        node = _parse_node(project, unique_id, raw)
        if node is not None:
            nodes[unique_id] = node
    for unique_id, raw in manifest["sources"].items():
        nodes[unique_id] = _parse_source(project, unique_id, raw)

    edges: set[Edge] = set()
    warnings: list[str] = []
    for section in ("nodes", "sources"):
        for unique_id, raw in manifest[section].items():
            if unique_id not in nodes:
                continue
            for dependency in _dependencies(raw):
                if dependency in nodes:
                    edges.add(
                        Edge(
                            upstream=nodes[dependency].id,
                            downstream=nodes[unique_id].id,
                            kind=EdgeKind.DECLARED,
                        )
                    )
                else:
                    warnings.append(
                        f"{unique_id}: dependency {dependency!r} dropped (ignored or unknown node)"
                    )
    lineage = ProjectLineage(project, nodes.values(), sorted(edges, key=lambda e: e.sort_key))
    return ParsedManifest(lineage, tuple(warnings))


def _validate_envelope(content: str | bytes) -> dict[str, Any]:
    try:
        manifest = json.loads(content)
    except ValueError as error:
        raise ManifestError(f"Invalid JSON: {error}") from error
    if not isinstance(manifest, dict):
        raise ManifestError("Manifest must be a JSON object")
    for key in ("metadata", "nodes", "sources"):
        if key not in manifest:
            raise ManifestError(f"Missing top-level key '{key}'")
        if not isinstance(manifest[key], dict):
            raise ManifestError(f"Top-level key '{key}' must be an object")
    return manifest


def _parse_node(project: ProjectId, unique_id: str, raw: Any) -> Node | None:
    if not isinstance(raw, dict):
        raise ManifestError(f"Node '{unique_id}' must be an object")
    resource_type = _PHYSICAL_TYPES.get(str(raw.get("resource_type")))
    if resource_type is None:
        return None
    config = raw.get("config")
    materialized = config.get("materialized") if isinstance(config, dict) else None
    return Node(
        id=NodeId(project, unique_id),
        resource_type=resource_type,
        name=_text(raw, "name") or unique_id,
        relation=_resolve_relation(raw, "alias"),
        materialized=materialized if isinstance(materialized, str) else None,
    )


def _parse_source(project: ProjectId, unique_id: str, raw: Any) -> Node:
    if not isinstance(raw, dict):
        raise ManifestError(f"Source '{unique_id}' must be an object")
    return Node(
        id=NodeId(project, unique_id),
        resource_type=ResourceType.SOURCE,
        name=_text(raw, "name") or unique_id,
        relation=_resolve_relation(raw, "identifier"),
    )


def _resolve_relation(raw: Mapping[str, Any], preferred_segment: str) -> RelationKey | None:
    relation_name = _text(raw, "relation_name")
    if relation_name:
        try:
            return RelationKey.parse(relation_name)
        except RelationParseError:
            pass
    database, schema = _text(raw, "database"), _text(raw, "schema")
    identifier = _text(raw, preferred_segment) or _text(raw, "name")
    if database and schema and identifier:
        return RelationKey(database, schema, identifier)
    return None


def _dependencies(raw: Mapping[str, Any]) -> list[str]:
    depends_on = raw.get("depends_on")
    if not isinstance(depends_on, dict):
        return []
    nodes = depends_on.get("nodes")
    return [n for n in nodes if isinstance(n, str)] if isinstance(nodes, list) else []


def _text(raw: Mapping[str, Any], key: str) -> str | None:
    value = raw.get(key)
    return value if isinstance(value, str) and value.strip() else None
