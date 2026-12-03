"""In-memory builders shared by the unit tests."""

from dbt_lineage_hub.domain.edge import Edge, EdgeKind, MatchMethod, MatchStatus
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.node import Node, ResourceType
from dbt_lineage_hub.domain.relation import RelationKey


def nid(project: str, unique_id: str) -> NodeId:
    return NodeId(ProjectId(project), unique_id)


def model(
    project: str, name: str, schema: str = "sch", db: str = "db", materialized: str = "table"
) -> Node:
    return Node(
        nid(project, f"model.{project}.{name}"),
        ResourceType.MODEL,
        name,
        RelationKey(db, schema, name),
        materialized,
    )


def source(project: str, name: str, schema: str = "sch", db: str = "db") -> Node:
    return Node(
        nid(project, f"source.{project}.raw.{name}"),
        ResourceType.SOURCE,
        name,
        RelationKey(db, schema, name),
    )


def _id(node: Node | NodeId) -> NodeId:
    return node.id if isinstance(node, Node) else node


def declared(upstream: Node | NodeId, downstream: Node | NodeId) -> Edge:
    return Edge(_id(upstream), _id(downstream), EdgeKind.DECLARED)


def match(
    upstream: Node | NodeId,
    downstream: Node | NodeId,
    status: MatchStatus = MatchStatus.CONFIRMED,
) -> Edge:
    return Edge(_id(upstream), _id(downstream), EdgeKind.MATCH, MatchMethod.EXACT, status)
