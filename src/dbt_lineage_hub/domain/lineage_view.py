from collections import deque
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import partial

from .edge import Edge, MatchMethod
from .graph import LineageGraph
from .ids import NodeId, ProjectId
from .node import Node, ResourceType
from .producer_index import ProducerIndex

# 30 colors: 10 hues x 3 lightness tiers (OKLCH), ordered so that consecutive colors stay far apart
PALETTE = (
    "#3a81d7", "#c26300", "#3a9742", "#ac5db1", "#ca5551",
    "#009b8c", "#9d7d00", "#816dd2", "#0094b7", "#c25485",
    "#475498", "#7f4f00", "#006d48", "#843f6b", "#8c4322",
    "#006b76", "#5c6000", "#6c488a", "#00648e", "#8d3d49",
    "#57b6ed", "#ec8f74", "#96b963", "#bf96e6", "#eb899e",
    "#50c39b", "#d5a04a", "#90a6f7", "#24c2c5", "#db8dc6",
)  # fmt: skip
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
    # source shown in another box: its producer's (same relation, exact match) or, for an external
    # table read by several sources, the first of them
    merged_into: NodeId | None = None

    @property
    def dataset(self) -> str | None:
        return None if self.relation is None else self.relation.rpartition(".")[0]


@dataclass(frozen=True, slots=True)
class LineageView:
    nodes: tuple[ViewNode, ...]
    edges: tuple[Edge, ...]
    colors: Mapping[ProjectId, str]
    # entry points of the start screen: the tables read by the most projects
    most_read: tuple[NodeId, ...] = ()
    # Graph dataset level: a dataset built by a single project is drawn under that project
    dataset_projects: Mapping[str, ProjectId] = field(default_factory=dict)

    @property
    def merged(self) -> dict[NodeId, NodeId]:
        """Every merged node and the node of its box (exact matches and external tables)."""
        return {node.id: node.merged_into for node in self.nodes if node.merged_into is not None}


def _oklab(hex_color: str) -> tuple[float, float, float]:
    rgb = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
    lms = (
        0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
        0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
        0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
    )
    l_, m_, s_ = (x ** (1 / 3) for x in lms)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


# perceptual distance between palette colors, in steps of 0.04 (OKLab), capped: beyond it
# two colors are told apart at a glance, and the palette order decides
_STEP, _CAP = 0.04, 5
_LAB = [_oklab(c) for c in PALETTE]
_DIST = [
    [
        min(_CAP, int(sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5 / _STEP))
        for b in _LAB
    ]
    for a in _LAB
]


def project_links(graph: LineageGraph) -> dict[frozenset[ProjectId], int]:
    """Projects seen side by side: a cross-project match, or two projects reading one table."""
    links: dict[frozenset[ProjectId], int] = {}
    readers: dict[NodeId, set[ProjectId]] = {}
    for edge in graph.edges:
        if edge.is_match and edge.upstream.project != edge.downstream.project:
            pair = frozenset((edge.upstream.project, edge.downstream.project))
            links[pair] = links.get(pair, 0) + 1
            readers.setdefault(edge.upstream, set()).add(edge.downstream.project)
    for projects in readers.values():
        ordered = sorted(projects)
        for i, a in enumerate(ordered):
            for b in ordered[i + 1 :]:
                links[frozenset((a, b))] = links.get(frozenset((a, b)), 0) + 1
    return links


def _score(k: int, direct: tuple[int, ...], second: tuple[int, ...]) -> tuple[int, int, int]:
    return (
        min((_DIST[k][j] for j in direct), default=_CAP),
        min((_DIST[k][j] for j in second), default=_CAP),
        -k,
    )


def project_colors(
    projects: Iterable[ProjectId], links: Mapping[frozenset[ProjectId], int] | None = None
) -> dict[ProjectId, str]:
    """One distinct color per project; projects that appear together get the most different ones.

    Most linked projects first; each takes the free color farthest from its direct neighbours,
    then from the neighbours of its neighbours, then the first in palette order. Unlinked
    projects take what is left. Deterministic for the same projects and links.
    """
    names = sorted(set(projects))
    near: dict[ProjectId, dict[ProjectId, int]] = {p: {} for p in names}
    for pair, weight in (links or {}).items():
        if len(pair) == 2 and pair <= near.keys():
            a, b = sorted(pair)
            near[a][b] = near[a].get(b, 0) + weight
            near[b][a] = near[b].get(a, 0) + weight
    order = sorted(names, key=lambda p: (-sum(near[p].values()), p))
    free = list(range(len(PALETTE)))
    picked: dict[ProjectId, int] = {}
    colors: dict[ProjectId, str] = {}
    for project in order:
        if not free:
            hue = round((len(colors) * _GOLDEN_ANGLE) % 360)
            colors[project] = f"hsl({hue},55%,48%)"
            continue
        direct = [picked[q] for q in near[project] if q in picked]
        second = {picked[r] for q in near[project] for r in near[q] if r in picked and r != project}
        second.difference_update(direct)

        best = max(free, key=partial(_score, direct=tuple(direct), second=tuple(sorted(second))))
        free.remove(best)
        picked[project] = best
        colors[project] = PALETTE[best]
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
    external = external_merge_map(nodes)
    nodes = [
        replace(node, merged_into=external[node.id]) if node.id in external else node
        for node in nodes
    ]
    colors = project_colors((node.id.project for node in nodes), project_links(graph))
    return LineageView(
        tuple(nodes), graph.edges, colors, most_read(graph.edges), dataset_projects(graph.nodes)
    )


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


def external_merge_map(nodes: Iterable[ViewNode]) -> dict[NodeId, NodeId]:
    """External source -> the first source (by id) reading the same relation: one box per table.

    An external source has no match and no producer in the hub; the sources that read the same
    relation, in one project or in several, are the same physical table.
    """
    readers: dict[str, list[NodeId]] = {}
    for node in nodes:
        if node.external and node.relation is not None:
            readers.setdefault(node.relation, []).append(node.id)
    merged: dict[NodeId, NodeId] = {}
    for ids in readers.values():
        first, *others = sorted(ids)
        merged.update(dict.fromkeys(others, first))
    return merged


def dataset_builders(nodes: Iterable[Node]) -> dict[str, frozenset[ProjectId]]:
    """Dataset -> the projects that build tables in it (physical producers)."""
    builders: dict[str, set[ProjectId]] = {}
    for node in nodes:
        if node.relation is not None and node.is_physical_producer:
            builders.setdefault(node.relation.dataset, set()).add(node.id.project)
    return {dataset: frozenset(projects) for dataset, projects in sorted(builders.items())}


def dataset_projects(nodes: Iterable[Node]) -> dict[str, ProjectId]:
    """Dataset -> the only project that builds tables in it (physical producers).

    The sources of other projects that read such a dataset are drawn in that project's box. A
    dataset built by several projects, or by none (external), has no entry.
    """
    return {
        dataset: next(iter(projects))
        for dataset, projects in dataset_builders(nodes).items()
        if len(projects) == 1
    }


def most_read(edges: Iterable[Edge], limit: int = 8) -> tuple[NodeId, ...]:
    """Producers read by the most other projects (confirmed matches): the start screen entry points.

    Ranked by reading projects, then reading sources, then id; the best table of each producer
    project comes first, so that the entry points cover several projects.
    """
    readers: dict[NodeId, set[ProjectId]] = {}
    sources: dict[NodeId, int] = {}
    for edge in edges:
        if (
            edge.is_match
            and not edge.is_pending
            and edge.upstream.project != edge.downstream.project
        ):
            readers.setdefault(edge.upstream, set()).add(edge.downstream.project)
            sources[edge.upstream] = sources.get(edge.upstream, 0) + 1
    ranked = sorted(
        readers, key=lambda producer: (-len(readers[producer]), -sources[producer], producer)
    )
    best: dict[ProjectId, NodeId] = {}
    for producer in ranked:
        best.setdefault(producer.project, producer)
    first = set(best.values())
    return tuple([*best.values(), *(p for p in ranked if p not in first)][:limit])


def traverse(
    edges: Iterable[Edge],
    start: NodeId,
    direction: Direction = Direction.BOTH,
    depth: int | None = None,
    merged: Mapping[NodeId, NodeId] | None = None,
    opened: Collection[NodeId] = (),
) -> frozenset[NodeId]:
    """Nodes reachable from `start` (included), following edges across projects.

    `BOTH` walks upstream and downstream separately: siblings are not returned.
    With `merged` (`LineageView.merged`: exact matches and external tables), a merged source is
    the node of its box, so a merged match is not a depth level; the template walk of
    graph_view.html does the same. The nodes in `opened` show their next level even past `depth`
    (a branch opened in the view).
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
    open_nodes = {merged.get(node, node) for node in opened}

    reached = {start}
    if direction in (Direction.UPSTREAM, Direction.BOTH):
        reached |= _walk(backward, start, depth, open_nodes)
    if direction in (Direction.DOWNSTREAM, Direction.BOTH):
        reached |= _walk(forward, start, depth, open_nodes)
    return frozenset(reached)


def _walk(
    adjacency: dict[NodeId, list[NodeId]],
    start: NodeId,
    depth: int | None,
    opened: Collection[NodeId] = frozenset(),
) -> set[NodeId]:
    seen = {start}
    queue = deque([(start, 0)])
    while queue:
        current, level = queue.popleft()
        if depth is not None and level >= depth and current not in opened:
            continue
        for neighbour in adjacency.get(current, ()):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append((neighbour, level + 1))
    return seen
