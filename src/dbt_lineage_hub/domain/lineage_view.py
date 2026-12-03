from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from .edge import Edge
from .graph import LineageGraph
from .ids import NodeId, ProjectId
from .node import ResourceType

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
    nodes = tuple(
        ViewNode(
            node.id,
            node.name,
            node.resource_type.value,
            node.id.project,
            None if node.relation is None else str(node.relation),
            node.resource_type is ResourceType.SOURCE and node.id not in matched,
        )
        for node in graph.nodes
    )
    return LineageView(nodes, graph.edges, project_colors(node.id.project for node in nodes))


def traverse(
    edges: Iterable[Edge],
    start: NodeId,
    direction: Direction = Direction.BOTH,
    depth: int | None = None,
) -> frozenset[NodeId]:
    """Nodes reachable from `start` (included), following edges across projects.

    `BOTH` walks upstream and downstream separately: siblings are not returned.
    """
    forward: dict[NodeId, list[NodeId]] = {}
    backward: dict[NodeId, list[NodeId]] = {}
    for edge in edges:
        forward.setdefault(edge.upstream, []).append(edge.downstream)
        backward.setdefault(edge.downstream, []).append(edge.upstream)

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
