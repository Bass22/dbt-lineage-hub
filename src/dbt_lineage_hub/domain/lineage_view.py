from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from .edge import Edge, MatchMethod
from .graph import LineageGraph
from .ids import NodeId, ProjectId
from .node import Node, ResourceType
from .producer_index import ProducerIndex

PALETTE = (
    "#4e79a7",
    "#f28e2b",
    "#59a14f",
    "#b07aa1",
    "#e15759",
    "#76b7b2",
    "#edc948",
    "#9c755f",
)
_GOLDEN_ANGLE = 137.508


class Direction(StrEnum):
    UPSTREAM = "up"
    DOWNSTREAM = "down"
    BOTH = "both"


@dataclass(frozen=True, slots=True)
class ViewNode:
    id: NodeId
    name: str
    resource_type: str
    project: ProjectId
    relation: str | None
    external: bool
    # unmatched source whose relation is produced by its own project (never linked, no cycles)
    own_producer: NodeId | None = None
    # source shown in its producer's box: same relation, linked by an exact match
    merged_into: NodeId | None = None

    @property
    def dataset(self) -> str | None:
        return None if self.relation is None else self.relation.rpartition(".")[0]


@dataclass(frozen=True, slots=True)
class LineageView:
    nodes: tuple[ViewNode, ...]
    edges: tuple[Edge, ...]
    colors: Mapping[ProjectId, str]


def project_colors(projects: Iterable[ProjectId]) -> dict[ProjectId, str]:
    """Deterministic colors from sorted project names; extra projects get spread hues."""
    colors: dict[ProjectId, str] = {}
    for index, project in enumerate(sorted(set(projects))):
        if index < len(PALETTE):
            colors[project] = PALETTE[index]
        else:
            hue = round((index * _GOLDEN_ANGLE) % 360)
            colors[project] = f"hsl({hue},55%,48%)"
    return colors


def build_lineage_view(graph: LineageGraph) -> LineageView:
    """Nodes with their display data, and the edges the model lineage view walks."""
    matched = {edge.downstream for edge in graph.edges if edge.is_match}
    merged = merge_map(graph.edges)
    index = ProducerIndex(graph.nodes)
    nodes = []
    for node in graph.nodes:
        is_source = node.resource_type is ResourceType.SOURCE
        own = _own_producer(node, index) if is_source and node.id not in matched else None
        nodes.append(
            ViewNode(
                node.id,
                node.name,
                node.resource_type.value,
                node.id.project,
                None if node.relation is None else str(node.relation),
                is_source and node.id not in matched and own is None,
                own,
                merged.get(node.id),
            )
        )
    return LineageView(tuple(nodes), graph.edges, project_colors(node.id.project for node in nodes))


def _own_producer(source: Node, index: ProducerIndex) -> NodeId | None:
    """The single producer of the source's relation, when it belongs to the same project."""
    if source.relation is None:
        return None
    producers = index.by_relation(source.relation)
    if len(producers) == 1 and producers[0].id.project == source.id.project:
        return producers[0].id
    return None


def merge_map(edges: Iterable[Edge]) -> dict[NodeId, NodeId]:
    """Source -> producer for exact matches: both read the same relation and share one box.

    Configured and candidate matches are not merged: their relations may differ.
    """
    return {
        edge.downstream: edge.upstream
        for edge in edges
        if edge.is_match and edge.method is MatchMethod.EXACT
    }


def traverse(
    edges: Iterable[Edge],
    start: NodeId,
    direction: Direction = Direction.BOTH,
    depth: int | None = None,
    merged: Mapping[NodeId, NodeId] | None = None,
) -> frozenset[NodeId]:
    """Nodes reachable from `start` (included), following edges across projects.

    `BOTH` walks upstream and downstream separately: siblings are not returned.
    With `merged` (see `merge_map`), a merged source is its producer's node, so a merged
    match is not a depth level; the template walk of graph_view.html does the same.
    """
    merged = merged or {}
    forward: dict[NodeId, list[NodeId]] = {}
    backward: dict[NodeId, list[NodeId]] = {}
    for edge in edges:
        up, down = (
            merged.get(edge.upstream, edge.upstream),
            merged.get(edge.downstream, edge.downstream),
        )
        if up == down:
            continue
        forward.setdefault(up, []).append(down)
        backward.setdefault(down, []).append(up)
    start = merged.get(start, start)

    reached = {start}
    if direction in (Direction.UPSTREAM, Direction.BOTH):
        reached |= _walk(backward, start, depth)
    if direction in (Direction.DOWNSTREAM, Direction.BOTH):
        reached |= _walk(forward, start, depth)
    return frozenset(reached)


def _walk(adjacency: dict[NodeId, list[NodeId]], start: NodeId, depth: int | None) -> set[NodeId]:
    seen = {start}
    queue = deque([(start, 0)])
    while queue:
        current, level = queue.popleft()
        if depth is not None and level >= depth:
            continue
        for neighbour in adjacency.get(current, ()):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append((neighbour, level + 1))
    return seen
